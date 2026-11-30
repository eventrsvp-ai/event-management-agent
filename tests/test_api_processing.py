"""Read-only Phase 5 processing API endpoints."""

import hashlib

import pytest

from app import db


def _insert_email(conn, provider_message_id, *, organization_id=None):
    organization = db.get_organization(conn, organization_id) if organization_id else None
    email_id = db.insert_email(
        conn,
        source="demo",
        provider_message_id=provider_message_id,
        rfc_message_id=f"<{provider_message_id}@example.test>",
        thread_id="test-thread",
        sender_email=(
            organization["invited_contact_email"] if organization else "sender@example.test"
        ),
        subject="Processing API test",
        body=f"Email body for {provider_message_id}",
        received_at="2026-11-28T12:00:00+04:00",
        content_fingerprint=hashlib.sha256(provider_message_id.encode()).hexdigest(),
    )
    if organization_id:
        db.assign_email_match(conn, email_id, organization_id, "EXACT_INVITED_CONTACT")
    return email_id


def _seed_response(conn, *, organization_id="ORG-001", review_reasons=None):
    source_email_id = _insert_email(conn, "response-email-1", organization_id=organization_id)
    db.add_processing_log(
        conn,
        source_email_id,
        "VALIDATE",
        "OK",
        ai_output={"private": "sk-test-secret-value"},
        error="api_key=technical-secret-value",
    )
    db.create_response_version(
        conn,
        organization_id=organization_id,
        status="CONFIRMED",
        source="ai",
        response_type="INITIAL_REPLY",
        source_email_id=source_email_id,
        contact_details={key: None for key in db.CONTACT_DETAIL_KEYS},
        representatives=[{
            "first_name": "Aysel",
            "last_name": "Mammadova",
            "position": "Director",
            "email": None,
        }],
        review_reasons=review_reasons,
    )
    return source_email_id


def test_response_list_and_detail_return_current_response_and_history(client, api_db):
    conn = db.connect(api_db)
    email_id = _seed_response(conn)
    db.create_response_version(
        conn,
        organization_id="ORG-001",
        status="PARTIAL",
        source="manual",
        representatives=[{
            "first_name": "Aysel",
            "last_name": "Mammadova",
            "position": "Director",
            "email": None,
        }],
    )
    conn.close()

    listed = client.get("/api/v1/responses")
    detail = client.get("/api/v1/responses/ORG-001")

    assert listed.status_code == 200
    item = next(item for item in listed.json()["items"] if item["organization_id"] == "ORG-001")
    assert item["status"] == "PARTIAL"
    assert item["contact_email"]
    assert item["response_sender_email"]
    assert item["representatives"][0]["first_name"] == "Aysel"
    assert detail.status_code == 200
    assert detail.json()["current"]["version_number"] == 2
    assert [version["version_number"] for version in detail.json()["history"]] == [1, 2]
    assert email_id > 0


def test_email_list_omits_body_and_email_detail_omits_ai_output_and_errors(client, api_db):
    conn = db.connect(api_db)
    email_id = _seed_response(conn)
    conn.close()

    listed = client.get("/api/v1/emails")
    detail = client.get(f"/api/v1/emails/{email_id}")

    assert listed.status_code == 200
    listed_item = next(item for item in listed.json()["items"] if item["email_id"] == email_id)
    assert "body" not in listed_item
    assert listed_item["processing_state"] == "RECEIVED"
    assert detail.status_code == 200
    body = detail.json()
    assert body["body"] == "Email body for response-email-1"
    validation_log = next(log for log in body["processing_logs"] if log["step"] == "VALIDATE")
    assert validation_log["result"] == "OK"
    assert "ai_output" not in detail.text
    assert all("error" not in log for log in body["processing_logs"])
    assert "sk-test-secret-value" not in detail.text
    assert "technical-secret-value" not in detail.text


def test_review_queue_returns_email_and_organization_items(client, api_db):
    conn = db.connect(api_db)
    _seed_response(conn, review_reasons=["MISSING_REQUIRED_FIELD"])
    review_email = _insert_email(conn, "review-email")
    db.add_processing_log(conn, review_email, "REVIEW", "VALIDATION_FAILED")
    db.set_processing_state(conn, review_email, "NEEDS_REVIEW")
    failed_email = _insert_email(conn, "failed-email")
    db.add_processing_log(
        conn,
        failed_email,
        "ANALYZE",
        "FAILED",
        error="api_key=synthetic-secret-value",
    )
    db.set_processing_state(conn, failed_email, "FAILED")
    conn.close()

    response = client.get("/api/v1/review-queue")

    assert response.status_code == 200
    queue = response.json()
    assert queue["total"] == (
        len(queue["emails"]) + len(queue["organizations"]) + len(queue["failed"])
    )
    assert queue["emails"][0]["email_id"] == review_email
    assert queue["emails"][0]["review_reasons"] == ["VALIDATION_FAILED"]
    assert queue["organizations"][0]["organization_id"] == "ORG-001"
    assert queue["organizations"][0]["organization_review_reasons"] == ["MISSING_REQUIRED_FIELD"]
    assert queue["failed"][0]["email_id"] == failed_email
    assert queue["failed"][0]["provider_message_id"] == "failed-email"
    assert "error" not in queue["failed"][0]
    assert "synthetic-secret-value" not in response.text


@pytest.mark.parametrize(
    "path,code",
    [
        ("/api/v1/responses/ORG-999", "ORGANIZATION_NOT_FOUND"),
        ("/api/v1/emails/99999", "EMAIL_NOT_FOUND"),
    ],
)
def test_missing_processing_records_use_safe_404(path, code, client):
    response = client.get(path)

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == code
    assert response.json()["detail"]["message"]


def test_existing_organization_without_response_returns_safe_404(client):
    response = client.get("/api/v1/responses/ORG-001")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "RESPONSE_NOT_FOUND"


def test_processing_endpoints_do_not_write_to_database(client, api_db):
    conn = db.connect(api_db)
    email_id = _seed_response(conn)
    before = {
        table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in db.EXPECTED_TABLES
    }
    conn.close()

    for path in (
        "/api/v1/responses",
        "/api/v1/responses/ORG-001",
        "/api/v1/emails",
        f"/api/v1/emails/{email_id}",
        "/api/v1/review-queue",
    ):
        assert client.get(path).status_code == 200

    conn = db.connect(api_db)
    after = {
        table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in db.EXPECTED_TABLES
    }
    conn.close()
    assert after == before


def test_unexpected_results_are_not_exposed(client):
    responses = [
        client.get("/api/v1/responses"),
        client.get("/api/v1/emails"),
        client.get("/api/v1/review-queue"),
        client.get("/openapi.json"),
    ]

    for response in responses:
        assert response.status_code == 200
        assert "expected_ai_output" not in response.text
        assert "expected_results.json" not in response.text
