"""P7.8 (#42): Phase 7 end to end, through the HTTP API only.

The ten demo emails go through the real Phase 5 pipeline (only the analyzer is replaced
by the fixture outputs). Then every review item is resolved with the Phase 7 write
routes, exactly as the review page does it, until the queue is empty:

- Type A  ORG-002 correct, ORG-004 approve, ORG-006 correct
- Type B  a matched email of ORG-001 -> correct ORG-001 -> resolve APPLIED
- Type C  an unmatched email -> manual match to ORG-003 -> resolve NO_CHANGE

Checks along the way: write protection, history is append-only, the CSV export
follows the result, and replaying the demo set changes nothing.
"""

import csv
import hashlib
import io

import pytest

from app import db
from tests.test_ui_processing import _process_demo_emails

WRITE = {"X-Event-Agent-Request": "1"}
REPS = [{"first_name": "Leyla", "last_name": "Quliyeva", "position": "Direktor", "email": None},
        {"first_name": "Tural", "last_name": "Əliyev", "position": "Mühəndis", "email": None}]


def _seed_pending(db_path, pid, *, org=None):
    """A fictional stored email waiting in NEEDS_REVIEW (Type B if ``org``, else Type C)."""
    conn = db.connect(db_path)
    try:
        email_id = db.insert_email(
            conn, source="demo", provider_message_id=pid, rfc_message_id=None, thread_id=None,
            sender_email="someone@example.test", subject=f"Cavab {pid}",
            body=f"Sintetik məktub {pid}", received_at="2026-12-01T10:00:00+04:00",
            content_fingerprint=hashlib.sha256(pid.encode()).hexdigest())
        if org:
            db.assign_email_match(conn, email_id, org, "EXACT_INVITED_CONTACT")
            db.add_processing_log(conn, email_id, "REVIEW", "AMBIGUOUS_DECISION")
        else:
            db.add_processing_log(conn, email_id, "MATCH", "ORGANIZATION_NOT_MATCHED")
        db.set_processing_state(conn, email_id, "NEEDS_REVIEW")
        return email_id
    finally:
        conn.close()


def _version_rows(db_path):
    conn = db.connect(db_path)
    try:
        return [tuple(row) for row in conn.execute("SELECT * FROM response_versions ORDER BY id")]
    finally:
        conn.close()


def _current(client, org):
    return client.get(f"/api/v1/responses/{org}").json()["current"]


def _post(client, path, body):
    response = client.post(f"/api/v1/review/{path}", json=body, headers=WRITE)
    assert response.status_code == 200, response.text
    return response.json()


def _correct(client, org, **data):
    body = {"expected_version_id": _current(client, org)["version_id"], "status": "CONFIRMED",
            "attending_count_stated": 2, "representatives": REPS, **data}
    return _post(client, f"responses/{org}/correct", body)


@pytest.fixture
def demo(api_db, client):
    _process_demo_emails(api_db)
    return client


def test_every_review_item_is_resolved_and_the_queue_empties(demo, api_db):
    client = demo
    type_b = _seed_pending(api_db, "e2e-matched", org="ORG-001")
    type_c = _seed_pending(api_db, "e2e-unmatched")

    queue = client.get("/api/v1/review-queue").json()
    assert [o["organization_id"] for o in queue["organizations"]] == ["ORG-002", "ORG-004", "ORG-006"]
    assert sorted(e["email_id"] for e in queue["emails"]) == [type_b, type_c]
    assert queue["total"] == 5
    before = _version_rows(api_db)

    # Write protection: a browser on another site, or a plain form post, writes nothing.
    org4 = _current(client, "ORG-004")["version_id"]
    path = "/api/v1/review/responses/ORG-004/approve"
    assert client.post(path, json={"expected_version_id": org4}).status_code == 403
    assert client.post(path, json={"expected_version_id": org4},
                       headers={**WRITE, "Origin": "http://evil.example"}).status_code == 403
    assert client.post(path, content=f"expected_version_id={org4}", headers={
        **WRITE, "Content-Type": "application/x-www-form-urlencoded"}).status_code == 415
    assert _version_rows(api_db) == before

    # Type A
    assert _correct(client, "ORG-002")["version_review_reasons"] == []
    approved = _post(client, "responses/ORG-004/approve", {"expected_version_id": org4})
    assert approved["source"] == "manual" and approved["status"] == "REJECTED"
    assert _correct(client, "ORG-006", status="PARTIAL", attending_count_stated=1,
                    representatives=REPS[:1])["status"] == "PARTIAL"

    # Repeating a decision on an old version is refused and writes nothing.
    stale = client.post(path, json={"expected_version_id": org4}, headers=WRITE)
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "STALE_VERSION"

    # Type B: correct the organization, then link the email to that manual version.
    manual = _correct(client, "ORG-001")
    _post(client, f"emails/{type_b}/resolve",
          {"outcome": "APPLIED", "manual_version_id": manual["version_id"]})

    # Type C: manual match, then close without a change.
    _post(client, f"emails/{type_c}/match", {"organization_id": "ORG-003"})
    _post(client, f"emails/{type_c}/resolve", {"outcome": "NO_CHANGE"})

    queue = client.get("/api/v1/review-queue").json()
    assert (queue["total"], queue["emails"], queue["organizations"]) == (0, [], [])

    # Append-only: every old version row is still there, unchanged; one manual version per decided organization (4).
    after = _version_rows(api_db)
    assert after[:len(before)] == before and len(after) == len(before) + 4
    for org in ("ORG-001", "ORG-002", "ORG-004", "ORG-006"):
        detail = client.get(f"/api/v1/responses/{org}").json()
        assert detail["current"]["source"] == "manual"
        assert any(v["source"] == "ai" for v in detail["history"])
    email_b = client.get(f"/api/v1/emails/{type_b}").json()
    email_c = client.get(f"/api/v1/emails/{type_c}").json()
    assert email_b["processing_state"] == "APPLIED"
    assert (email_c["processing_state"], email_c["match_method"]) == ("NO_CHANGE", "MANUAL")

    # Filters and export follow the result.
    assert client.get("/api/v1/responses", params={"needs_review": "true"}).json()["items"] == []
    export = client.get("/api/v1/responses/export.csv")
    rows = list(csv.DictReader(io.StringIO(export.content.decode("utf-8-sig"))))
    assert len(rows) == 7
    assert {row["Əl ilə yoxlama"] for row in rows} == {"Xeyr"}
    org6 = next(row for row in rows if row["Təşkilat ID"] == "ORG-006")
    assert (org6["Status"], org6["Nümayəndə 1 soyad"]) == ("Qismən təsdiqləndi", "Quliyeva")


def test_replaying_the_demo_set_after_manual_review_changes_nothing(demo, api_db):
    client = demo
    _post(client, "responses/ORG-004/approve",
          {"expected_version_id": _current(client, "ORG-004")["version_id"]})
    _correct(client, "ORG-006", status="PARTIAL", attending_count_stated=1, representatives=REPS[:1])
    before = _version_rows(api_db)
    currents = {org: _current(client, org) for org in ("ORG-004", "ORG-006")}

    _process_demo_emails(api_db)            # same ten emails again: all are duplicates

    assert _version_rows(api_db) == before
    for org, current in currents.items():
        assert _current(client, org) == current
    assert client.get("/api/v1/review-queue").json()["organizations"][0]["organization_id"] == "ORG-002"
