"""Phase 3 database tests. Every test uses its own temporary SQLite file.

No external services are called. Fixture replay builds response histories
directly through the data-access helpers (no agent logic).
"""

import csv
import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from app.agent.context import build_current_response_context
from app import db
from app.analyzer import CurrentResponseContext, KnownRepresentative

DEMO_DIR = Path(__file__).resolve().parents[1] / "data" / "demo"
TS = "2026-11-05T15:45:00+04:00"


# ---------------------------------------------------------------- fixtures

@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture
def conn(db_path):
    connection = db.connect(db_path)
    db.init_db(connection)
    yield connection
    connection.close()


@pytest.fixture
def orgs(conn):
    db.import_organizations(conn)
    return conn


def fp(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def add_email(conn, pid, *, sender="elaqe@gence-tehsil.example.test", body=None,
              fingerprint=None, dup=None, ts=TS, source="demo"):
    body = body if body is not None else f"body of {pid}"
    return db.insert_email(
        conn, source=source, provider_message_id=pid, rfc_message_id=f"<{pid}@x.example.test>",
        thread_id="demo-thread-org-007", sender_email=sender, subject="s", body=body,
        received_at=ts, content_fingerprint=fingerprint or fp(body), duplicate_of_email_id=dup)


def matched_email(conn, pid, org="ORG-007", method="EXACT_INVITED_CONTACT", **kwargs):
    email_id = add_email(conn, pid, **kwargs)
    db.assign_email_match(conn, email_id, org, method)
    return email_id


def rep(first, last, position, email=None, missing=()):
    return {"first_name": first, "last_name": last, "position": position,
            "email": email, "missing_fields": list(missing)}


THREE_REPS = [rep("Elvin", "Qasımov", "icraçı direktor"),
              rep("Səbinə", "Rzayeva", "proqram meneceri"),
              rep("Tural", "Nəsibov", "kommunikasiya mütəxəssisi")]


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# ---------------------------------------------------------------- initialization

def test_init_creates_tables_indexes_triggers_and_version(conn):
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    assert tables == set(db.EXPECTED_TABLES)
    indexes = {r[0] for r in conn.execute("SELECT name FROM sqlite_schema WHERE type='index'")}
    assert {"ux_response_versions_source_email", "ux_representatives_version_email"} <= indexes
    triggers = {r[0] for r in conn.execute("SELECT name FROM sqlite_schema WHERE type='trigger'")}
    assert triggers == {
        "trg_organizations_no_update", "trg_organizations_no_delete",
        "trg_emails_duplicate_reference", "trg_emails_no_match_on_insert",
        "trg_emails_immutable_content", "trg_emails_match_write_once",
        "trg_emails_duplicate_terminal", "trg_emails_no_delete", "trg_emails_log_insert",
        "trg_emails_log_state_change", "trg_emails_log_match",
        "trg_responses_no_delete", "trg_responses_identity_immutable",
        "trg_responses_no_pointer_on_insert", "trg_responses_pointer", "trg_responses_review_state",
        "trg_versions_insert_rules", "trg_versions_no_update", "trg_versions_no_delete",
        "trg_representatives_open_version_only", "trg_representatives_no_update",
        "trg_representatives_no_delete", "trg_logs_no_update", "trg_logs_no_delete",
    }
    assert conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION


def test_repeated_init_is_idempotent_and_keeps_data(orgs):
    before = orgs.execute("SELECT type, name, sql FROM sqlite_schema ORDER BY name").fetchall()
    db.init_db(orgs)
    db.init_db(orgs)
    after = orgs.execute("SELECT type, name, sql FROM sqlite_schema ORDER BY name").fetchall()
    assert [tuple(r) for r in before] == [tuple(r) for r in after]
    assert count(orgs, "organizations") == 7


def test_unsupported_schema_version_is_refused(db_path):
    c = db.connect(db_path)
    c.execute("PRAGMA user_version = 99")
    with pytest.raises(db.SchemaVersionError):
        db.init_db(c)
    assert c.execute("SELECT COUNT(*) FROM sqlite_schema WHERE type='table'").fetchone()[0] == 0
    c.close()


def test_connection_pragmas(conn):
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
    assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "delete"


def test_relative_path_resolves_inside_project_and_env_path_used(tmp_path, monkeypatch):
    assert db.resolve_db_path("data/x.db") == db.PROJECT_ROOT / "data" / "x.db"
    target = tmp_path / "from_env" / "agent.db"
    monkeypatch.setenv("DATABASE_PATH", str(target))
    c = db.connect()
    db.init_db(c)
    c.close()
    assert target.exists()


def test_persistence_after_reconnect(db_path):
    c = db.connect(db_path)
    db.init_db(c)
    db.import_organizations(c)
    e = add_email(c, "p-1")
    db.assign_email_match(c, e, "ORG-007", "EXACT_INVITED_CONTACT")
    db.create_response_version(c, organization_id="ORG-007", status="CONFIRMED", source="ai",
                               response_type="INITIAL_REPLY", source_email_id=e,
                               representatives=THREE_REPS[:2])
    c.close()
    c2 = db.connect(db_path)
    db.init_db(c2)
    assert count(c2, "organizations") == 7
    assert db.get_current_response(c2, "ORG-007")["version_number"] == 1
    c2.close()


def test_foreign_keys_enforced(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO responses (organization_id, needs_manual_review, review_reasons, updated_at) "
                     "VALUES ('ORG-404', 0, '[]', 't')")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO processing_logs (email_id, step, result, created_at) "
                     "VALUES (999, 'ANALYZE', 'OK', 't')")


# ---------------------------------------------------------------- organization import

def _write_csv(path, rows, headers=db.ORGANIZATION_CSV_HEADERS):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)
    return path


def _demo_rows():
    with open(DEMO_DIR / "organizations.csv", encoding="utf-8", newline="") as f:
        return [list(r.values()) for r in csv.DictReader(f)]


def test_import_seven_organizations_then_idempotent(conn):
    assert db.import_organizations(conn) == {"inserted": 7, "unchanged": 0}
    assert db.import_organizations(conn) == {"inserted": 0, "unchanged": 7}
    assert count(conn, "organizations") == 7
    org = db.get_organization(conn, "ORG-001")
    assert org["invited_contact_email"] == "info@xezer-reqemsal.example.test"
    assert org["normalized_name"] == db.normalize_name("Xəzər Rəqəmsal Həllər MMC")


def test_import_conflict_raises_and_rolls_back(conn, tmp_path):
    db.import_organizations(conn)
    rows = _demo_rows()
    rows[6][1] = "Changed Name"
    rows.append(["ORG-008", "New Org", "new@new-org.example.test", "new-org.example.test", "t-8"])
    path = _write_csv(tmp_path / "conflict.csv", rows)
    with pytest.raises(db.OrganizationImportError, match="organization_name"):
        db.import_organizations(conn, path)
    assert db.get_organization(conn, "ORG-008") is None
    assert db.get_organization(conn, "ORG-007")["organization_name"] == "Gəncə Təhsil Fondu"


def test_import_rejects_contact_or_thread_used_by_other_org(conn, tmp_path):
    db.import_organizations(conn)
    path = _write_csv(tmp_path / "clash.csv", [
        ["ORG-009", "Other", "info@xezer-reqemsal.example.test", "xezer-reqemsal.example.test", "t-9"]])
    with pytest.raises(db.OrganizationImportError, match="already belongs to ORG-001"):
        db.import_organizations(conn, path)
    assert db.get_organization(conn, "ORG-009") is None


@pytest.mark.parametrize("headers, rows, message", [
    (("organization_id", "organization_name", "invited_contact_email", "email_domain"),
     [["ORG-1", "A", "a@a.example.test", "a.example.test"]], "headers"),
    (db.ORGANIZATION_CSV_HEADERS, [["ORG-1", "A", "a@a.example.test", "b.example.test", "t"]], "email_domain"),
    (db.ORGANIZATION_CSV_HEADERS, [["ORG-1", "", "a@a.example.test", "a.example.test", "t"]], "empty"),
    (db.ORGANIZATION_CSV_HEADERS, [["ORG-1", "A", "not-an-email", "a.example.test", "t"]], "invalid"),
    (db.ORGANIZATION_CSV_HEADERS, [["ORG-1", "A", "a@a.example.test", "a.example.test", "t1"],
                                   ["ORG-1", "B", "b@b.example.test", "b.example.test", "t2"]], "duplicate"),
])
def test_import_validation_errors(conn, tmp_path, headers, rows, message):
    path = _write_csv(tmp_path / "bad.csv", rows, headers)
    with pytest.raises(db.OrganizationImportError, match=message):
        db.import_organizations(conn, path)
    assert count(conn, "organizations") == 0


def test_organizations_cannot_be_updated_or_deleted(orgs):
    with pytest.raises(sqlite3.IntegrityError):
        orgs.execute("UPDATE organizations SET organization_name = 'x'")
    with pytest.raises(sqlite3.IntegrityError):
        orgs.execute("DELETE FROM organizations")


# ---------------------------------------------------------------- emails

def test_email_unique_per_source_and_provider_id(conn):
    add_email(conn, "m-1")
    with pytest.raises(sqlite3.IntegrityError):
        add_email(conn, "m-1", body="other text")
    assert add_email(conn, "m-1", source="gmail", body="gmail copy") > 0


@pytest.mark.parametrize("kwargs, error", [
    ({"source": "outlook"}, ValueError),
    ({"ts": "2026-11-05T15:45:00"}, ValueError),
    ({"ts": "not a date"}, ValueError),
    ({"sender": "nobody"}, ValueError),
    ({"fingerprint": "XYZ"}, sqlite3.IntegrityError),
])
def test_invalid_email_values_rejected(conn, kwargs, error):
    with pytest.raises(error):
        add_email(conn, "bad", **kwargs)
    assert count(conn, "emails") == 0


def test_raw_sql_rejects_timestamp_without_timezone(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO emails (source, provider_message_id, sender_email_normalized, body, "
                     "received_at, content_fingerprint, processing_state) "
                     "VALUES ('demo', 'x', 'a@b.example.test', 'b', '2026-11-05T15:45:00', ?, 'RECEIVED')",
                     ("a" * 64,))


def test_sender_is_normalized(conn):
    e = add_email(conn, "m-2", sender="  Elaqe@Gence-Tehsil.EXAMPLE.test ")
    assert db.get_email(conn, e)["sender_email_normalized"] == "elaqe@gence-tehsil.example.test"


def test_email_content_immutable_and_not_deletable(conn):
    e = add_email(conn, "m-3")
    for column, value in [("body", "x"), ("subject", "x"), ("received_at", "2026-01-01T00:00:00Z"),
                          ("sender_email_normalized", "x@y.example.test"), ("thread_id", "t")]:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            conn.execute(f"UPDATE emails SET {column} = ? WHERE id = ?", (value, e))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM emails WHERE id = ?", (e,))


def test_insert_logs_initial_state(conn):
    e = add_email(conn, "m-4")
    logs = db.get_processing_logs(conn, e)
    assert [(l["step"], l["result"]) for l in logs] == [("STATE_CHANGE", "RECEIVED")]


def test_match_is_write_once_and_logged(orgs):
    e = add_email(orgs, "m-5")
    db.assign_email_match(orgs, e, "ORG-007", "EXACT_INVITED_CONTACT")
    with pytest.raises(ValueError, match="write-once"):
        db.assign_email_match(orgs, e, "ORG-007", "MANUAL")
    with pytest.raises(sqlite3.IntegrityError, match="write-once"):
        orgs.execute("UPDATE emails SET match_method = 'MANUAL' WHERE id = ?", (e,))
    with pytest.raises(sqlite3.IntegrityError):
        orgs.execute("UPDATE emails SET matched_organization_id = NULL, match_method = NULL WHERE id = ?", (e,))
    match_logs = [l for l in db.get_processing_logs(orgs, e) if l["step"] == "MATCH"]
    assert [(l["result"]) for l in match_logs] == ["EXACT_INVITED_CONTACT"]
    assert db.get_email(orgs, e)["match_method"] == "EXACT_INVITED_CONTACT"


def test_match_cannot_be_set_at_insert_or_to_unknown_values(orgs):
    with pytest.raises(sqlite3.IntegrityError, match="after insert"):
        orgs.execute("INSERT INTO emails (source, provider_message_id, sender_email_normalized, body, "
                     "received_at, content_fingerprint, processing_state, matched_organization_id, "
                     "match_method) VALUES ('demo', 'x', 'a@b.example.test', 'b', ?, ?, 'RECEIVED', "
                     "'ORG-001', 'MANUAL')", (TS, "a" * 64))
    e = add_email(orgs, "m-6")
    with pytest.raises(ValueError):
        db.assign_email_match(orgs, e, "ORG-007", "DOMAIN_ONLY")
    with pytest.raises(sqlite3.IntegrityError):
        db.assign_email_match(orgs, e, "ORG-404", "MANUAL")
    assert db.get_email(orgs, e)["matched_organization_id"] is None


def test_processing_state_changes_are_logged(conn):
    e = add_email(conn, "m-7")
    db.set_processing_state(conn, e, "ANALYZED")
    db.set_processing_state(conn, e, "ANALYZED")  # no change -> no log
    db.set_processing_state(conn, e, "APPLIED")
    states = [l["result"] for l in db.get_processing_logs(conn, e) if l["step"] == "STATE_CHANGE"]
    assert states == ["RECEIVED", "ANALYZED", "APPLIED"]
    with pytest.raises(ValueError):
        db.set_processing_state(conn, e, "DONE")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE emails SET processing_state = 'DONE' WHERE id = ?", (e,))
    with pytest.raises(ValueError, match="does not exist"):
        db.set_processing_state(conn, 999, "ANALYZED")


# ---------------------------------------------------------------- canonical duplicates

def test_valid_duplicate_is_stored_as_duplicate_content(conn):
    original = add_email(conn, "orig", body="same body")
    dup = add_email(conn, "copy", body="same body", dup=original)
    row = db.get_email(conn, dup)
    assert row["duplicate_of_email_id"] == original
    assert row["processing_state"] == "DUPLICATE_CONTENT"


def test_duplicate_must_reference_existing_email(conn):
    with pytest.raises(sqlite3.IntegrityError, match="canonical"):
        add_email(conn, "copy", body="x", dup=999)


def test_duplicate_must_have_same_fingerprint(conn):
    original = add_email(conn, "orig", body="same body")
    with pytest.raises(sqlite3.IntegrityError, match="same content_fingerprint"):
        add_email(conn, "copy", body="different body", dup=original)


def test_duplicate_cannot_reference_itself(conn):
    with pytest.raises(sqlite3.IntegrityError, match="itself"):
        conn.execute("INSERT INTO emails (id, source, provider_message_id, sender_email_normalized, body, "
                     "received_at, content_fingerprint, duplicate_of_email_id, processing_state) "
                     "VALUES (50, 'demo', 'self', 'a@b.example.test', 'b', ?, ?, 50, 'DUPLICATE_CONTENT')",
                     (TS, "a" * 64))


def test_no_duplicate_chains(conn):
    original = add_email(conn, "orig", body="same body")
    first_copy = add_email(conn, "copy-1", body="same body", dup=original)
    with pytest.raises(sqlite3.IntegrityError, match="canonical"):
        add_email(conn, "copy-2", body="same body", dup=first_copy)
    assert add_email(conn, "copy-3", body="same body", dup=original) > 0


def test_duplicate_state_requires_reference(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO emails (source, provider_message_id, sender_email_normalized, body, "
                     "received_at, content_fingerprint, processing_state) "
                     "VALUES ('demo', 'x', 'a@b.example.test', 'b', ?, ?, 'DUPLICATE_CONTENT')",
                     (TS, "a" * 64))


def test_duplicate_is_terminal_and_never_a_version_source(orgs):
    original = matched_email(orgs, "orig", body="same body")
    dup = add_email(orgs, "copy", body="same body", dup=original)
    with pytest.raises(sqlite3.IntegrityError, match="terminal"):
        db.set_processing_state(orgs, dup, "ANALYZED")
    with pytest.raises(sqlite3.IntegrityError, match="terminal"):
        db.assign_email_match(orgs, dup, "ORG-007", "MANUAL")
    db.create_response_version(orgs, organization_id="ORG-007", status="CONFIRMED", source="ai",
                               response_type="INITIAL_REPLY", source_email_id=original,
                               representatives=THREE_REPS[:2])
    with pytest.raises(sqlite3.IntegrityError, match="duplicate"):
        db.create_response_version(orgs, organization_id="ORG-007", status="REJECTED", source="ai",
                                   response_type="CORRECTION", source_email_id=dup)
    current = db.get_current_response(orgs, "ORG-007")
    assert current["version_number"] == 1 and current["status"] == "CONFIRMED"


# ---------------------------------------------------------------- responses and versions

def test_first_version_creates_response_and_pointer(orgs):
    e = matched_email(orgs, "v-1")
    version_id = db.create_response_version(
        orgs, organization_id="ORG-007", status="CONFIRMED", source="ai",
        response_type="INITIAL_REPLY", source_email_id=e, attending_count_stated=3,
        review_reasons=["MORE_THAN_TWO_REPRESENTATIVES"], representatives=THREE_REPS)
    row = orgs.execute("SELECT * FROM responses WHERE organization_id = 'ORG-007'").fetchone()
    assert row["current_version_id"] == version_id
    current = db.get_current_response(orgs, "ORG-007")
    assert current["version_number"] == 1
    assert len(current["representatives"]) == 3
    assert current["needs_manual_review"] is True
    assert current["review_reasons"] == ["MORE_THAN_TWO_REPRESENTATIVES"]


def test_one_source_email_creates_at_most_one_version(orgs):
    e = matched_email(orgs, "v-2")
    db.create_response_version(orgs, organization_id="ORG-007", status="CONFIRMED", source="ai",
                               response_type="INITIAL_REPLY", source_email_id=e,
                               representatives=THREE_REPS[:2])
    with pytest.raises(sqlite3.IntegrityError, match="source_email_id"):
        db.create_response_version(orgs, organization_id="ORG-007", status="CONFIRMED", source="ai",
                                   response_type="ADDITIONAL_INFO", source_email_id=e)
    assert count(orgs, "response_versions") == 1
    assert db.get_current_response(orgs, "ORG-007")["version_number"] == 1


def test_version_source_email_must_be_matched_to_same_org(orgs):
    unmatched = add_email(orgs, "v-3")
    other = matched_email(orgs, "v-4", org="ORG-001")
    for email_id in (unmatched, other):
        with pytest.raises(sqlite3.IntegrityError, match="matched to this organization"):
            db.create_response_version(orgs, organization_id="ORG-007", status="CONFIRMED", source="ai",
                                       response_type="INITIAL_REPLY", source_email_id=email_id)
    assert count(orgs, "responses") == 0


def test_additional_info_carries_effective_status(orgs):
    e1, e2 = matched_email(orgs, "ai-1"), matched_email(orgs, "ai-2")
    db.create_response_version(orgs, organization_id="ORG-007", status="CONFIRMED", source="ai",
                               response_type="INITIAL_REPLY", source_email_id=e1,
                               representatives=[rep("Daniel", "Reed", "Head")],
                               missing_fields=["representative_2"], review_reasons=["MISSING_REQUIRED_FIELD"])
    db.create_response_version(orgs, organization_id="ORG-007", status="CONFIRMED", source="ai",
                               response_type="ADDITIONAL_INFO", source_email_id=e2,
                               representatives=[rep("Daniel", "Reed", "Head", "d.reed@x.example.test")],
                               missing_fields=["representative_2"], review_reasons=["MISSING_REQUIRED_FIELD"])
    history = db.get_response_history(orgs, "ORG-007")
    assert [(v["response_type"], v["status"]) for v in history] == [
        ("INITIAL_REPLY", "CONFIRMED"), ("ADDITIONAL_INFO", "CONFIRMED")]


@pytest.mark.parametrize("kwargs, error", [
    ({"status": "MAYBE"}, ValueError),
    ({"response_type": None}, ValueError),
    ({"source_email_id": None}, ValueError),
    ({"review_reasons": ["MADE_UP"]}, ValueError),
    ({"contact_details": {"name": "x"}}, ValueError),
    ({"representatives": [{"first_name": "A", "nickname": "B"}]}, ValueError),
    ({"representatives": [rep("A", "B", "C", missing=["email"])]}, ValueError),
    ({"status": "NEEDS_REVIEW", "review_reasons": []}, sqlite3.IntegrityError),
    ({"rejection_reason": "busy"}, sqlite3.IntegrityError),
    ({"representatives": [rep("A", "B", "C", "x@y.example.test"), rep("D", "E", "F", "X@y.example.test")]},
     sqlite3.IntegrityError),
])
def test_invalid_versions_rejected_and_rolled_back(orgs, kwargs, error):
    e = matched_email(orgs, "bad-v")
    params = {"organization_id": "ORG-007", "status": "CONFIRMED", "source": "ai",
              "response_type": "INITIAL_REPLY", "source_email_id": e}
    params.update(kwargs)
    with pytest.raises(error):
        db.create_response_version(orgs, **params)
    assert count(orgs, "responses") == 0
    assert count(orgs, "response_versions") == 0
    assert count(orgs, "representatives") == 0


def test_manual_version_rules(orgs):
    e = matched_email(orgs, "man-1")
    db.create_response_version(orgs, organization_id="ORG-007", status="CONFIRMED", source="ai",
                               response_type="INITIAL_REPLY", source_email_id=e,
                               representatives=THREE_REPS[:2])
    with pytest.raises(ValueError):
        db.create_response_version(orgs, organization_id="ORG-007", status="PARTIAL", source="manual",
                                   response_type="CORRECTION")
    db.create_response_version(orgs, organization_id="ORG-007", status="PARTIAL", source="manual",
                               representatives=THREE_REPS[:1])
    current = db.get_current_response(orgs, "ORG-007")
    assert (current["source"], current["response_type"], current["status"]) == ("manual", None, "PARTIAL")
    assert current["response_sender_email"] == "elaqe@gence-tehsil.example.test"


def _two_versions(conn):
    e1, e2 = matched_email(conn, "h-1"), matched_email(conn, "h-2")
    v1 = db.create_response_version(conn, organization_id="ORG-007", status="CONFIRMED", source="ai",
                                    response_type="INITIAL_REPLY", source_email_id=e1,
                                    review_reasons=["MORE_THAN_TWO_REPRESENTATIVES"],
                                    representatives=THREE_REPS)
    v2 = db.create_response_version(conn, organization_id="ORG-007", status="PARTIAL", source="ai",
                                    response_type="CORRECTION", source_email_id=e2, attending_count_stated=1,
                                    representatives=[THREE_REPS[1]])
    rid = conn.execute("SELECT id FROM responses WHERE organization_id = 'ORG-007'").fetchone()[0]
    return rid, v1, v2


def test_pointer_moves_forward_and_history_preserved(orgs):
    rid, v1, v2 = _two_versions(orgs)
    history = db.get_response_history(orgs, "ORG-007")
    assert [v["version_number"] for v in history] == [1, 2]
    assert history[0]["needs_manual_review"] is True
    assert history[0]["review_reasons"] == ["MORE_THAN_TWO_REPRESENTATIVES"]
    assert len(history[0]["representatives"]) == 3
    assert orgs.execute("SELECT current_version_id FROM responses WHERE id = ?", (rid,)).fetchone()[0] == v2


def test_pointer_cannot_move_back_be_cleared_or_cross_responses(orgs):
    rid, v1, v2 = _two_versions(orgs)
    with pytest.raises(sqlite3.IntegrityError, match="latest"):
        orgs.execute("UPDATE responses SET current_version_id = ?, needs_manual_review = 1, "
                     "review_reasons = '[\"MORE_THAN_TWO_REPRESENTATIVES\"]' WHERE id = ?", (v1, rid))
    with pytest.raises(sqlite3.IntegrityError, match="cleared"):
        orgs.execute("UPDATE responses SET current_version_id = NULL WHERE id = ?", (rid,))
    other_email = matched_email(orgs, "o-1", org="ORG-001", sender="info@xezer-reqemsal.example.test")
    other_v = db.create_response_version(orgs, organization_id="ORG-001", status="CONFIRMED", source="ai",
                                         response_type="INITIAL_REPLY", source_email_id=other_email)
    with pytest.raises(sqlite3.IntegrityError, match="belong"):
        orgs.execute("UPDATE responses SET current_version_id = ? WHERE id = ?", (other_v, rid))
    with pytest.raises(sqlite3.IntegrityError):
        orgs.execute("UPDATE responses SET organization_id = 'ORG-002' WHERE id = ?", (rid,))
    with pytest.raises(sqlite3.IntegrityError):
        orgs.execute("DELETE FROM responses")


def _raw_version(conn, rid, number):
    conn.execute(
        "INSERT INTO response_versions (response_id, version_number, status, contact_details, evidence, "
        "missing_fields, needs_manual_review, review_reasons, source, created_at) "
        "VALUES (?, ?, 'CONFIRMED', '{}', '[]', '[]', 0, '[]', 'manual', 't')", (rid, number))


def test_version_numbers_cannot_be_skipped_and_previous_must_be_current(orgs):
    rid, v1, v2 = _two_versions(orgs)
    with pytest.raises(sqlite3.IntegrityError, match="sequential"):
        _raw_version(orgs, rid, 4)
    orgs.execute("BEGIN")
    _raw_version(orgs, rid, 3)  # not made current
    with pytest.raises(sqlite3.IntegrityError, match="previous version must be current"):
        _raw_version(orgs, rid, 4)
    orgs.execute("ROLLBACK")


def test_versions_are_immutable(orgs):
    rid, v1, v2 = _two_versions(orgs)
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        orgs.execute("UPDATE response_versions SET status = 'REJECTED' WHERE id = ?", (v1,))
    with pytest.raises(sqlite3.IntegrityError):
        orgs.execute("DELETE FROM response_versions WHERE id = ?", (v1,))
    with pytest.raises(sqlite3.IntegrityError):
        orgs.execute("UPDATE response_versions SET review_reasons = '[]', needs_manual_review = 0 "
                     "WHERE id = ?", (v1,))


def test_manual_raw_version_with_response_type_rejected(orgs):
    rid, v1, v2 = _two_versions(orgs)
    with pytest.raises(sqlite3.IntegrityError):
        orgs.execute(
            "INSERT INTO response_versions (response_id, version_number, response_type, status, "
            "contact_details, evidence, missing_fields, needs_manual_review, review_reasons, source, "
            "created_at) VALUES (?, 3, 'CORRECTION', 'PARTIAL', '{}', '[]', '[]', 0, '[]', 'manual', 't')",
            (rid,))


# ---------------------------------------------------------------- representatives

def test_more_than_two_representatives_preserved(orgs):
    e = matched_email(orgs, "r-1")
    five = THREE_REPS + [rep("A", "B", "C"), rep("D", "E", None, missing=["position"])]
    db.create_response_version(orgs, organization_id="ORG-007", status="CONFIRMED", source="ai",
                               response_type="INITIAL_REPLY", source_email_id=e,
                               review_reasons=["MORE_THAN_TWO_REPRESENTATIVES"], representatives=five)
    reps = db.get_current_response(orgs, "ORG-007")["representatives"]
    assert len(reps) == 5
    assert reps[4]["missing_fields"] == ["position"]


def _raw_rep(conn, version_id, order_index):
    conn.execute("INSERT INTO representatives (response_version_id, order_index, first_name, missing_fields) "
                 "VALUES (?, ?, 'X', '[]')", (version_id, order_index))


def test_finalized_versions_accept_no_new_representatives(orgs):
    rid, v1, v2 = _two_versions(orgs)
    with pytest.raises(sqlite3.IntegrityError, match="still being created"):
        _raw_rep(orgs, v1, 4)
    with pytest.raises(sqlite3.IntegrityError, match="still being created"):
        _raw_rep(orgs, v2, 2)
    assert orgs.execute("SELECT COUNT(*) FROM representatives WHERE response_version_id = ?",
                        (v1,)).fetchone()[0] == 3


def test_representatives_are_immutable(orgs):
    _two_versions(orgs)
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        orgs.execute("UPDATE representatives SET position = 'x'")
    with pytest.raises(sqlite3.IntegrityError):
        orgs.execute("DELETE FROM representatives")
    with pytest.raises(sqlite3.IntegrityError):
        orgs.execute("UPDATE representatives SET response_version_id = 999")


# ---------------------------------------------------------------- review-state aggregation

def test_correction_clears_version_issue_but_keeps_independent_email_issue(orgs):
    e1 = matched_email(orgs, "rv-1")
    db.create_response_version(orgs, organization_id="ORG-007", status="CONFIRMED", source="ai",
                               response_type="INITIAL_REPLY", source_email_id=e1,
                               review_reasons=["MORE_THAN_TWO_REPRESENTATIVES"], representatives=THREE_REPS)
    pending = matched_email(orgs, "rv-2")
    db.add_processing_log(orgs, pending, "APPLY_UPDATE", "STATUS_CHANGE_WITHOUT_CORRECTION")
    db.set_processing_state(orgs, pending, "NEEDS_REVIEW")
    current = db.get_current_response(orgs, "ORG-007")
    assert current["review_reasons"] == ["MORE_THAN_TWO_REPRESENTATIVES", "STATUS_CHANGE_WITHOUT_CORRECTION"]

    e3 = matched_email(orgs, "rv-3")
    db.create_response_version(orgs, organization_id="ORG-007", status="PARTIAL", source="ai",
                               response_type="CORRECTION", source_email_id=e3, attending_count_stated=1,
                               representatives=[THREE_REPS[1]])
    current = db.get_current_response(orgs, "ORG-007")
    assert current["version_needs_manual_review"] is False
    assert current["needs_manual_review"] is True
    assert current["review_reasons"] == ["STATUS_CHANGE_WITHOUT_CORRECTION"]
    assert current["previous_versions"][0]["review_reasons"] == ["MORE_THAN_TWO_REPRESENTATIVES"]

    db.set_processing_state(orgs, pending, "NO_CHANGE")  # resolved (Phase 7 will do this via the UI)
    current = db.get_current_response(orgs, "ORG-007")
    assert current["needs_manual_review"] is False and current["review_reasons"] == []


def test_only_reasons_since_last_entering_review_count(orgs):
    e1 = matched_email(orgs, "rc-1")
    db.create_response_version(orgs, organization_id="ORG-007", status="CONFIRMED", source="ai",
                               response_type="INITIAL_REPLY", source_email_id=e1,
                               representatives=THREE_REPS[:2])
    e2 = matched_email(orgs, "rc-2")
    db.add_processing_log(orgs, e2, "APPLY_UPDATE", "OUT_OF_ORDER_CONFLICT")
    db.set_processing_state(orgs, e2, "NEEDS_REVIEW")
    assert db.get_current_response(orgs, "ORG-007")["review_reasons"] == ["OUT_OF_ORDER_CONFLICT"]
    db.set_processing_state(orgs, e2, "FAILED")
    db.set_processing_state(orgs, e2, "RECEIVED")
    db.set_processing_state(orgs, e2, "NEEDS_REVIEW")
    assert db.get_current_response(orgs, "ORG-007")["review_reasons"] == []


def test_refresh_is_deterministic_and_idempotent(orgs):
    rid, v1, v2 = _two_versions(orgs)
    before = orgs.execute("SELECT * FROM responses WHERE id = ?", (rid,)).fetchone()
    db.refresh_response_review_state(orgs, "ORG-007")
    db.refresh_response_review_state(orgs, "ORG-007")
    after = orgs.execute("SELECT * FROM responses WHERE id = ?", (rid,)).fetchone()
    assert tuple(before) == tuple(after)


def test_org_review_state_must_include_current_version_reasons(orgs):
    e = matched_email(orgs, "inc-1")
    db.create_response_version(orgs, organization_id="ORG-007", status="CONFIRMED", source="ai",
                               response_type="INITIAL_REPLY", source_email_id=e,
                               review_reasons=["MORE_THAN_TWO_REPRESENTATIVES"], representatives=THREE_REPS)
    with pytest.raises(sqlite3.IntegrityError, match="must include"):
        orgs.execute("UPDATE responses SET needs_manual_review = 0, review_reasons = '[]' "
                     "WHERE organization_id = 'ORG-007'")
    with pytest.raises(sqlite3.IntegrityError, match="unknown review reason"):
        orgs.execute("UPDATE responses SET review_reasons = '[\"MORE_THAN_TWO_REPRESENTATIVES\", \"X\"]' "
                     "WHERE organization_id = 'ORG-007'")


# ---------------------------------------------------------------- contact email distinction

def test_alternative_sender_does_not_overwrite_invited_contact(orgs):
    e = add_email(orgs, "alt-1", sender="a.petrova@caspian-data-institute.example.test")
    db.assign_email_match(orgs, e, "ORG-006", "ALTERNATIVE_SENDER")
    db.create_response_version(orgs, organization_id="ORG-006", status="NEEDS_REVIEW", source="ai",
                               response_type="INITIAL_REPLY", source_email_id=e,
                               review_reasons=["AMBIGUOUS_DECISION"])
    current = db.get_current_response(orgs, "ORG-006")
    assert current["contact_email"] == "secretary@caspian-data-institute.example.test"
    assert current["response_sender_email"] == "a.petrova@caspian-data-institute.example.test"
    assert db.get_organization(orgs, "ORG-006")["invited_contact_email"] == \
        "secretary@caspian-data-institute.example.test"


# ---------------------------------------------------------------- processing logs and redaction

def test_processing_log_with_ai_output(conn):
    e = add_email(conn, "l-1")
    ai = {"response_type": "ADDITIONAL_INFO", "status": None, "review_reasons": []}
    log_id = db.add_processing_log(conn, e, "VALIDATE", "OK", ai_output=ai)
    stored = [l for l in db.get_processing_logs(conn, e) if l["id"] == log_id][0]
    assert stored["ai_output"] == ai
    assert stored["ai_output"]["status"] is None


@pytest.mark.parametrize("step, result, ai_output, error", [
    ("STATE_CHANGE", "ANALYZED", None, ValueError),
    ("MATCH", "EXACT_INVITED_CONTACT", None, ValueError),
    ("ANALYZE", "WHATEVER", None, ValueError),
    ("FETCH", "OK", None, ValueError),
    ("ANALYZE", "OK", "[1, 2]", ValueError),
    ("ANALYZE", "OK", "{not json", json.JSONDecodeError),
])
def test_invalid_processing_logs_rejected(conn, step, result, ai_output, error):
    e = add_email(conn, "l-2")
    with pytest.raises(error):
        db.add_processing_log(conn, e, step, result, ai_output=ai_output)


def test_match_failure_can_be_logged(conn):
    e = add_email(conn, "l-3")
    db.add_processing_log(conn, e, "MATCH", "ORGANIZATION_NOT_MATCHED")
    assert db.get_processing_logs(conn, e)[-1]["result"] == "ORGANIZATION_NOT_MATCHED"


def test_raw_sql_log_constraints(conn):
    e = add_email(conn, "l-4")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO processing_logs (email_id, step, result, created_at) "
                     "VALUES (?, 'ANALYZE', 'WHATEVER', 't')", (e,))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO processing_logs (email_id, step, result, ai_output, created_at) "
                     "VALUES (?, 'ANALYZE', 'OK', '{bad', 't')", (e,))


def test_logs_are_append_only(conn):
    e = add_email(conn, "l-5")
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        conn.execute("UPDATE processing_logs SET result = 'OK'")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM processing_logs")
    assert len(db.get_processing_logs(conn, e)) == 1


def test_secret_redaction_preserves_valid_json(conn):
    e = add_email(conn, "l-6")
    fake_key = "sk-" + "A1b2C3d4E5f6G7h8"
    ai = {"evidence": [{"quote": f"use {fake_key} now", "supports": "status"}],
          "nested": {"api_key": "plain-value", "list": ["AIza" + "x" * 30, 3, None, True]},
          "note": "password=hunter22 and Bearer abcdefghijkl"}
    error = "request failed: Authorization: Bearer abcdefghijklmnop " + "x" * 5000
    log_id = db.add_processing_log(conn, e, "ANALYZE", "FAILED", ai_output=ai, error=error)
    raw = conn.execute("SELECT ai_output, error FROM processing_logs WHERE id = ?", (log_id,)).fetchone()
    parsed = json.loads(raw["ai_output"])
    text = raw["ai_output"] + raw["error"]
    for secret in (fake_key, "plain-value", "AIza" + "x" * 30, "hunter22", "abcdefghijkl"):
        assert secret not in text
    assert parsed["evidence"][0]["quote"] == "use [REDACTED] now"
    assert parsed["nested"]["api_key"] == "[REDACTED]"
    assert parsed["nested"]["list"][1:] == [3, None, True]
    assert len(raw["error"]) <= db.MAX_ERROR_LENGTH


def test_redaction_leaves_normal_text_unchanged():
    text = "Gəncə Təhsil Fondu tədbirdə iştirakını təsdiqləyir."
    assert db.redact_text(text) == text


# ---------------------------------------------------------------- transactions and injection safety

def test_transaction_rolls_back_on_error(conn):
    with pytest.raises(RuntimeError):
        with db.transaction(conn):
            add_email(conn, "t-1")
            raise RuntimeError("boom")
    assert count(conn, "emails") == 0
    assert count(conn, "processing_logs") == 0
    assert not conn.in_transaction


def test_nested_calls_join_outer_transaction(orgs):
    with pytest.raises(sqlite3.IntegrityError):
        with db.transaction(orgs):
            e = add_email(orgs, "t-2")
            db.assign_email_match(orgs, e, "ORG-007", "EXACT_INVITED_CONTACT")
            add_email(orgs, "t-2")  # violates uniqueness
    assert count(orgs, "emails") == 0


def test_injection_style_input_is_stored_verbatim(orgs, tmp_path):
    nasty = "x'); DROP TABLE emails; --"
    e = add_email(orgs, nasty, body=nasty)
    assert db.get_email(orgs, e)["provider_message_id"] == nasty
    assert db.get_email_by_provider_id(orgs, "demo", nasty)["body"] == nasty
    path = _write_csv(tmp_path / "inj.csv", [
        ["ORG-X", "Robert'); DROP TABLE organizations;--", "r@r.example.test", "r.example.test", "t-x"]])
    db.import_organizations(orgs, path)
    assert db.get_organization(orgs, "ORG-X")["organization_name"].startswith("Robert');")
    assert {r[0] for r in orgs.execute("SELECT name FROM sqlite_schema WHERE type='table'")} == \
        set(db.EXPECTED_TABLES)


# ---------------------------------------------------------------- fixture replay

def _load(name):
    with open(DEMO_DIR / name, encoding="utf-8") as f:
        return json.load(f)


def _fingerprint(email):
    def norm(text):
        return text.replace("\r\n", "\n").replace("\r", "\n").strip()
    raw = "\n".join([email["sender_email"].strip().lower(), norm(email["subject"]), norm(email["body"])])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _replay(conn, provider_ids):
    emails = {e["provider_message_id"]: e for e in _load("emails.json")}
    expected = {r["provider_message_id"]: r for r in _load("expected_results.json")}
    for pid in provider_ids:
        email, record = emails[pid], expected[pid]
        email_id = db.insert_email(
            conn, source=email["source"], provider_message_id=pid, rfc_message_id=email["rfc_message_id"],
            thread_id=email["thread_id"], sender_email=email["sender_email"], subject=email["subject"],
            body=email["body"], received_at=email["received_at"], content_fingerprint=_fingerprint(email))
        db.assign_email_match(conn, email_id, record["organization_id"], record["expected_match_method"])
        db.add_processing_log(conn, email_id, "VALIDATE", "OK", ai_output=record["expected_ai_output"])
        db.set_processing_state(conn, email_id, "ANALYZED")
        state = record["expected_current_response_after_processing"]
        db.create_response_version(
            conn, organization_id=record["organization_id"], status=state["status"], source="ai",
            response_type=record["expected_response_type"], source_email_id=email_id,
            attending_count_stated=state["attending_count_stated"],
            rejection_reason=state["rejection_reason"], contact_details=state["contact_details"],
            evidence=record["expected_ai_output"]["evidence"], missing_fields=state["missing_fields"],
            review_reasons=state["review_reasons"], representatives=state["representatives"])
        db.set_processing_state(conn, email_id, "APPLIED")
    return expected


@pytest.mark.parametrize("sequence, org", [(["demo-002", "demo-007"], "ORG-002"),
                                           (["demo-008", "demo-009"], "ORG-007"),
                                           (["demo-006"], "ORG-006")])
def test_fixture_replay_matches_expected_results(orgs, sequence, org):
    expected = _replay(orgs, sequence)
    current = db.get_current_response(orgs, org)
    final = expected[sequence[-1]]["expected_current_response_after_processing"]
    for key, value in final.items():
        assert current[key] == value, key
    assert current["needs_manual_review"] == expected[sequence[-1]]["expected_manual_review"]
    assert current["review_reasons"] == expected[sequence[-1]]["expected_review_reasons"]
    first = expected[sequence[0]]["expected_current_response_after_processing"]
    v1 = db.get_response_history(orgs, org)[0]
    assert v1["status"] == first["status"]
    assert v1["review_reasons"] == first["review_reasons"]
    assert v1["representatives"] == first["representatives"]


def test_context_builder_returns_current_response_representatives_for_demo_002(orgs):
    _replay(orgs, ["demo-002"])

    assert build_current_response_context(orgs, "ORG-002") == CurrentResponseContext(
        representatives=(
            KnownRepresentative(
                first_name="Daniel",
                last_name="Reed",
                position="Head of Partnerships",
                email=None,
            ),
        )
    )


def test_context_builder_preserves_demo_008_representative_order(orgs):
    _replay(orgs, ["demo-008"])

    context = build_current_response_context(orgs, "ORG-007")

    assert context == CurrentResponseContext(
        representatives=(
            KnownRepresentative("Elvin", "Qasımov", "icraçı direktor", None),
            KnownRepresentative("Səbinə", "Rzayeva", "proqram meneceri", None),
            KnownRepresentative("Tural", "Nəsibov", "kommunikasiya mütəxəssisi", None),
        )
    )


def test_context_builder_returns_none_when_organization_has_no_response(orgs):
    assert build_current_response_context(orgs, "ORG-002") is None


def test_fixture_replay_keeps_raw_ai_output_with_null_status(orgs):
    _replay(orgs, ["demo-002", "demo-007"])
    e7 = db.get_email_by_provider_id(orgs, "demo", "demo-007")
    ai_logs = [l["ai_output"] for l in db.get_processing_logs(orgs, e7["id"]) if l["ai_output"]]
    assert ai_logs[0]["response_type"] == "ADDITIONAL_INFO"
    assert ai_logs[0]["status"] is None
    assert db.get_current_response(orgs, "ORG-002")["status"] == "CONFIRMED"


def test_fixture_duplicate_email_010_cannot_change_response(orgs):
    _replay(orgs, ["demo-001"])
    emails = {e["provider_message_id"]: e for e in _load("emails.json")}
    original = db.get_email_by_provider_id(orgs, "demo", "demo-001")
    dup_email = emails["demo-010"]
    assert _fingerprint(dup_email) == original["content_fingerprint"]
    dup_id = db.insert_email(
        orgs, source="demo", provider_message_id="demo-010", rfc_message_id=dup_email["rfc_message_id"],
        thread_id=dup_email["thread_id"], sender_email=dup_email["sender_email"],
        subject=dup_email["subject"], body=dup_email["body"], received_at=dup_email["received_at"],
        content_fingerprint=_fingerprint(dup_email), duplicate_of_email_id=original["id"])
    assert db.get_email(orgs, dup_id)["processing_state"] == "DUPLICATE_CONTENT"
    with pytest.raises(sqlite3.IntegrityError):
        db.create_response_version(orgs, organization_id="ORG-001", status="CONFIRMED", source="ai",
                                   response_type="INITIAL_REPLY", source_email_id=dup_id)
    assert db.get_current_response(orgs, "ORG-001")["version_number"] == 1
