"""Issue #22: processing results in the Streamlit UI (offline).

The ten demo emails are processed by the real pipeline (real matching, real validation,
real update rules) into a temporary database; only the OpenAI analyzer is replaced by the
fixture outputs. The UI is rendered with AppTest and its API calls go in-process to the
real FastAPI app, so every value on screen comes from UI -> API -> SQLite.
"""

import hashlib
import json
import re
from copy import deepcopy
from datetime import datetime
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from app import db
from app.agent import load_demo_emails, process_email
from app.analyzer import AnalysisResult
from app.config import Settings
from app.ui import api_client, labels
from app.ui.api_client import ApiResult
from app.ui.components.layout import WORD_JOINER

ROOT = Path(__file__).resolve().parents[1]
MAIN = str(ROOT / "app" / "main.py")
FIXTURES = {item["provider_message_id"]: item for item in json.loads(
    (ROOT / "data" / "demo" / "expected_results.json").read_text(encoding="utf-8"))}

# English codes that must never reach the screen (NFR-01)
RAW_CODES = set(db.RESPONSE_STATUSES + db.PROCESSING_STATES + db.REVIEW_REASONS +
                db.MATCH_METHODS + db.LOG_STEPS + db.LOG_OUTCOMES) | {"INITIAL_REPLY", "CORRECTION"}


def _fixture_analyzer(provider_message_id):
    output = FIXTURES[provider_message_id]["expected_ai_output"]

    def analyze(email_input, *, settings):
        return AnalysisResult(True, deepcopy(output), None, None, None, "fixture", None)
    return analyze


def _process_demo_emails(db_path):
    conn = db.connect(db_path)
    try:
        emails = sorted(load_demo_emails(), key=lambda e: datetime.fromisoformat(e.received_at))
        for email in emails:
            process_email(email, conn=conn, settings=Settings(),
                          analyzer=_fixture_analyzer(email.provider_message_id))
    finally:
        conn.close()


def _add_failed_email(db_path):
    """A stored email whose processing failed (as the API tests seed it)."""
    conn = db.connect(db_path)
    try:
        email_id = db.insert_email(
            conn, source="demo", provider_message_id="failed-email",
            rfc_message_id="<failed-email@example.test>", thread_id="test-thread",
            sender_email="sender@example.test", subject="Failed processing",
            body="Body of a failed email", received_at="2026-11-28T12:00:00+04:00",
            content_fingerprint=hashlib.sha256(b"failed-email").hexdigest())
        db.add_processing_log(conn, email_id, "ANALYZE", "FAILED", error="api_key=secret")
        db.set_processing_state(conn, email_id, "FAILED")
    finally:
        conn.close()
    return email_id


@pytest.fixture
def ui_via_api(client, monkeypatch):
    """Route every UI API call to the in-process FastAPI app (bootstrapped temp DB)."""
    original = api_client.get_json
    original_bytes = api_client.get_bytes
    original_post = api_client.post_json
    monkeypatch.setattr(api_client, "get_json",
                        lambda path, client=None: original(path, client=test_client))
    monkeypatch.setattr(api_client, "get_bytes",
                        lambda path, client=None: original_bytes(path, client=test_client))
    monkeypatch.setattr(api_client, "post_json",
                        lambda path, body, client=None, **kw: original_post(path, body,
                                                                             client=test_client))
    test_client = client
    return client


@pytest.fixture
def processed(api_db, ui_via_api):
    _process_demo_emails(api_db)
    return ui_via_api


def _page(path):
    at = AppTest.from_file(MAIN, default_timeout=30).run()
    at.switch_page(path).run()
    assert not at.exception
    return at


def _texts(at):
    parts = [e.value for e in at.markdown] + [e.value for e in at.caption] + \
            [e.value for e in at.header] + [e.value for e in at.subheader]
    parts += [e.value for e in at.success] + [e.value for e in at.error] + \
             [e.value for e in at.warning] + [e.value for e in at.info]
    return "\n".join(str(p) for p in parts)


def _frame_values(at):
    values = set()
    for frame in at.dataframe:
        for column in frame.value.columns:
            values.update(str(v) for v in frame.value[column].tolist())
    return values


def _assert_no_raw_codes(at):
    words = set(re.findall(r"[A-Z][A-Z_]{3,}", _texts(at))) | _frame_values(at)
    assert not words & RAW_CODES, words & RAW_CODES


# ---------------------------------------------------------------- organizations

def test_organizations_table_shows_status_of_every_processed_response(processed):
    api = {item["organization_id"]: item for item in processed.get("/api/v1/responses").json()["items"]}
    at = _page("ui/pages/organizations.py")
    frame = at.dataframe[0].value
    assert len(frame) == 7 and len(api) == 7
    for row in frame.to_dict("records"):
        response = api[row["ID"]]
        assert row["Status"] == labels.response_status(response["status"])[0]
        assert row["Nümayəndə"] == len(response["representatives"])
        assert row["Əl ilə yoxlama"] == response["needs_manual_review"]
    by_id = {row["ID"]: row for row in frame.to_dict("records")}
    assert by_id["ORG-003"]["Status"] == "İştirakdan imtina edildi"
    assert by_id["ORG-006"]["Status"] == "Yoxlama tələb olunur"
    assert by_id["ORG-007"]["Status"] == "Qismən təsdiqləndi"  # after the demo correction
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Dəvət olunmuş"] == "7" and metrics["Cavab verən"] == "7"
    assert metrics["İştirak edir"] == str(sum(r["status"] in {"CONFIRMED", "PARTIAL"}
                                              for r in api.values()))
    assert metrics["Əl ilə yoxlama"] == str(sum(r["needs_manual_review"] for r in api.values()))
    _assert_no_raw_codes(at)


def test_organization_detail_shows_representatives_and_version_history(processed):
    at = _page("ui/pages/organizations.py")
    at.selectbox[0].set_value("ORG-007").run()
    assert not at.exception
    history = processed.get("/api/v1/responses/ORG-007").json()["history"]
    versions = at.dataframe[-1].value
    assert list(versions["Versiya"]) == [v["version_number"] for v in reversed(history)]
    assert len(versions) >= 2  # initial reply + correction
    assert versions["Status"].iloc[0] == "Qismən təsdiqləndi"
    representatives = at.dataframe[1].value
    assert list(representatives.columns) == ["Ad", "Soyad", "Vəzifə", "E-poçt", "Çatışmayan sahələr"]
    assert len(representatives) >= 1
    _assert_no_raw_codes(at)


def test_rejection_reason_is_shown_as_plain_text(processed):
    reason = processed.get("/api/v1/responses/ORG-003").json()["current"]["rejection_reason"]
    at = _page("ui/pages/organizations.py")
    at.selectbox[0].set_value("ORG-003").run()
    assert not at.exception
    assert "İmtina səbəbi" in _texts(at)
    if reason:
        assert reason in [t.value for t in at.text]


def test_manual_review_reasons_are_shown_in_azerbaijani(processed):
    at = _page("ui/pages/organizations.py")
    at.selectbox[0].set_value("ORG-006").run()
    assert not at.exception
    warnings = [w.value for w in at.warning]
    assert any("Qərar aydın deyil" in w for w in warnings), warnings
    _assert_no_raw_codes(at)


# ---------------------------------------------------------------- processing state

def test_processing_page_lists_stored_emails_with_their_state(processed):
    api = processed.get("/api/v1/emails").json()["items"]
    at = _page("ui/pages/processing.py")
    frame = at.dataframe[0].value
    assert len(frame) == len(api) == 10
    states = dict(zip(frame["Məktub"], frame["Vəziyyət"]))
    for item in api:
        assert states[item["provider_message_id"]] == labels.processing_state(item["processing_state"])[0]
    assert states["demo-010"] == "Təkrar məktub"
    metrics = {m.label: m.value for m in at.metric}
    assert metrics == {"Məktublar": "10", "Emal başa çatıb": "10", "Yoxlama gözləyir": "0",
                       "Alınmadı": "0"}
    _assert_no_raw_codes(at)


def test_processing_detail_shows_log_and_body_as_plain_text(processed):
    at = _page("ui/pages/processing.py")
    selector = next(box for box in at.selectbox if box.label == "Məktub")
    assert selector.value == processed.get("/api/v1/emails").json()["items"][0]["email_id"]
    first = selector.options[0]
    assert "demo-001" in first
    logs = at.dataframe[1].value
    assert list(logs.columns) == ["Addım", "Nəticə", "Vaxt"]
    assert {"Qəbul", "AI analizi", "Qaydalarla yoxlama", "Nəticənin yazılması"} <= set(logs["Addım"])
    email_id = processed.get("/api/v1/emails").json()["items"][0]["email_id"]
    body = processed.get(f"/api/v1/emails/{email_id}").json()["body"]
    assert [t.value for t in at.text] == [body]  # body only via st.text, never as Markdown
    _assert_no_raw_codes(at)


def test_demo_emails_page_shows_processing_state_badges(processed):
    at = _page("ui/pages/demo_emails.py")
    text = _texts(at)
    assert "Demo məktublar emal edilib" in text
    assert "Nəticə yazıldı" in text and "Təkrar məktub" in text


# ---------------------------------------------------------------- review queue

def test_review_queue_lists_flagged_responses_and_failed_emails(api_db, processed):
    failed_id = _add_failed_email(api_db)
    queue = processed.get("/api/v1/review-queue").json()
    at = _page("ui/pages/review_queue.py")
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Cəmi"] == str(queue["total"])
    assert metrics["Alınmayan emallar"] == "1"
    organizations = at.dataframe[0].value
    assert list(organizations["ID"]) == [item["organization_id"] for item in queue["organizations"]]
    assert len(organizations) > 0
    failed = next(frame.value for frame in at.dataframe if "Mənbə" in frame.value.columns)
    assert list(failed["ID"]) == [failed_id]
    # Phase 7: decisions are possible, and the page says they never edit history
    assert any("yeni dəyişməz qeyd" in i.value for i in at.info)
    assert "secret" not in _texts(at)
    _assert_no_raw_codes(at)


# ---------------------------------------------------------------- untrusted text

def _fake_api(monkeypatch, responses):
    def fake_get_json(path, client=None):
        for suffix, data in responses.items():
            if path.endswith(suffix):
                return ApiResult(ok=True, data=data)
        return ApiResult(ok=False, error="Tapılmadı.")
    monkeypatch.setattr(api_client, "get_json", fake_get_json)


MALICIOUS = "[x](http://evil.test) :material/warning: **bold** www.evil.test"


def test_untrusted_email_fields_in_processing_detail_are_inert(monkeypatch):
    email = {"email_id": 1, "source": "gmail", "provider_message_id": "m1", "rfc_message_id": None,
             "thread_id": None, "sender_email": "a[b](http://evil.test)@x.test", "subject": MALICIOUS,
             "received_at": "2026-11-28T12:00:00+04:00", "duplicate_of_email_id": None,
             "matched_organization_id": None, "match_method": None, "processing_state": "RECEIVED"}
    _fake_api(monkeypatch, {"/api/v1/emails": {"total": 1, "items": [email]},
                            "/api/v1/emails/1": {**email, "body": MALICIOUS, "processing_logs": []}})
    at = _page("ui/pages/processing.py")
    markdown = "\n".join(m.value for m in at.markdown)
    assert not re.search(r"(?<!\\)\]\(", markdown)
    assert ":material/warning" not in markdown and "://" not in markdown
    assert re.search("[^" + WORD_JOINER + "]@", markdown) is None
    assert [t.value for t in at.text] == [MALICIOUS]


def test_untrusted_response_fields_are_never_rendered_as_markdown(monkeypatch):
    rep = {"first_name": MALICIOUS, "last_name": "B", "position": "C", "email": None,
           "missing_fields": []}
    current = {"organization_id": "ORG-001", "response_id": 1, "version_id": 1, "version_number": 1,
               "source": "ai", "source_provider_message_id": "m1", "response_type": "INITIAL_REPLY",
               "status": "REJECTED", "contact_email": "info@x.test",
               "response_sender_email": "a[b](http://evil.test)@x.test",
               "attending_count_stated": None, "rejection_reason": MALICIOUS,
               "contact_details": {"name": MALICIOUS, "position": None, "phone": None, "email": None},
               "evidence": [{"quote": MALICIOUS, "supports": "status"}], "representatives": [rep],
               "missing_fields": [], "needs_manual_review": False, "review_reasons": [],
               "version_needs_manual_review": False, "version_review_reasons": [],
               "previous_versions": [], "updated_at": "2026-11-28T12:00:00+04:00"}
    history = [{**current, "source_email_id": 1, "created_at": current["updated_at"]}]
    _fake_api(monkeypatch, {
        "/api/v1/organizations": {"total": 1, "items": [{
            "organization_id": "ORG-001", "organization_name": "Org", "invited_contact_email": "info@x.test",
            "email_domain": "x.test", "invitation_thread_id": "t"}]},
        "/api/v1/responses": {"total": 1, "items": [current]},
        "/api/v1/responses/ORG-001": {"current": current, "history": history},
    })
    at = _page("ui/pages/organizations.py")
    markdown = "\n".join(m.value for m in at.markdown) + "\n".join(e.label for e in at.expander)
    assert MALICIOUS not in markdown
    assert "://" not in markdown and ":material/warning" not in markdown
    assert [t.value for t in at.text] == [MALICIOUS, MALICIOUS]  # rejection reason + quote
    assert MALICIOUS in _frame_values(at)  # names and contact details only inside tables


# ---------------------------------------------------------------- labels and client

@pytest.mark.parametrize("codes, mapping", [
    (db.RESPONSE_STATUSES, labels.RESPONSE_STATUSES),
    (db.PROCESSING_STATES, labels.PROCESSING_STATES),
    (db.REVIEW_REASONS, labels.REVIEW_REASONS),
    (db.MATCH_METHODS, labels.MATCH_METHODS),
    (db.LOG_STEPS, labels.LOG_STEPS),
    (db.LOG_OUTCOMES, labels.LOG_RESULTS),
])
def test_every_backend_code_has_an_azerbaijani_label(codes, mapping):
    assert set(codes) <= set(mapping), set(codes) - set(mapping)


def test_status_labels_match_requirements_and_use_allowed_colours():
    from app.ui.components.layout import BADGE_COLORS
    requirements = (ROOT / "docs" / "REQUIREMENTS.md").read_text(encoding="utf-8")
    for code, (label, colour) in labels.RESPONSE_STATUSES.items():
        assert f"| `{code}` | {label} |" in requirements
        assert colour in BADGE_COLORS
    for label, colour in labels.PROCESSING_STATES.values():
        assert colour in BADGE_COLORS


def test_unknown_codes_are_shown_unchanged():
    assert labels.response_status("NEW_STATUS") == ("NEW_STATUS", "gray")
    assert labels.response_status(None) == labels.NO_RESPONSE
    assert labels.review_reasons(["NEW_REASON", "OTHER"]) == "NEW_REASON, Digər səbəb"
    assert labels.review_reasons([]) == "—"
    assert labels.log_result("APPLIED") == "Nəticə yazıldı"


def test_api_client_processing_paths():
    seen = []

    def handler(request):
        seen.append(request.url.raw_path.decode())
        return httpx.Response(200, json={})
    client = httpx.Client(base_url="http://api.test", transport=httpx.MockTransport(handler))
    original = api_client.get_json
    try:
        api_client.get_json = lambda path, client=None: original(path, client=client_)
        client_ = client
        api_client.list_responses()
        api_client.get_response("ORG/../x?y")
        api_client.list_emails()
        api_client.get_email(7)
        api_client.get_review_queue()
    finally:
        api_client.get_json = original
    assert seen == ["/api/v1/responses", "/api/v1/responses/ORG%2F..%2Fx%3Fy", "/api/v1/emails",
                    "/api/v1/emails/7", "/api/v1/review-queue"]


def test_timestamps_are_shown_in_baku_time():
    assert labels.timestamp("2026-11-30T18:11:27.364Z") == "30.11.2026 22:11"
    assert labels.timestamp("2026-11-28T12:00:00+04:00") == "28.11.2026 12:00"
    assert labels.timestamp("not a date") == "not a date"
    assert labels.timestamp(None) == "—"
