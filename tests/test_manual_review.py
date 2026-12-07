"""P7.6 (#40): manual review service, schema v2, guard extension and ordering watermark.

Real demo data: the ten demo emails are processed by the real pipeline into a
temporary database (only the analyzer is replaced by the fixture outputs).
After processing, Type A = ORG-002 (MISSING_REQUIRED_FIELD, CONFIRMED),
ORG-004 (SUSPICIOUS_INSTRUCTIONS, REJECTED), ORG-006 (AMBIGUOUS_DECISION, NEEDS_REVIEW).
"""

import dataclasses
import hashlib
import sqlite3

import pytest

from app import bootstrap, db
from app.agent import load_demo_emails, manual_review, process_email
from app.agent.manual_review import ManualReviewError
from app.agent.pipeline import ordering_watermark
from app.agent.states import InvalidTransitionError, transition
from app.config import Settings
from tests.test_ui_processing import _fixture_analyzer, _process_demo_emails

FULL_REPS = [
    {"first_name": "Leyla", "last_name": "Quliyeva", "position": "Direktor", "email": None},
    {"first_name": "Tural", "last_name": "Əliyev", "position": "Mühəndis", "email": None},
]


@pytest.fixture
def conn(tmp_path):
    path = tmp_path / "review.db"
    bootstrap.run(path)
    _process_demo_emails(path)
    connection = db.connect(path)
    yield connection
    connection.close()


def snapshot(conn):
    return {table: conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
            for table in db.EXPECTED_TABLES}


def current(conn, org):
    return db.get_current_response(conn, org)


def pending_email(conn, pid, *, org=None, reason="AMBIGUOUS_DECISION",
                  received_at="2026-11-20T10:00:00+04:00"):
    """A stored email waiting in NEEDS_REVIEW (matched to ``org`` or unmatched)."""
    email_id = db.insert_email(
        conn, source="demo", provider_message_id=pid, rfc_message_id=None, thread_id=None,
        sender_email="someone@example.test", subject=pid, body=f"Synthetic body {pid}",
        received_at=received_at, content_fingerprint=hashlib.sha256(pid.encode()).hexdigest())
    if org:
        db.assign_email_match(conn, email_id, org, "EXACT_INVITED_CONTACT")
    step = "MATCH" if reason in db.MATCH_FAILURE_RESULTS else "REVIEW"
    db.add_processing_log(conn, email_id, step, reason)
    db.set_processing_state(conn, email_id, "NEEDS_REVIEW")
    return email_id


def refused(code, fn, *args, **kwargs):
    with pytest.raises(ManualReviewError) as info:
        fn(*args, **kwargs)
    assert info.value.code == code, info.value.message
    assert any(ch in info.value.message for ch in "əığüöçşƏ")  # Azerbaijani message
    return info.value


def correction(**overrides):
    data = {"status": "CONFIRMED", "attending_count_stated": 2, "rejection_reason": None,
            "contact_details": {}, "representatives": FULL_REPS}
    data.update(overrides)
    return data


# ---------------------------------------------------------------- approve (§4.1)

def test_approve_clears_judgment_reason_and_keeps_history(conn):
    before = current(conn, "ORG-004")
    history_before = db.get_response_history(conn, "ORG-004")

    after = manual_review.approve(conn, "ORG-004", expected_version_id=before["version_id"])

    assert after["version_number"] == before["version_number"] + 1
    assert after["source"] == "manual" and after["response_type"] is None
    assert after["status"] == before["status"] == "REJECTED"
    assert after["rejection_reason"] == before["rejection_reason"]
    assert after["evidence"] == before["evidence"]
    assert after["version_review_reasons"] == [] and after["review_reasons"] == []
    assert not after["needs_manual_review"]
    assert db.get_response_history(conn, "ORG-004")[:-1] == history_before


def test_approve_keeps_data_derived_reasons_while_data_is_incomplete(conn):
    """ORG-002 has only MISSING_REQUIRED_FIELD: approving would change nothing."""
    before = snapshot(conn)
    refused("INVALID_DECISION", manual_review.approve, conn, "ORG-002",
            expected_version_id=current(conn, "ORG-002")["version_id"])
    assert snapshot(conn) == before


def test_approve_needs_review_status_must_be_corrected(conn):
    before = snapshot(conn)
    refused("INVALID_DECISION", manual_review.approve, conn, "ORG-006",
            expected_version_id=current(conn, "ORG-006")["version_id"])
    assert snapshot(conn) == before


def test_approve_stale_version_and_repeat_submission_write_nothing(conn):
    version_id = current(conn, "ORG-004")["version_id"]
    before = snapshot(conn)
    refused("STALE_VERSION", manual_review.approve, conn, "ORG-004", expected_version_id=version_id - 1)
    assert snapshot(conn) == before

    manual_review.approve(conn, "ORG-004", expected_version_id=version_id)
    after_first = snapshot(conn)
    refused("STALE_VERSION", manual_review.approve, conn, "ORG-004", expected_version_id=version_id)
    assert snapshot(conn) == after_first


def test_approve_unknown_organization_or_missing_response(conn):
    refused("ORGANIZATION_NOT_FOUND", manual_review.approve, conn, "ORG-999", expected_version_id=1)


def test_approve_organization_without_response(tmp_path):
    path = tmp_path / "empty.db"
    bootstrap.run(path)
    connection = db.connect(path)
    try:
        refused("RESPONSE_NOT_FOUND", manual_review.approve, connection, "ORG-001", expected_version_id=1)
    finally:
        connection.close()


# ---------------------------------------------------------------- correct (§4.2)

def test_correct_needs_review_response_clears_its_reasons(conn):
    before = current(conn, "ORG-006")
    after = manual_review.correct(conn, "ORG-006", expected_version_id=before["version_id"],
                                  data=correction())
    assert after["status"] == "CONFIRMED" and after["source"] == "manual"
    assert after["version_review_reasons"] == [] and not after["needs_manual_review"]
    assert [rep["first_name"] for rep in after["representatives"]] == ["Leyla", "Tural"]
    assert all(rep["missing_fields"] == [] for rep in after["representatives"])
    assert after["evidence"] == before["evidence"]          # evidence of the replaced version
    assert len(db.get_response_history(conn, "ORG-006")) == before["version_number"] + 1


def test_correct_recomputes_data_derived_reasons(conn):
    v = current(conn, "ORG-002")["version_id"]
    reps = [dict(FULL_REPS[0]), dict(FULL_REPS[1], position=None)]
    after = manual_review.correct(conn, "ORG-002", expected_version_id=v,
                                  data=correction(representatives=reps))
    assert after["version_review_reasons"] == ["MISSING_REQUIRED_FIELD"]
    assert after["representatives"][1]["missing_fields"] == ["position"]

    three = FULL_REPS + [{"first_name": "Nigar", "last_name": "Həsənova", "position": "Analitik",
                          "email": None}]
    after = manual_review.correct(conn, "ORG-002", expected_version_id=after["version_id"],
                                  data=correction(representatives=three, attending_count_stated=3))
    assert after["version_review_reasons"] == ["MORE_THAN_TWO_REPRESENTATIVES"]
    assert len(after["representatives"]) == 3                 # kept and flagged


def test_correct_trims_text_and_normalizes_emails(conn):
    v = current(conn, "ORG-003")["version_id"]
    after = manual_review.correct(conn, "ORG-003", expected_version_id=v, data=correction(
        status="REJECTED", attending_count_stated=None, representatives=[],
        rejection_reason="  Başqa tədbir  ", contact_details={"name": "  ", "email": " Info@Example.TEST "}))
    assert after["rejection_reason"] == "Başqa tədbir"
    assert after["contact_details"] == {"name": None, "position": None, "phone": None,
                                        "email": "info@example.test"}


@pytest.mark.parametrize("data", [
    correction(status="NEEDS_REVIEW"),
    correction(status="MAYBE"),
    correction(status="REJECTED", attending_count_stated=None),             # reps with REJECTED
    correction(rejection_reason="Vaxt yoxdur"),                              # reason without REJECTED
    correction(status="PARTIAL", attending_count_stated=1),                  # two reps
    correction(status="PARTIAL", attending_count_stated=2, representatives=FULL_REPS[:1]),
    correction(attending_count_stated=1),                                    # CONFIRMED with 1
    correction(attending_count_stated=-1),
    correction(attending_count_stated="2"),
    correction(contact_details={"email": "not-an-email"}),
    correction(contact_details={"fax": "123"}),
    correction(representatives=[dict(FULL_REPS[0], email="x@example.test"),
                                dict(FULL_REPS[1], email="X@example.test ")]),
    correction(representatives=[dict(FULL_REPS[0], nickname="L")]),
    correction(representatives=[dict(FULL_REPS[0], position="x" * 501), FULL_REPS[1]]),
    correction(representatives=FULL_REPS * 6),
])
def test_correct_rejects_invalid_data_without_writing(conn, data):
    v = current(conn, "ORG-006")["version_id"]
    before = snapshot(conn)
    refused("INVALID_DECISION", manual_review.correct, conn, "ORG-006",
            expected_version_id=v, data=data)
    assert snapshot(conn) == before


def test_correct_stale_version_is_refused(conn):
    v = current(conn, "ORG-006")["version_id"]
    manual_review.correct(conn, "ORG-006", expected_version_id=v, data=correction())
    before = snapshot(conn)
    refused("STALE_VERSION", manual_review.correct, conn, "ORG-006", expected_version_id=v,
            data=correction(attending_count_stated=None))
    refused("STALE_VERSION", manual_review.correct, conn, "ORG-006", expected_version_id=None,
            data=correction())
    assert snapshot(conn) == before


def test_correct_first_manual_response_for_organization_without_response(tmp_path):
    path = tmp_path / "first.db"
    bootstrap.run(path)
    connection = db.connect(path)
    try:
        refused("STALE_VERSION", manual_review.correct, connection, "ORG-001",
                expected_version_id=5, data=correction())
        after = manual_review.correct(connection, "ORG-001", expected_version_id=None,
                                      data=correction(status="REJECTED", attending_count_stated=None,
                                                      representatives=[]))
        assert after["version_number"] == 1 and after["source"] == "manual"
        assert after["evidence"] == [] and after["response_sender_email"] is None
    finally:
        connection.close()


# ---------------------------------------------------------------- manual match (§4.3)

def test_manual_match_links_unmatched_email_once(conn):
    email_id = pending_email(conn, "unmatched-1", reason="ORGANIZATION_NOT_MATCHED")
    responses_before = conn.execute("SELECT * FROM response_versions").fetchall()

    email = manual_review.manual_match(conn, email_id, "ORG-003")

    assert (email["matched_organization_id"], email["match_method"]) == ("ORG-003", "MANUAL")
    assert email["processing_state"] == "NEEDS_REVIEW"
    assert conn.execute("SELECT * FROM response_versions").fetchall() == responses_before
    assert "ORGANIZATION_NOT_MATCHED" in current(conn, "ORG-003")["review_reasons"]
    logs = [(log["step"], log["result"]) for log in db.get_processing_logs(conn, email_id)]
    assert ("MATCH", "MANUAL") in logs
    before = snapshot(conn)
    refused("ALREADY_MATCHED", manual_review.manual_match, conn, email_id, "ORG-001")
    assert snapshot(conn) == before


def test_manual_match_refusals_write_nothing(conn):
    unmatched = pending_email(conn, "unmatched-2", reason="ORGANIZATION_NOT_MATCHED")
    not_in_review = db.insert_email(
        conn, source="demo", provider_message_id="received-only", rfc_message_id=None,
        thread_id=None, sender_email="x@example.test", subject=None, body="b",
        received_at="2026-11-20T10:00:00+04:00",
        content_fingerprint=hashlib.sha256(b"received-only").hexdigest())
    before = snapshot(conn)
    refused("ORGANIZATION_NOT_FOUND", manual_review.manual_match, conn, unmatched, "ORG-999")
    refused("EMAIL_NOT_FOUND", manual_review.manual_match, conn, 99999, "ORG-001")
    refused("NOT_IN_REVIEW", manual_review.manual_match, conn, not_in_review, "ORG-001")
    refused("DUPLICATE_EMAIL", manual_review.manual_match, conn, 10, "ORG-001")   # demo-010
    assert snapshot(conn) == before


# ---------------------------------------------------------------- resolve (§4.4)

def test_resolve_no_change_closes_email_and_clears_its_reasons(conn):
    email_id = pending_email(conn, "pending-nc", org="ORG-001")
    assert current(conn, "ORG-001")["review_reasons"] == ["AMBIGUOUS_DECISION"]
    versions_before = conn.execute("SELECT * FROM response_versions").fetchall()

    email = manual_review.resolve_email(conn, email_id, "NO_CHANGE")

    assert email["processing_state"] == "NO_CHANGE"
    assert current(conn, "ORG-001")["review_reasons"] == []
    assert conn.execute("SELECT * FROM response_versions").fetchall() == versions_before
    assert db.get_manual_resolution(conn, email_id) is None
    logs = [(log["step"], log["result"]) for log in db.get_processing_logs(conn, email_id)]
    assert logs[-2:] == [("STATE_CHANGE", "NO_CHANGE"), ("REVIEW", "OK")]
    before = snapshot(conn)
    refused("NOT_IN_REVIEW", manual_review.resolve_email, conn, email_id, "NO_CHANGE")
    assert snapshot(conn) == before


def test_resolve_unmatched_email_as_no_change(conn):
    email_id = pending_email(conn, "unrelated", reason="ORGANIZATION_NOT_MATCHED")
    assert manual_review.resolve_email(conn, email_id, "NO_CHANGE")["processing_state"] == "NO_CHANGE"


def test_full_flow_unmatched_email_matched_corrected_and_applied(conn):
    email_id = pending_email(conn, "late-reply", reason="ORGANIZATION_NOT_MATCHED")
    manual_review.manual_match(conn, email_id, "ORG-006")
    v = current(conn, "ORG-006")["version_id"]
    corrected = manual_review.correct(conn, "ORG-006", expected_version_id=v, data=correction())
    assert corrected["needs_manual_review"]          # the pending email still counts

    email = manual_review.resolve_email(conn, email_id, "APPLIED",
                                        manual_version_id=corrected["version_id"])

    assert email["processing_state"] == "APPLIED"
    link = db.get_manual_resolution(conn, email_id)
    assert link["response_version_id"] == corrected["version_id"]
    final = current(conn, "ORG-006")
    assert final["review_reasons"] == [] and not final["needs_manual_review"]
    before = snapshot(conn)
    refused("ALREADY_RESOLVED", manual_review.resolve_email, conn, email_id, "APPLIED",
            manual_version_id=corrected["version_id"])
    refused("ALREADY_RESOLVED", manual_review.resolve_email, conn, email_id, "NO_CHANGE")
    assert snapshot(conn) == before


def test_one_manual_version_may_resolve_several_emails(conn):
    first = pending_email(conn, "pending-a", org="ORG-005")
    second = pending_email(conn, "pending-b", org="ORG-005")
    v = manual_review.correct(conn, "ORG-005", expected_version_id=current(conn, "ORG-005")["version_id"],
                              data=correction(status="PARTIAL", attending_count_stated=1,
                                              representatives=FULL_REPS[:1]))["version_id"]
    manual_review.resolve_email(conn, first, "APPLIED", manual_version_id=v)
    manual_review.resolve_email(conn, second, "APPLIED", manual_version_id=v)
    assert not current(conn, "ORG-005")["needs_manual_review"]


def _applied_setup(conn):
    email_id = pending_email(conn, "pending-applied", org="ORG-003")
    v = manual_review.correct(conn, "ORG-003", expected_version_id=current(conn, "ORG-003")["version_id"],
                              data=correction(status="REJECTED", attending_count_stated=None,
                                              representatives=[]))["version_id"]
    return email_id, v


def test_applied_requires_a_named_current_manual_version_of_the_same_organization(conn):
    email_id, v = _applied_setup(conn)
    other_manual = manual_review.approve(
        conn, "ORG-004", expected_version_id=current(conn, "ORG-004")["version_id"])["version_id"]
    ai_version = db.get_response_history(conn, "ORG-003")[0]["version_id"]
    unmatched = pending_email(conn, "pending-unmatched", reason="ORGANIZATION_NOT_MATCHED")
    before = snapshot(conn)

    refused("INVALID_DECISION", manual_review.resolve_email, conn, email_id, "APPLIED")
    refused("INVALID_DECISION", manual_review.resolve_email, conn, email_id, "NO_CHANGE",
            manual_version_id=v)
    refused("INVALID_DECISION", manual_review.resolve_email, conn, email_id, "DONE")
    refused("VERSION_NOT_FOUND", manual_review.resolve_email, conn, email_id, "APPLIED",
            manual_version_id=99999)
    refused("INVALID_DECISION", manual_review.resolve_email, conn, email_id, "APPLIED",
            manual_version_id=ai_version)
    refused("INVALID_DECISION", manual_review.resolve_email, conn, email_id, "APPLIED",
            manual_version_id=other_manual)
    refused("INVALID_DECISION", manual_review.resolve_email, conn, unmatched, "APPLIED",
            manual_version_id=v)
    refused("EMAIL_NOT_FOUND", manual_review.resolve_email, conn, 99999, "NO_CHANGE")
    refused("DUPLICATE_EMAIL", manual_review.resolve_email, conn, 10, "NO_CHANGE")
    assert snapshot(conn) == before


def test_applied_with_a_superseded_manual_version_is_stale(conn):
    email_id, v = _applied_setup(conn)
    manual_review.correct(conn, "ORG-003", expected_version_id=v, data=correction(
        status="REJECTED", attending_count_stated=None, representatives=[], rejection_reason="Vaxt"))
    before = snapshot(conn)
    refused("STALE_VERSION", manual_review.resolve_email, conn, email_id, "APPLIED", manual_version_id=v)
    assert snapshot(conn) == before


def test_applied_with_a_version_older_than_the_review_is_refused(conn):
    v = manual_review.approve(conn, "ORG-004",
                              expected_version_id=current(conn, "ORG-004")["version_id"])["version_id"]
    email_id = pending_email(conn, "after-version", org="ORG-004")
    # Make the order unambiguous: the email entered review strictly after the version.
    assert db.review_entered_at(conn, email_id) >= db.get_response_version(conn, v)["created_at"]
    if db.review_entered_at(conn, email_id) == db.get_response_version(conn, v)["created_at"]:
        pytest.skip("same millisecond; ordering is not observable")
    before = snapshot(conn)
    refused("INVALID_DECISION", manual_review.resolve_email, conn, email_id, "APPLIED", manual_version_id=v)
    assert snapshot(conn) == before


def test_failure_after_link_rolls_back_everything(conn, monkeypatch):
    email_id, v = _applied_setup(conn)
    before = snapshot(conn)

    def broken(*args, **kwargs):
        raise RuntimeError("simulated failure")
    monkeypatch.setattr(manual_review, "transition", broken)
    with pytest.raises(RuntimeError):
        manual_review.resolve_email(conn, email_id, "APPLIED", manual_version_id=v)
    assert not conn.in_transaction
    assert snapshot(conn) == before
    assert db.get_manual_resolution(conn, email_id) is None


# ---------------------------------------------------------------- guard (§5) and schema v2 (§7)

def test_automated_processing_cannot_leave_needs_review(conn):
    email_id = pending_email(conn, "guarded", org="ORG-001")
    for target in ("NO_CHANGE", "APPLIED", "RECEIVED", "ANALYZED"):
        with pytest.raises(InvalidTransitionError):
            transition(conn, email_id, target)
    with pytest.raises(InvalidTransitionError):
        transition(conn, email_id, "APPLIED", manual=True)      # no resolution link
    with pytest.raises(InvalidTransitionError):
        transition(conn, 1, "NO_CHANGE", manual=True)            # APPLIED is terminal
    with pytest.raises(InvalidTransitionError):
        transition(conn, email_id, "FAILED", manual=True)
    assert db.get_email(conn, email_id)["processing_state"] == "NEEDS_REVIEW"


def test_resolution_table_triggers(conn):
    email_id, v = _applied_setup(conn)
    ai_version = db.get_response_history(conn, "ORG-003")[0]["version_id"]
    with pytest.raises(sqlite3.IntegrityError, match="manual response version"):
        db.add_manual_resolution(conn, email_id, ai_version)
    other = manual_review.approve(conn, "ORG-004",
                                  expected_version_id=current(conn, "ORG-004")["version_id"])["version_id"]
    with pytest.raises(sqlite3.IntegrityError, match="matched to the version organization"):
        db.add_manual_resolution(conn, email_id, other)
    db.add_manual_resolution(conn, email_id, v)
    with pytest.raises(sqlite3.IntegrityError):
        db.add_manual_resolution(conn, email_id, v)              # email_id UNIQUE
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        conn.execute("UPDATE manual_resolutions SET response_version_id = ?", (v,))
    with pytest.raises(sqlite3.IntegrityError, match="cannot be deleted"):
        conn.execute("DELETE FROM manual_resolutions")


def test_schema_v1_database_is_upgraded_without_data_loss(tmp_path):
    path = tmp_path / "v1.db"
    connection = db.connect(path)
    with db.transaction(connection):
        for statement in db.SCHEMA_STATEMENTS:
            connection.execute(statement)
        connection.execute("PRAGMA user_version = 1")
    db.import_organizations(connection)
    before = {t: connection.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall()
              for t in db.EXPECTED_TABLES if t != "manual_resolutions"}
    tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    assert "manual_resolutions" not in tables

    db.init_db(connection)

    assert connection.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    assert set(db.EXPECTED_TABLES) == tables
    assert before == {t: connection.execute(("SELECT organization_id, organization_name, normalized_name, invited_contact_email, email_domain, invitation_thread_id FROM organizations" if t == "organizations" else f"SELECT * FROM {t}")+" ORDER BY 1").fetchall() for t in before}
    assert {r[0] for r in connection.execute("SELECT initial_status FROM organizations")} == {"WAITING"}
    db.init_db(connection)                                       # idempotent at v2
    connection.close()


def test_api_refuses_a_v1_database_until_bootstrap(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.api.dependencies import get_settings
    from app.api.main import app
    from tests.conftest import make_settings

    path = tmp_path / "old.db"
    connection = db.connect(path)
    with db.transaction(connection):
        for statement in db.SCHEMA_STATEMENTS:
            connection.execute(statement)
        connection.execute("PRAGMA user_version = 1")
    connection.close()
    app.dependency_overrides[get_settings] = lambda: make_settings(path)
    try:
        with TestClient(app, base_url="http://127.0.0.1") as client:
            assert client.get("/api/v1/responses").status_code == 503
            bootstrap.run(path)
            assert client.get("/api/v1/responses").status_code == 200
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------- ordering watermark (§8, P7-3)

def test_watermark_is_the_latest_ai_source_email_not_the_manual_version(conn):
    assert ordering_watermark(conn, "ORG-007") == db.get_email(conn, 9)["received_at"]   # demo-009
    manual_review.correct(conn, "ORG-007", expected_version_id=current(conn, "ORG-007")["version_id"],
                          data=correction(status="PARTIAL", attending_count_stated=1,
                                          representatives=FULL_REPS[:1]))
    assert current(conn, "ORG-007")["source"] == "manual"
    assert ordering_watermark(conn, "ORG-007") == db.get_email(conn, 9)["received_at"]


def test_watermark_without_ai_version_is_none(tmp_path):
    path = tmp_path / "w.db"
    bootstrap.run(path)
    connection = db.connect(path)
    try:
        manual_review.correct(connection, "ORG-001", expected_version_id=None, data=correction())
        assert ordering_watermark(connection, "ORG-001") is None
    finally:
        connection.close()


def test_newer_email_after_a_manual_version_is_processed_normally(conn):
    """Before P7-3 any email after a manual version went to OUT_OF_ORDER_CONFLICT."""
    manual_review.approve(conn, "ORG-004", expected_version_id=current(conn, "ORG-004")["version_id"])
    email = next(e for e in load_demo_emails() if e.provider_message_id == "demo-004")
    later = dataclasses.replace(email, provider_message_id="demo-004-later", rfc_message_id=None,
                                body=email.body + "\n\n(təkrar)",
                                received_at="2026-11-25T10:00:00+00:00")
    result = process_email(later, conn=conn, settings=Settings(),
                           analyzer=_fixture_analyzer("demo-004"))
    logs = [log["result"] for log in db.get_processing_logs(conn, result.email_id)]
    assert "OUT_OF_ORDER_CONFLICT" not in logs
    assert result.final_state != "FAILED"


def test_older_email_after_a_manual_version_is_still_out_of_order(conn):
    manual_review.approve(conn, "ORG-004", expected_version_id=current(conn, "ORG-004")["version_id"])
    email = next(e for e in load_demo_emails() if e.provider_message_id == "demo-004")
    older = dataclasses.replace(email, provider_message_id="demo-004-older", rfc_message_id=None,
                                body=email.body + "\n\n(köhnə)",
                                received_at="2026-11-01T10:00:00+00:00")
    result = process_email(older, conn=conn, settings=Settings(),
                           analyzer=_fixture_analyzer("demo-004"))
    assert result.final_state in ("NO_CHANGE", "NEEDS_REVIEW")
    assert db.get_email(conn, result.email_id)["processing_state"] != "APPLIED"
