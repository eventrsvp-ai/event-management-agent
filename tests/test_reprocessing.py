"""P5.12 tests against the P5.10 draft using test-only matching adapters."""
from dataclasses import replace

import pytest
from app import db
from app.agent.reprocessing import retry_failed, retry_all_failed
from app.agent.pipeline import IntegrationNotReadyError
from tests.test_processing_pipeline import (conn, deps, run, fake, failure, EMAILS)


def test_failed_email_succeeds_once_and_keeps_attempt_logs(conn):
    first = run(conn, failure)
    assert first.final_state == "FAILED"
    before = db.get_processing_logs(conn, first.email_id)
    result = retry_failed(conn, first.email_id, dependencies=deps(), analyzer=fake(conn))
    assert result.final_state == "APPLIED"
    assert result.email_id == first.email_id
    logs = db.get_processing_logs(conn, result.email_id)
    assert logs[:len(before)] == before
    states = [l["result"] for l in logs if l["step"] == "STATE_CHANGE"]
    assert states == ["RECEIVED", "FAILED", "RECEIVED", "ANALYZED", "APPLIED"]
    assert conn.execute("SELECT COUNT(*) FROM emails").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM response_versions").fetchone()[0] == 1
    def forbidden(*args, **kwargs):
        pytest.fail("successful email was retried")
    assert retry_failed(conn, result.email_id, analyzer=forbidden).action == "not_reprocessed"
    assert db.get_processing_logs(conn, result.email_id) == logs


def test_failed_attempt_review_reasons_do_not_leak_into_later_review(conn):
    first = run(conn, failure)
    db.add_processing_log(conn, first.email_id, "REVIEW", "VALIDATION_FAILED")
    # Manual response without a provider timestamp causes conservative review
    # after the successful final match in the new attempt.
    db.create_response_version(conn, organization_id="ORG-001", status="REJECTED", source="manual")
    r = retry_failed(conn, first.email_id, dependencies=deps(), analyzer=fake(conn))
    assert r.final_state == "NEEDS_REVIEW"
    assert r.review_reasons == ("OUT_OF_ORDER_CONFLICT",)
    assert db._pending_email_review_reasons(conn, "ORG-001") == ["OUT_OF_ORDER_CONFLICT"]
    assert db.get_current_response(conn, "ORG-001")["review_reasons"] == ["OUT_OF_ORDER_CONFLICT"]
    assert any(l["result"] == "VALIDATION_FAILED" for l in db.get_processing_logs(conn, first.email_id))
    assert len(db.get_response_history(conn, "ORG-001")) == 1


def test_retry_all_attempts_each_failed_id_once_in_timestamp_order(conn):
    newer = replace(EMAILS[0], provider_message_id="newer", received_at="2026-11-06T10:00:00+04:00", body="newer")
    older = replace(EMAILS[0], provider_message_id="older", received_at="2026-11-06T10:00:00+05:00", body="older")
    n = run(conn, failure, email=newer)
    o = run(conn, failure, email=older)
    seen = []
    def fail_once(email, *, settings):
        seen.append(email.body)
        return failure(email, settings=settings)
    results = retry_all_failed(conn, dependencies=deps(), analyzer=fail_once)
    assert [r.email_id for r in results] == [o.email_id, n.email_id]
    assert seen == ["older", "newer"]
    assert all(r.final_state == "FAILED" for r in results)


def test_duplicate_and_review_states_are_not_retried(conn):
    first = run(conn)
    dup = run(conn, email=EMAILS[-1])
    review = run(conn, email=replace(EMAILS[0], provider_message_id="empty", body=""))
    for r in (first, dup, review):
        before = db.get_processing_logs(conn, r.email_id)
        assert retry_failed(conn, r.email_id).action == "not_reprocessed"
        assert db.get_processing_logs(conn, r.email_id) == before


def test_missing_dependencies_leave_failed_state_and_logs_unchanged(conn, monkeypatch):
    from app.agent import reprocessing
    r = run(conn, failure)
    before = db.get_processing_logs(conn, r.email_id)
    def unavailable():
        raise IntegrationNotReadyError("not yet available")
    monkeypatch.setattr(reprocessing, "create_dependencies", unavailable)
    with pytest.raises(IntegrationNotReadyError):
        retry_failed(conn, r.email_id)
    assert db.get_email(conn, r.email_id)["processing_state"] == "FAILED"
    assert db.get_processing_logs(conn, r.email_id) == before


def test_legacy_matched_failed_email_is_left_unchanged(conn):
    r = run(conn, failure)
    db.assign_email_match(conn, r.email_id, "ORG-001", "EXACT_INVITED_CONTACT")
    before = db.get_processing_logs(conn, r.email_id)
    assert retry_failed(conn, r.email_id).action == "not_reprocessed"
    assert db.get_processing_logs(conn, r.email_id) == before
    assert db.get_email(conn, r.email_id)["processing_state"] == "FAILED"
