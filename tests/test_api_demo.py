"""Demo email endpoints expose only the synthetic source emails."""

import hashlib
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.api.dependencies import get_settings
from app.api.main import app
from tests.conftest import make_settings

DEMO_DIR = Path(__file__).resolve().parents[1] / "data" / "demo"
EMAILS = json.loads((DEMO_DIR / "emails.json").read_text(encoding="utf-8"))
EXPECTED = json.loads((DEMO_DIR / "expected_results.json").read_text(encoding="utf-8"))
SOURCE_FIELDS = {"source", "provider_message_id", "rfc_message_id", "thread_id", "sender_email",
                 "subject", "received_at", "body"}


def test_list_returns_all_ten_source_emails(client):
    response = client.get("/api/v1/demo/emails")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 10 and body["synthetic"] is True and body["processed"] is False
    assert body["items"] == EMAILS
    assert all(set(item) == SOURCE_FIELDS for item in body["items"])


def test_single_demo_email(client):
    response = client.get("/api/v1/demo/emails/demo-007")
    assert response.status_code == 200
    assert response.json() == next(e for e in EMAILS if e["provider_message_id"] == "demo-007")


def test_unknown_demo_email_is_404(client):
    response = client.get("/api/v1/demo/emails/demo-999")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "DEMO_EMAIL_NOT_FOUND"


def test_expected_results_are_never_exposed(client):
    texts = [client.get("/api/v1/demo/emails").text]
    texts += [client.get(f"/api/v1/demo/emails/{e['provider_message_id']}").text for e in EMAILS]
    for text in texts:
        for marker in ("expected_", "review_reasons", "needs_manual_review", "MISSING_REQUIRED_FIELD",
                       "MORE_THAN_TWO_REPRESENTATIVES", "AMBIGUOUS_DECISION", "duplicate_of"):
            assert marker not in text, marker
    openapi = client.get("/openapi.json").text
    assert "expected_ai_output" not in openapi
    assert "expected_results.json" not in openapi


def test_demo_endpoints_do_not_ingest_emails(client, api_db):
    client.get("/api/v1/demo/emails")
    client.get("/api/v1/demo/emails/demo-001")
    conn = db.connect(api_db)
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("emails", "responses", "response_versions", "processing_logs")}
    conn.close()
    assert counts == {"emails": 0, "responses": 0, "response_versions": 0, "processing_logs": 0}


def test_processed_flag_is_true_when_any_demo_processing_step_is_logged(client, api_db):
    email = EMAILS[0]
    conn = db.connect(api_db)
    db.insert_email(
        conn,
        source=email["source"],
        provider_message_id=email["provider_message_id"],
        rfc_message_id=email["rfc_message_id"],
        thread_id=email["thread_id"],
        sender_email=email["sender_email"],
        subject=email["subject"],
        body=email["body"],
        received_at=email["received_at"],
        content_fingerprint=hashlib.sha256(email["provider_message_id"].encode()).hexdigest(),
    )
    email_id = db.get_email_by_provider_id(
        conn, email["source"], email["provider_message_id"]
    )["id"]
    db.add_processing_log(conn, email_id, "INGEST", "OK")
    conn.close()

    response = client.get("/api/v1/demo/emails")

    assert response.status_code == 200
    assert response.json()["processed"] is True


def test_processed_flag_stays_false_for_unprocessed_stored_email(client, api_db):
    email = EMAILS[0]
    conn = db.connect(api_db)
    db.insert_email(
        conn,
        source=email["source"],
        provider_message_id=email["provider_message_id"],
        rfc_message_id=email["rfc_message_id"],
        thread_id=email["thread_id"],
        sender_email=email["sender_email"],
        subject=email["subject"],
        body=email["body"],
        received_at=email["received_at"],
        content_fingerprint=hashlib.sha256(email["provider_message_id"].encode()).hexdigest(),
    )
    conn.close()

    response = client.get("/api/v1/demo/emails")

    assert response.status_code == 200
    assert response.json()["processed"] is False


def test_demo_list_still_works_without_a_database(tmp_path):
    missing = tmp_path / "missing" / "none.db"
    app.dependency_overrides[get_settings] = lambda: make_settings(missing)
    try:
        response = TestClient(app, base_url="http://127.0.0.1").get("/api/v1/demo/emails")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["processed"] is False
    assert not missing.exists()
