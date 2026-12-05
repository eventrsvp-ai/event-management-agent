"""P7.2 (#36): search and filter parameters on the read-only processing API.

The ten demo emails go through the real pipeline (only the analyzer is replaced by the
fixture outputs), so every filter is checked against real stored data. Each filtered
result must equal the unfiltered list filtered in Python, in the same order.
"""

import hashlib

import pytest

from app import db
from tests.test_ui_processing import _process_demo_emails


@pytest.fixture
def processed(client, api_db):
    _process_demo_emails(api_db)
    return client


def _items(client, path, **params):
    response = client.get(path, params=params)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total"] == len(payload["items"])
    return payload["items"]


def _ids(items, key):
    return [item[key] for item in items]


# ---------------------------------------------------------------- responses

def test_responses_without_filters_are_unchanged(processed):
    items = _items(processed, "/api/v1/responses")
    assert _ids(items, "organization_id") == sorted(_ids(items, "organization_id"))
    assert len(items) == 7


@pytest.mark.parametrize("status", db.RESPONSE_STATUSES)
def test_responses_filter_by_status(processed, status):
    everything = _items(processed, "/api/v1/responses")
    filtered = _items(processed, "/api/v1/responses", status=status)
    assert _ids(filtered, "organization_id") == [
        item["organization_id"] for item in everything if item["status"] == status]


def test_responses_filter_by_aggregate_flag_and_version_reasons(processed):
    everything = _items(processed, "/api/v1/responses")
    flagged = _items(processed, "/api/v1/responses", needs_review="true")
    clean = _items(processed, "/api/v1/responses", needs_review="false")
    type_a = _items(processed, "/api/v1/responses", version_review="true")
    assert _ids(flagged, "organization_id") == [
        i["organization_id"] for i in everything if i["needs_manual_review"]]
    assert _ids(clean, "organization_id") == [
        i["organization_id"] for i in everything if not i["needs_manual_review"]]
    assert _ids(type_a, "organization_id") == [
        i["organization_id"] for i in everything if i["version_review_reasons"]]
    assert _ids(type_a, "organization_id") == ["ORG-002", "ORG-004", "ORG-006"]


def test_responses_search_by_id_and_name_is_case_insensitive(processed):
    everything = {i["organization_id"]: i for i in _items(processed, "/api/v1/responses")}
    names = {org["organization_id"]: org["organization_name"]
             for org in processed.get("/api/v1/organizations").json()["items"]}
    assert _ids(_items(processed, "/api/v1/responses", q="org-003"), "organization_id") == ["ORG-003"]
    assert names["ORG-002"].startswith("Northwind")
    assert _ids(_items(processed, "/api/v1/responses", q="NORTHWIND"), "organization_id") == ["ORG-002"]
    # Azerbaijani letters: casefold comparison, collapsed whitespace
    word = names["ORG-001"].split()[0]
    assert _ids(_items(processed, "/api/v1/responses", q=f"  {word.casefold()} "),
                "organization_id") == ["ORG-001"]
    assert set(everything) >= {"ORG-001", "ORG-002"}
    assert _items(processed, "/api/v1/responses", q="no such organization") == []


def test_responses_filters_combine(processed):
    everything = _items(processed, "/api/v1/responses")
    combined = _items(processed, "/api/v1/responses", status="CONFIRMED", needs_review="true")
    assert _ids(combined, "organization_id") == [
        i["organization_id"] for i in everything
        if i["status"] == "CONFIRMED" and i["needs_manual_review"]]


# ---------------------------------------------------------------- emails

@pytest.mark.parametrize("state", db.PROCESSING_STATES)
def test_emails_filter_by_state(processed, state):
    everything = _items(processed, "/api/v1/emails")
    filtered = _items(processed, "/api/v1/emails", state=state)
    assert _ids(filtered, "email_id") == [
        i["email_id"] for i in everything if i["processing_state"] == state]


def test_emails_filter_by_match(processed):
    everything = _items(processed, "/api/v1/emails")
    matched = _items(processed, "/api/v1/emails", matched="true")
    unmatched = _items(processed, "/api/v1/emails", matched="0")
    assert _ids(matched, "email_id") == [
        i["email_id"] for i in everything if i["matched_organization_id"]]
    assert _ids(unmatched, "email_id") == [
        i["email_id"] for i in everything if not i["matched_organization_id"]]
    assert len(matched) + len(unmatched) == len(everything)


def _seed_review_emails(db_path):
    """One unmatched and one matched email waiting in NEEDS_REVIEW."""
    conn = db.connect(db_path)
    try:
        ids = []
        for pid, org, reason in (("review-unmatched", None, "ORGANIZATION_NOT_MATCHED"),
                                 ("review-matched", "ORG-001", "AMBIGUOUS_DECISION")):
            email_id = db.insert_email(
                conn, source="demo", provider_message_id=pid, rfc_message_id=None,
                thread_id=None, sender_email="reviewer-test@example.test", subject=pid,
                body=f"body {pid}", received_at="2026-12-01T10:00:00+04:00",
                content_fingerprint=hashlib.sha256(pid.encode()).hexdigest())
            if org:
                db.assign_email_match(conn, email_id, org, "MANUAL")
            step = "MATCH" if reason in db.MATCH_FAILURE_RESULTS else "REVIEW"
            db.add_processing_log(conn, email_id, step, reason)
            db.set_processing_state(conn, email_id, "NEEDS_REVIEW")
            ids.append(email_id)
        return ids
    finally:
        conn.close()


def test_emails_filter_by_current_review_reason(processed, api_db):
    unmatched, matched = _seed_review_emails(api_db)
    assert _ids(_items(processed, "/api/v1/emails", reason="ORGANIZATION_NOT_MATCHED"),
                "email_id") == [unmatched]
    assert _ids(_items(processed, "/api/v1/emails", reason="AMBIGUOUS_DECISION", matched="true"),
                "email_id") == [matched]
    queue = processed.get("/api/v1/review-queue").json()["emails"]
    reasons = {reason for item in queue for reason in item["review_reasons"]}
    assert reasons, "the demo set has emails waiting for review"
    for reason in reasons:
        expected = [i["email_id"] for i in queue if reason in i["review_reasons"]]
        assert _ids(_items(processed, "/api/v1/emails", reason=reason), "email_id") == expected


def test_emails_search_sender_subject_and_provider_id(processed):
    everything = _items(processed, "/api/v1/emails")
    first = everything[0]
    by_pid = _items(processed, "/api/v1/emails", q=first["provider_message_id"].upper())
    assert first["email_id"] in _ids(by_pid, "email_id")
    domain = first["sender_email"].split("@", 1)[1]
    by_sender = _items(processed, "/api/v1/emails", q=domain)
    assert _ids(by_sender, "email_id") == [
        i["email_id"] for i in everything
        if domain in i["sender_email"] or domain in (i["subject"] or "").casefold()
        or domain in i["provider_message_id"].casefold()]
    assert _items(processed, "/api/v1/emails", q="zzz-not-present-zzz") == []


def test_email_list_never_contains_bodies(processed):
    for params in ({}, {"q": "demo"}, {"state": "NEEDS_REVIEW"}, {"matched": "false"}):
        for item in _items(processed, "/api/v1/emails", **params):
            assert "body" not in item and "content_fingerprint" not in item


# ---------------------------------------------------------------- invalid values

@pytest.mark.parametrize("path, params", [
    ("/api/v1/responses", {"status": "MAYBE"}),
    ("/api/v1/responses", {"needs_review": "yes"}),
    ("/api/v1/responses", {"version_review": "2"}),
    ("/api/v1/responses", {"q": "x" * 201}),
    ("/api/v1/emails", {"state": "DONE"}),
    ("/api/v1/emails", {"matched": "maybe"}),
    ("/api/v1/emails", {"reason": "NOT_A_REASON"}),
    ("/api/v1/emails", {"q": "x" * 201}),
])
def test_invalid_filter_values_return_azerbaijani_422(processed, path, params):
    response = processed.get(path, params=params)
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "INVALID_FILTER"
    assert any(char in detail["message"] for char in "əığüöçş")


def test_empty_filter_values_are_ignored(processed):
    assert _items(processed, "/api/v1/responses", q="  ", status="") == \
        _items(processed, "/api/v1/responses")


def test_search_text_is_not_interpreted_as_sql(processed):
    for text in ("%", "_", "' OR 1=1 --", "\\"):
        assert _items(processed, "/api/v1/emails", q=text) == [
            i for i in _items(processed, "/api/v1/emails")
            if any(db.normalize_name(text) in db.normalize_name(str(v or ""))
                   for v in (i["sender_email"], i["subject"], i["provider_message_id"]))]


# ---------------------------------------------------------------- Type A (P7-9)

def test_organization_flagged_only_by_pending_email_is_not_type_a(client, api_db):
    conn = db.connect(api_db)
    try:
        source = db.insert_email(
            conn, source="demo", provider_message_id="type-a-source", rfc_message_id=None,
            thread_id=None, sender_email="a@example.test", subject="s", body="b",
            received_at="2026-11-28T10:00:00+04:00",
            content_fingerprint=hashlib.sha256(b"type-a-source").hexdigest())
        db.assign_email_match(conn, source, "ORG-001", "MANUAL")
        db.create_response_version(conn, organization_id="ORG-001", status="REJECTED",
                                   source="ai", response_type="INITIAL_REPLY",
                                   source_email_id=source)
        pending = db.insert_email(
            conn, source="demo", provider_message_id="type-a-pending", rfc_message_id=None,
            thread_id=None, sender_email="a@example.test", subject="s", body="b2",
            received_at="2026-11-28T11:00:00+04:00",
            content_fingerprint=hashlib.sha256(b"type-a-pending").hexdigest())
        db.assign_email_match(conn, pending, "ORG-001", "MANUAL")
        db.add_processing_log(conn, pending, "REVIEW", "AMBIGUOUS_DECISION")
        db.set_processing_state(conn, pending, "NEEDS_REVIEW")
    finally:
        conn.close()

    queue = client.get("/api/v1/review-queue").json()
    assert queue["organizations"] == []
    assert [item["email_id"] for item in queue["emails"]] == [pending]
    flagged = _items(client, "/api/v1/responses", needs_review="true")
    assert _ids(flagged, "organization_id") == ["ORG-001"]
    assert _items(client, "/api/v1/responses", version_review="true") == []


@pytest.mark.parametrize("path", ["/api/v1/emails?state=NEEDS_REVIEW&state=APPLIED",
                                  "/api/v1/responses?status=PARTIAL&status=REJECTED",
                                  "/api/v1/responses?q=a&q=b"])
def test_repeated_filter_is_refused_not_last_one_wins(client, path):
    response = client.get(path)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INVALID_FILTER"
    assert "bir dəfə" in response.json()["detail"]["message"]
