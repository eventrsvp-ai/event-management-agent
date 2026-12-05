"""P7.6 (#40): manual review write endpoints and their protection (design §10).

The business rules are covered in test_manual_review.py; these tests check the
HTTP contract: protection layers, status codes, Azerbaijani error format, no leaks.
"""

import hashlib

import pytest

from app import db
from tests.test_ui_processing import _process_demo_emails

HEADERS = {"X-Event-Agent-Request": "1"}
FULL_REPS = [
    {"first_name": "Leyla", "last_name": "Quliyeva", "position": "Direktor", "email": None},
    {"first_name": "Tural", "last_name": "Əliyev", "position": "Mühəndis", "email": None},
]


@pytest.fixture
def processed(client, api_db):
    _process_demo_emails(api_db)
    return client


def version_of(client, org):
    return client.get(f"/api/v1/responses/{org}").json()["current"]["version_id"]


def post(client, path, body, **headers):
    return client.post(path, json=body, headers={**HEADERS, **headers})


def pending_email(db_path, pid, *, org=None, reason="AMBIGUOUS_DECISION"):
    conn = db.connect(db_path)
    try:
        email_id = db.insert_email(
            conn, source="demo", provider_message_id=pid, rfc_message_id=None, thread_id=None,
            sender_email="someone@example.test", subject=pid, body=f"SECRET BODY {pid}",
            received_at="2026-11-20T10:00:00+04:00",
            content_fingerprint=hashlib.sha256(pid.encode()).hexdigest())
        if org:
            db.assign_email_match(conn, email_id, org, "EXACT_INVITED_CONTACT")
        step = "MATCH" if reason in db.MATCH_FAILURE_RESULTS else "REVIEW"
        db.add_processing_log(conn, email_id, step, reason)
        db.set_processing_state(conn, email_id, "NEEDS_REVIEW")
        return email_id
    finally:
        conn.close()


def table_counts(db_path):
    conn = db.connect(db_path)
    try:
        return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in db.EXPECTED_TABLES}
    finally:
        conn.close()


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    detail = response.json()["detail"]
    assert detail["code"] == code
    assert any(ch in detail["message"] for ch in "əığüöçşƏ")


# ---------------------------------------------------------------- success paths

def test_approve_returns_the_new_current_response(processed):
    response = post(processed, "/api/v1/review/responses/ORG-004/approve",
                    {"expected_version_id": version_of(processed, "ORG-004")})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "manual" and body["version_review_reasons"] == []
    assert processed.get("/api/v1/review-queue").json()["organizations"][0]["organization_id"] != "ORG-004"


def test_correct_then_match_then_resolve_applied(processed, api_db):
    email_id = pending_email(api_db, "late", reason="ORGANIZATION_NOT_MATCHED")
    matched = post(processed, f"/api/v1/review/emails/{email_id}/match", {"organization_id": "ORG-006"})
    assert matched.status_code == 200, matched.text
    assert matched.json()["match_method"] == "MANUAL"
    assert "body" not in matched.json()

    corrected = post(processed, "/api/v1/review/responses/ORG-006/correct", {
        "expected_version_id": version_of(processed, "ORG-006"), "status": "CONFIRMED",
        "attending_count_stated": 2, "representatives": FULL_REPS,
        "contact_details": {"phone": "+994 12 000 00 00"}})
    assert corrected.status_code == 200, corrected.text
    version_id = corrected.json()["version_id"]
    assert corrected.json()["contact_details"]["phone"] == "+994 12 000 00 00"

    resolved = post(processed, f"/api/v1/review/emails/{email_id}/resolve",
                    {"outcome": "APPLIED", "manual_version_id": version_id})
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["processing_state"] == "APPLIED"
    queue = processed.get("/api/v1/review-queue").json()
    assert email_id not in [item["email_id"] for item in queue["emails"]]
    assert "ORG-006" not in [item["organization_id"] for item in queue["organizations"]]


def test_resolve_no_change(processed, api_db):
    email_id = pending_email(api_db, "nc", org="ORG-001")
    response = post(processed, f"/api/v1/review/emails/{email_id}/resolve", {"outcome": "NO_CHANGE"})
    assert response.status_code == 200 and response.json()["processing_state"] == "NO_CHANGE"
    assert not processed.get("/api/v1/responses/ORG-001").json()["current"]["needs_manual_review"]


# ---------------------------------------------------------------- error codes

def test_error_codes(processed, api_db):
    v = version_of(processed, "ORG-004")
    assert_error(post(processed, "/api/v1/review/responses/ORG-999/approve",
                      {"expected_version_id": 1}), 404, "ORGANIZATION_NOT_FOUND")
    assert_error(post(processed, "/api/v1/review/responses/ORG-004/approve",
                      {"expected_version_id": v + 100}), 409, "STALE_VERSION")
    assert_error(post(processed, "/api/v1/review/responses/ORG-006/approve",
                      {"expected_version_id": version_of(processed, "ORG-006")}), 422, "INVALID_DECISION")
    assert_error(post(processed, "/api/v1/review/emails/99999/resolve", {"outcome": "NO_CHANGE"}),
                 404, "EMAIL_NOT_FOUND")
    assert_error(post(processed, "/api/v1/review/emails/1/resolve", {"outcome": "NO_CHANGE"}),
                 409, "NOT_IN_REVIEW")
    assert_error(post(processed, "/api/v1/review/emails/10/match", {"organization_id": "ORG-001"}),
                 409, "DUPLICATE_EMAIL")
    assert_error(post(processed, "/api/v1/review/emails/1/match", {"organization_id": "ORG-001"}),
                 409, "ALREADY_MATCHED")
    email_id = pending_email(api_db, "err", org="ORG-003")
    assert_error(post(processed, f"/api/v1/review/emails/{email_id}/resolve",
                      {"outcome": "APPLIED", "manual_version_id": 99999}), 404, "VERSION_NOT_FOUND")


@pytest.mark.parametrize("path, body", [
    ("/api/v1/review/responses/ORG-004/approve", {}),
    ("/api/v1/review/responses/ORG-004/approve", {"expected_version_id": "1"}),
    ("/api/v1/review/responses/ORG-004/approve", {"expected_version_id": 1, "force": True}),
    ("/api/v1/review/responses/ORG-006/correct", {"expected_version_id": 1, "status": "NEEDS_REVIEW"}),
    ("/api/v1/review/responses/ORG-006/correct",
     {"expected_version_id": 1, "status": "CONFIRMED", "representatives": [{"nick": "x"}]}),
    ("/api/v1/review/emails/1/resolve", {"outcome": "DONE"}),
    ("/api/v1/review/emails/1/match", {"organization_id": 7}),
])
def test_malformed_bodies_get_invalid_decision(processed, api_db, path, body):
    before = table_counts(api_db)
    assert_error(post(processed, path, body), 422, "INVALID_DECISION")
    assert table_counts(api_db) == before


def test_responses_never_contain_bodies_or_ai_output(processed, api_db):
    email_id = pending_email(api_db, "leak", org="ORG-001")
    response = post(processed, f"/api/v1/review/emails/{email_id}/resolve", {"outcome": "NO_CHANGE"})
    assert "SECRET BODY" not in response.text and "ai_output" not in response.text


# ---------------------------------------------------------------- protection (§10.1)

def test_missing_custom_header_is_refused(processed, api_db):
    before = table_counts(api_db)
    response = processed.post("/api/v1/review/responses/ORG-004/approve",
                              json={"expected_version_id": version_of(processed, "ORG-004")})
    assert_error(response, 403, "MISSING_REQUEST_HEADER")
    response = post(processed, "/api/v1/review/responses/ORG-004/approve",
                    {"expected_version_id": version_of(processed, "ORG-004")},
                    **{"X-Event-Agent-Request": "yes"})
    assert_error(response, 403, "MISSING_REQUEST_HEADER")
    assert table_counts(api_db) == before


@pytest.mark.parametrize("origin", ["https://evil.example", "http://127.0.0.1:9999", "null",
                                   "http://localhost.evil.example:8501"])
def test_foreign_origin_is_refused(processed, api_db, origin):
    before = table_counts(api_db)
    response = post(processed, "/api/v1/review/responses/ORG-004/approve",
                    {"expected_version_id": version_of(processed, "ORG-004")}, Origin=origin)
    assert_error(response, 403, "ORIGIN_NOT_ALLOWED")
    assert table_counts(api_db) == before


@pytest.mark.parametrize("origin", ["http://127.0.0.1:8501", "http://localhost:8501"])
def test_local_ui_origin_is_allowed(processed, origin):
    response = post(processed, "/api/v1/review/responses/ORG-004/approve",
                    {"expected_version_id": version_of(processed, "ORG-004")}, Origin=origin)
    assert response.status_code == 200


@pytest.mark.parametrize("content_type, payload", [
    ("text/plain", '{"expected_version_id": 1}'),
    ("application/x-www-form-urlencoded", "expected_version_id=1"),
    ("multipart/form-data; boundary=x", "--x--"),
])
def test_non_json_bodies_are_refused(processed, api_db, content_type, payload):
    before = table_counts(api_db)
    response = processed.post("/api/v1/review/responses/ORG-004/approve", content=payload,
                              headers={**HEADERS, "Content-Type": content_type})
    assert_error(response, 415, "UNSUPPORTED_MEDIA_TYPE")
    assert table_counts(api_db) == before


def test_wrong_host_is_refused(processed):
    response = processed.post("/api/v1/review/responses/ORG-004/approve",
                              json={"expected_version_id": 1},
                              headers={**HEADERS, "Host": "attacker.example"})
    assert response.status_code == 400


def test_no_cors_headers_and_preflight_is_not_granted(processed):
    response = processed.options("/api/v1/review/responses/ORG-004/approve", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "x-event-agent-request,content-type"})
    assert "access-control-allow-origin" not in {k.lower() for k in response.headers}
    assert response.status_code in (403, 405)


def test_read_endpoints_still_need_no_header(processed):
    assert processed.get("/api/v1/review-queue").status_code == 200
    assert processed.get("/api/v1/responses").status_code == 200


def test_body_that_is_not_utf8_gets_the_shared_error_format(processed):
    """Found in manual QA: a non-UTF-8 body returned FastAPI's English 400 text."""
    response = processed.post("/api/v1/review/emails/1/match", content=b'{"organization_id":"ORG-\xe9"}',
                              headers={"X-Event-Agent-Request": "1", "Content-Type": "application/json"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INVALID_DECISION"
