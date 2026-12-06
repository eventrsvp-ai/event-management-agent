"""MVP requirements 1, 2 and 5 (gaps closed after Phase 8).

1. Invitation list: 200 synthetic rows from CSV, upload via API/UI and ``bootstrap --csv``.
2. Demo inbox: one API action (and UI button) reads the demo inbox and processes new
   emails; previously failed emails are retried once.
5. Participant table: rejection reason column, searchable.

All offline: temporary databases and a fixture analyzer (no OpenAI or Gemini call).
"""

import csv
import io
import json
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from app import bootstrap, db, demo_invitations
from app.analyzer import AnalysisResult
from app.api.dependencies import get_analyzer, get_settings
from app.api.main import app
from tests.conftest import make_settings
from tests.test_ui_processing import MAIN, _process_demo_emails, processed, ui_via_api  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "demo"
INVITATIONS = DEMO / "invitations_200.csv"
WRITE = {"X-Event-Agent-Request": "1"}
HEADER = ",".join(db.ORGANIZATION_CSV_HEADERS)

_EMAILS = json.loads((DEMO / "emails.json").read_text(encoding="utf-8"))
_EXPECTED = {item["provider_message_id"]: item["expected_ai_output"] for item in json.loads(
    (DEMO / "expected_results.json").read_text(encoding="utf-8"))}
OUTPUT_BY_BODY = {email["body"]: _EXPECTED[email["provider_message_id"]] for email in _EMAILS}


def fixture_analyzer(email_input, settings):
    output = OUTPUT_BY_BODY[email_input.body]
    return AnalysisResult(True, deepcopy(output), None, None, None, "fixture", None)


def failing_analyzer(email_input, settings):
    return AnalysisResult(False, None, "RATE_LIMITED", "limit", None, "fixture", None)


def _rows(text):
    return list(csv.reader(io.StringIO(text)))


@pytest.fixture
def api(api_db):
    state = {"analyzer": fixture_analyzer}
    app.dependency_overrides[get_settings] = lambda: make_settings(api_db, key="k", model="m")
    app.dependency_overrides[get_analyzer] = lambda: (lambda e, s: state["analyzer"](e, s))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client, state
    app.dependency_overrides.clear()


# ------------------------------------------------------------------ requirement 1: data

def test_invitation_csv_has_200_unique_rows_and_keeps_the_demo_organizations():
    rows = _rows(INVITATIONS.read_text(encoding="utf-8"))
    assert tuple(rows[0]) == db.ORGANIZATION_CSV_HEADERS
    body = rows[1:]
    assert len(body) == 200
    for column in (0, 1, 2, 4):
        assert len({row[column] for row in body}) == 200
    demo = _rows((DEMO / "organizations.csv").read_text(encoding="utf-8-sig"))[1:]
    assert body[:7] == demo
    assert all(row[3].endswith(".example.test") and row[2].endswith("@" + row[3]) for row in body)


def test_invitation_csv_is_regenerated_byte_for_byte():
    assert demo_invitations.invitations_csv() == INVITATIONS.read_text(encoding="utf-8")


def test_bootstrap_cli_loads_the_200_invitations(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "cli.db"))
    assert bootstrap.main([]) == 0
    assert bootstrap.main(["--csv", str(INVITATIONS)]) == 0
    assert "193 əlavə edildi, 7 dəyişməz qaldı (cəmi 200)" in capsys.readouterr().out
    assert bootstrap.main(["--csv", str(tmp_path / "missing.csv")]) == 1
    assert "CSV faylı oxunmadı" in capsys.readouterr().err


def test_text_import_accepts_bom_and_is_all_or_nothing(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.init_db(conn)
    good = f"﻿{HEADER}\nORG-900,Test Org,a@t.example.test,t.example.test,th-900\n"
    assert db.import_organizations_text(conn, good) == {"inserted": 1, "unchanged": 0}
    assert db.import_organizations_text(conn, good) == {"inserted": 0, "unchanged": 1}
    bad = (f"{HEADER}\nORG-901,Second,b@u.example.test,u.example.test,th-901\n"
           "ORG-902,Broken,not-an-email,u.example.test,th-902\n")
    with pytest.raises(db.OrganizationImportError):
        db.import_organizations_text(conn, bad)
    assert [o["organization_id"] for o in db.list_organizations(conn)] == ["ORG-900"]
    with pytest.raises(db.OrganizationImportError):
        db.import_organizations_text(conn, HEADER + "\n")
    with pytest.raises(db.OrganizationImportError):
        db.import_organizations_text(conn, "id,name\n1,x\n")


# ------------------------------------------------------------------ requirement 1: API

def test_api_import_adds_the_200_list_idempotently(api):
    client, _ = api
    text = INVITATIONS.read_text(encoding="utf-8")
    first = client.post("/api/v1/actions/import-organizations", json={"csv_text": text},
                        headers=WRITE)
    assert first.status_code == 200
    assert first.json() == {"inserted": 193, "unchanged": 7, "total": 200}
    again = client.post("/api/v1/actions/import-organizations", json={"csv_text": text},
                        headers=WRITE).json()
    assert again == {"inserted": 0, "unchanged": 200, "total": 200}
    assert client.get("/api/v1/organizations").json()["total"] == 200
    export = _rows(client.get("/api/v1/responses/export.csv").content.decode("utf-8-sig"))
    assert len(export) == 201 and {row[3] for row in export[1:]} == {"Cavab gözlənilir"}


def test_api_import_rejects_invalid_csv_without_writing(api):
    client, _ = api
    bad = f"{HEADER}\nORG-777,X,x@x.example.test,other.example.test,th-777\n"
    response = client.post("/api/v1/actions/import-organizations", json={"csv_text": bad},
                           headers=WRITE)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INVALID_ORGANIZATION_CSV"
    assert client.get("/api/v1/organizations").json()["total"] == 7


@pytest.mark.parametrize("path", ["/api/v1/actions/import-organizations",
                                  "/api/v1/actions/process-demo-inbox"])
def test_actions_require_the_local_write_header_and_origin(api, path):
    client, _ = api
    body = {"csv_text": HEADER} if "import" in path else {}
    assert client.post(path, json=body).status_code == 403
    foreign = client.post(path, json=body, headers={**WRITE, "Origin": "https://evil.example"})
    assert foreign.status_code == 403
    form = client.post(path, data={"csv_text": HEADER}, headers=WRITE)
    assert form.status_code == 415


# ------------------------------------------------------------------ requirement 2: demo inbox

def test_demo_inbox_processes_new_emails_once(api):
    client, _ = api
    first = client.post("/api/v1/actions/process-demo-inbox", json={}, headers=WRITE)
    assert first.status_code == 200
    data = first.json()
    assert data["emails_in_inbox"] == 10 and data["new_emails"] == 10 and data["retried"] == 0
    assert data["states"].get("DUPLICATE_CONTENT") == 1 and "FAILED" not in data["states"]
    assert data["ai_configured"] is True
    statuses = {r["organization_id"]: r["status"]
                for r in client.get("/api/v1/responses").json()["items"]}
    assert statuses["ORG-002"] == "CONFIRMED" and statuses["ORG-004"] == "REJECTED"
    assert "ORG-001" not in statuses   # demo-001 goes to manual review by design

    again = client.post("/api/v1/actions/process-demo-inbox", json={}, headers=WRITE).json()
    assert again["new_emails"] == 0 and again["retried"] == 0 and again["states"] == {}
    assert len(client.get("/api/v1/emails").json()["items"]) == 10


def test_demo_inbox_retries_failed_emails(api):
    client, state = api
    state["analyzer"] = failing_analyzer
    failed = client.post("/api/v1/actions/process-demo-inbox", json={}, headers=WRITE).json()
    assert failed["states"]["FAILED"] == 9
    assert client.get("/api/v1/responses").json()["items"] == []

    state["analyzer"] = fixture_analyzer
    skipped = client.post("/api/v1/actions/process-demo-inbox", json={"retry_failed": False},
                          headers=WRITE).json()
    assert skipped["retried"] == 0 and skipped["states"] == {}
    retried = client.post("/api/v1/actions/process-demo-inbox", json={}, headers=WRITE).json()
    assert retried["retried"] == 9 and retried["new_emails"] == 0
    assert "FAILED" not in retried["states"]
    assert len(client.get("/api/v1/responses").json()["items"]) == 6


def test_demo_inbox_needs_organizations(tmp_path):
    path = tmp_path / "empty.db"
    conn = db.connect(path)
    db.init_db(conn)
    conn.close()
    app.dependency_overrides[get_settings] = lambda: make_settings(path)
    try:
        with TestClient(app, base_url="http://127.0.0.1") as client:
            response = client.post("/api/v1/actions/process-demo-inbox", json={}, headers=WRITE)
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "NO_ORGANIZATIONS"


# ------------------------------------------------------------------ UI

def _page(path):
    at = AppTest.from_file(MAIN, default_timeout=60).run()
    at.switch_page(path).run()
    assert not at.exception
    return at


def test_processing_page_button_runs_the_demo_inbox(ui_via_api):
    app.dependency_overrides[get_analyzer] = lambda: fixture_analyzer
    at = _page("ui/pages/processing.py")
    button = next(b for b in at.button if "Demo qutusunu" in b.label)
    button.click().run()
    assert not at.exception
    assert any("Yeni məktub: 10" in s.value for s in at.success)
    assert at.metric[0].value == "10"


def test_organizations_page_offers_the_csv_upload(ui_via_api):
    at = _page("ui/pages/organizations.py")
    assert any("Dəvət siyahısını CSV-dən yüklə" in e.label for e in at.expander)
    assert any("Siyahını yüklə" in b.label for b in at.button)


def test_rejection_reason_is_shown_and_searchable(processed):
    at = _page("ui/pages/organizations.py")
    frame = at.dataframe[0].value
    by_id = {row["ID"]: row for row in frame.to_dict("records")}
    assert "audit" in by_id["ORG-003"]["İmtina səbəbi"] or "аудит" in by_id["ORG-003"]["İmtina səbəbi"]
    assert by_id["ORG-001"]["İmtina səbəbi"] == "—"
    at.text_input[0].set_value("аудите").run()
    assert list(at.dataframe[0].value["ID"]) == ["ORG-003"]


# ------------------------------------------------------------------ single-process hosting

def test_embedded_api_is_off_by_default(monkeypatch):
    from app import embedded_api
    monkeypatch.delenv("EMBEDDED_API", raising=False)
    assert embedded_api.ensure_started() is False


def test_embedded_api_refuses_a_non_loopback_address():
    from app import embedded_api
    with pytest.raises(RuntimeError):
        embedded_api._host_port("http://0.0.0.0:8000")
    assert embedded_api._host_port("http://127.0.0.1:9123") == ("127.0.0.1", 9123)


def test_embedded_api_bootstraps_and_serves(tmp_path, monkeypatch):
    import socket

    import httpx

    from app import embedded_api
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    monkeypatch.setenv("EMBEDDED_API", "1")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "embedded.db"))
    monkeypatch.setenv("API_BASE_URL", f"http://127.0.0.1:{port}")
    monkeypatch.setattr(embedded_api, "_thread", None)
    assert embedded_api.ensure_started() is True
    assert embedded_api.ensure_started() is True   # second call: already serving
    total = httpx.get(f"http://127.0.0.1:{port}/api/v1/organizations").json()["total"]
    assert total == 200
