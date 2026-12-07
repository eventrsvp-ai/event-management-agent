"""Organization endpoints read the SQLite database through app.db helpers."""

import csv
from pathlib import Path

from fastapi.testclient import TestClient

from app import bootstrap, db
from app.api.dependencies import get_settings
from app.api.main import app
from tests.conftest import make_settings

DEMO_CSV = Path(__file__).resolve().parents[1] / "data" / "demo" / "organizations.csv"


def _csv_rows(path=DEMO_CSV):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_list_returns_the_seven_demo_organizations(client):
    response = client.get("/api/v1/organizations")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 7
    assert body["items"] == sorted([{**r, "initial_status": "WAITING"} for r in _csv_rows()], key=lambda r: r["organization_id"])


def test_single_organization(client):
    response = client.get("/api/v1/organizations/ORG-006")
    assert response.status_code == 200
    assert response.json()["invited_contact_email"] == "secretary@caspian-data-institute.example.test"


def test_unknown_organization_is_404(client):
    response = client.get("/api/v1/organizations/ORG-999")
    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "ORGANIZATION_NOT_FOUND",
                                          "message": "Təşkilat tapılmadı."}}


def test_data_comes_from_the_database_not_hardcoded(tmp_path):
    other_csv = tmp_path / "orgs.csv"
    with open(other_csv, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(db.ORGANIZATION_CSV_HEADERS)
        writer.writerow(["ORG-X1", "Test Org", "a@test-org.example.test", "test-org.example.test", "t-x1"])
    path = tmp_path / "other.db"
    bootstrap.run(path, other_csv)
    app.dependency_overrides[get_settings] = lambda: make_settings(path)
    try:
        body = TestClient(app, base_url="http://127.0.0.1").get("/api/v1/organizations").json()
    finally:
        app.dependency_overrides.clear()
    assert body["total"] == 1 and body["items"][0]["organization_id"] == "ORG-X1"


def test_missing_database_returns_503_and_creates_nothing(tmp_path):
    missing = tmp_path / "nope" / "none.db"
    app.dependency_overrides[get_settings] = lambda: make_settings(missing)
    try:
        response = TestClient(app, base_url="http://127.0.0.1").get("/api/v1/organizations")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "DATABASE_NOT_INITIALIZED"
    assert "python -m app.bootstrap" in response.json()["detail"]["message"]
    assert not missing.exists()


def test_uninitialized_database_file_returns_503(tmp_path):
    empty = tmp_path / "empty.db"
    empty.touch()
    app.dependency_overrides[get_settings] = lambda: make_settings(empty)
    try:
        response = TestClient(app, base_url="http://127.0.0.1").get("/api/v1/organizations")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503


def test_organization_endpoints_do_not_write(client, api_db):
    conn = db.connect(api_db)
    before = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in db.EXPECTED_TABLES}
    conn.close()
    client.get("/api/v1/organizations")
    client.get("/api/v1/organizations/ORG-001")
    conn = db.connect(api_db)
    after = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in db.EXPECTED_TABLES}
    conn.close()
    assert before == after
