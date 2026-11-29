"""Tests for the read-only review queues."""

import hashlib

import pytest

from app import db
from app.agent import review
from tests.test_db import _replay


@pytest.fixture
def orgs(tmp_path):
    connection = db.connect(tmp_path / "test.db")
    db.init_db(connection)
    db.import_organizations(connection)
    yield connection
    connection.close()


def _add_email(conn, provider_message_id, *, received_at="2026-11-28T12:00:00+04:00"):
    return db.insert_email(
        conn,
        source="demo",
        provider_message_id=provider_message_id,
        rfc_message_id=None,
        thread_id=None,
        sender_email="review@example.test",
        subject="Review test",
        body="Synthetic review queue test",
        received_at=received_at,
        content_fingerprint=hashlib.sha256(provider_message_id.encode()).hexdigest(),
    )


def test_email_review_queue_includes_reasons_and_matched_or_unmatched_status(orgs):
    matched_id = _add_email(orgs, "review-matched")
    db.assign_email_match(orgs, matched_id, "ORG-002", "EXACT_INVITED_CONTACT")
    db.add_processing_log(orgs, matched_id, "REVIEW", "VALIDATION_FAILED")
    db.set_processing_state(orgs, matched_id, "NEEDS_REVIEW")

    unmatched_id = _add_email(orgs, "review-unmatched")
    db.add_processing_log(orgs, unmatched_id, "REVIEW", "ORGANIZATION_NOT_MATCHED")
    db.set_processing_state(orgs, unmatched_id, "NEEDS_REVIEW")

    excluded_id = _add_email(orgs, "not-review")
    db.add_processing_log(orgs, excluded_id, "REVIEW", "VALIDATION_FAILED")

    before = orgs.total_changes
    queue = review.get_email_review_queue(orgs)

    assert [entry["email_id"] for entry in queue] == [matched_id, unmatched_id]
    assert queue[0]["match_status"] == "matched"
    assert queue[0]["matched_organization_id"] == "ORG-002"
    assert queue[0]["match_method"] == "EXACT_INVITED_CONTACT"
    assert queue[0]["review_reasons"] == ["VALIDATION_FAILED"]
    assert queue[1]["match_status"] == "unmatched"
    assert queue[1]["matched_organization_id"] is None
    assert queue[1]["match_method"] is None
    assert queue[1]["review_reasons"] == ["ORGANIZATION_NOT_MATCHED"]
    assert orgs.total_changes == before


@pytest.mark.parametrize("reason", db.MATCH_FAILURE_RESULTS)
def test_unmatched_email_queue_includes_match_failure_reason(orgs, reason):
    email_id = _add_email(orgs, f"match-failure-{reason}")
    db.add_processing_log(orgs, email_id, "MATCH", reason)
    db.set_processing_state(orgs, email_id, "NEEDS_REVIEW")

    [entry] = review.get_email_review_queue(orgs)

    assert entry["email_id"] == email_id
    assert entry["match_status"] == "unmatched"
    assert entry["matched_organization_id"] is None
    assert entry["review_reasons"] == [reason]


def test_email_review_queue_only_reports_reasons_from_current_review_attempt(orgs):
    email_id = _add_email(orgs, "review-retry")
    db.add_processing_log(orgs, email_id, "REVIEW", "VALIDATION_FAILED")
    db.set_processing_state(orgs, email_id, "NEEDS_REVIEW")
    db.set_processing_state(orgs, email_id, "FAILED")
    db.set_processing_state(orgs, email_id, "RECEIVED")
    db.set_processing_state(orgs, email_id, "NEEDS_REVIEW")
    db.add_processing_log(orgs, email_id, "REVIEW", "AMBIGUOUS_DECISION")

    [entry] = review.get_email_review_queue(orgs)

    assert entry["review_reasons"] == ["AMBIGUOUS_DECISION"]


def test_organization_review_queue_matches_fixture_flags_and_clears_after_correction(orgs):
    _replay(orgs, [f"demo-{index:03d}" for index in range(1, 9)])

    before = orgs.total_changes
    queue = review.get_organization_review_queue(orgs)

    assert [entry["organization_id"] for entry in queue] == [
        "ORG-002", "ORG-004", "ORG-006", "ORG-007",
    ]
    by_id = {entry["organization_id"]: entry for entry in queue}
    assert by_id["ORG-002"]["organization_review_reasons"] == ["MISSING_REQUIRED_FIELD"]
    assert by_id["ORG-002"]["version_review_reasons"] == ["MISSING_REQUIRED_FIELD"]
    assert by_id["ORG-004"]["organization_review_reasons"] == ["SUSPICIOUS_INSTRUCTIONS"]
    assert by_id["ORG-006"]["organization_review_reasons"] == ["AMBIGUOUS_DECISION"]
    assert by_id["ORG-007"]["organization_review_reasons"] == ["MORE_THAN_TWO_REPRESENTATIVES"]
    assert orgs.total_changes == before

    _replay(orgs, ["demo-009"])

    assert [entry["organization_id"] for entry in review.get_organization_review_queue(orgs)] == [
        "ORG-002", "ORG-004", "ORG-006",
    ]
