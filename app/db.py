"""SQLite data-access layer (Phase 3).

Scope: schema, connections, transactions, initialization, organization CSV
import and the data-access helpers required by the approved data model
(ARCHITECTURE §7, DECISIONS D1 and D10). This module makes no business
decisions: organization matching, duplicate detection, AI analysis and the
update rules of ARCHITECTURE §6 belong to later phases and call these helpers.

Contact addresses — three distinct concepts:

* ``organizations.invited_contact_email`` — the address the invitation was
  sent to. It is never overwritten, even when someone else replies.
* ``emails.sender_email_normalized`` — who actually sent a given email.
* ``response_sender_email`` — derived (not stored): the sender of the source
  email of the relevant response version (for manual versions, of the latest
  AI version). ``contact_email`` returned by :func:`get_current_response` is
  always the canonical invited contact address.

Developer-facing error messages are in English (approved); the dashboard
translates them for users in Phase 7.
"""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

from app.config import load_settings

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ORGANIZATIONS_CSV = PROJECT_ROOT / "data" / "demo" / "organizations.csv"

SCHEMA_VERSION = 3  # additive persisted invitation baseline
BUSY_TIMEOUT_MS = 5000
MAX_ERROR_LENGTH = 2000
REDACTED = "[REDACTED]"

# ---------------------------------------------------------------------------
# Allowed values (DECISIONS D10)
# ---------------------------------------------------------------------------

EMAIL_SOURCES = ("demo", "gmail")
PROCESSING_STATES = (
    "RECEIVED", "DUPLICATE_CONTENT", "ANALYZED", "APPLIED",
    "NO_CHANGE", "NEEDS_REVIEW", "FAILED",
)
MATCH_METHODS = ("EXACT_INVITED_CONTACT", "ALTERNATIVE_SENDER", "MANUAL")
MATCH_FAILURE_RESULTS = ("ORGANIZATION_NOT_MATCHED", "INVITATION_NOT_ESTABLISHED")
RESPONSE_STATUSES = ("CONFIRMED", "REJECTED", "PARTIAL", "NEEDS_REVIEW")
VERSION_RESPONSE_TYPES = ("INITIAL_REPLY", "CORRECTION", "ADDITIONAL_INFO")
VERSION_SOURCES = ("ai", "manual")

AI_REVIEW_REASONS = (
    "AMBIGUOUS_DECISION", "ORGANIZATION_UNCLEAR", "CONFLICTING_INFORMATION",
    "MISSING_REQUIRED_FIELD", "MORE_THAN_TWO_REPRESENTATIVES",
    "SENDER_RELATIONSHIP_UNCLEAR", "REFERS_TO_ATTACHMENT",
    "SUSPICIOUS_INSTRUCTIONS", "OTHER",
)
BACKEND_REVIEW_REASONS = (
    "ORGANIZATION_NOT_MATCHED", "INVITATION_NOT_ESTABLISHED", "VALIDATION_FAILED",
    "CORRECTION_WITHOUT_EVIDENCE", "STATUS_CHANGE_WITHOUT_CORRECTION",
    "OUT_OF_ORDER_CONFLICT", "ADDITIONAL_INFO_WITHOUT_RESPONSE",
)
REVIEW_REASONS = AI_REVIEW_REASONS + BACKEND_REVIEW_REASONS

LOG_STEPS = (
    "INGEST", "DUPLICATE_CHECK", "PRE_CHECK", "ANALYZE", "VALIDATE",
    "MATCH", "APPLY_UPDATE", "REVIEW", "STATE_CHANGE",
)
LOG_OUTCOMES = (
    "OK", "DUPLICATE_MESSAGE_ID", "DUPLICATE_CONTENT", "VERSION_CREATED",
    "NO_CHANGE", "SUPERSEDED", "FAILED",
)
GENERAL_LOG_RESULTS = LOG_OUTCOMES + REVIEW_REASONS

ORGANIZATION_CSV_HEADERS = (
    "organization_id", "organization_name", "invited_contact_email",
    "email_domain", "invitation_thread_id",
)
CONTACT_DETAIL_KEYS = ("name", "position", "phone", "email")
REPRESENTATIVE_REQUIRED_FIELDS = ("first_name", "last_name", "position")

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class DatabaseError(Exception):
    """Base class for errors raised by this module."""


class SchemaVersionError(DatabaseError):
    """The database file has an unknown or unsupported schema version."""


class OrganizationImportError(DatabaseError):
    """The organization CSV is invalid or conflicts with stored data."""


# ---------------------------------------------------------------------------
# Schema (constants are trusted code; no user input is ever formatted into SQL)
# ---------------------------------------------------------------------------

def _sql_in(values: Iterable[str]) -> str:
    return ", ".join(f"'{v}'" for v in values)


_STATES = _sql_in(PROCESSING_STATES)
_REASONS = _sql_in(REVIEW_REASONS)
_NOW = "strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"

SCHEMA_STATEMENTS: tuple[str, ...] = (
    # ----- tables -----
    """
    CREATE TABLE IF NOT EXISTS organizations (
      organization_id       TEXT PRIMARY KEY CHECK (organization_id <> ''),
      organization_name     TEXT NOT NULL CHECK (trim(organization_name) <> ''),
      normalized_name       TEXT NOT NULL CHECK (normalized_name <> ''),
      invited_contact_email TEXT NOT NULL UNIQUE
            CHECK (invited_contact_email = lower(trim(invited_contact_email))
                   AND invited_contact_email LIKE '_%@_%._%'),
      email_domain          TEXT NOT NULL
            CHECK (email_domain = substr(invited_contact_email, instr(invited_contact_email, '@') + 1)),
      invitation_thread_id  TEXT NOT NULL UNIQUE CHECK (invitation_thread_id <> '')
    ) STRICT
    """,
    f"""
    CREATE TABLE IF NOT EXISTS emails (
      id                      INTEGER PRIMARY KEY,
      source                  TEXT NOT NULL CHECK (source IN ({_sql_in(EMAIL_SOURCES)})),
      provider_message_id     TEXT NOT NULL CHECK (provider_message_id <> ''),
      rfc_message_id          TEXT,
      thread_id               TEXT,
      sender_email_normalized TEXT NOT NULL
            CHECK (sender_email_normalized = lower(trim(sender_email_normalized))
                   AND sender_email_normalized LIKE '_%@_%'),
      subject                 TEXT,
      body                    TEXT NOT NULL,
      received_at             TEXT NOT NULL
            CHECK (julianday(received_at) IS NOT NULL
                   AND (received_at GLOB '*[+-][0-9][0-9]:[0-9][0-9]' OR received_at GLOB '*Z')),
      content_fingerprint     TEXT NOT NULL
            CHECK (length(content_fingerprint) = 64 AND content_fingerprint NOT GLOB '*[^0-9a-f]*'),
      duplicate_of_email_id   INTEGER REFERENCES emails(id),
      matched_organization_id TEXT REFERENCES organizations(organization_id),
      match_method            TEXT CHECK (match_method IN ({_sql_in(MATCH_METHODS)})),
      processing_state        TEXT NOT NULL CHECK (processing_state IN ({_STATES})),
      UNIQUE (source, provider_message_id),
      CHECK ((matched_organization_id IS NULL) = (match_method IS NULL)),
      CHECK ((processing_state = 'DUPLICATE_CONTENT') = (duplicate_of_email_id IS NOT NULL))
    ) STRICT
    """,
    """
    CREATE TABLE IF NOT EXISTS responses (
      id                  INTEGER PRIMARY KEY,
      organization_id     TEXT NOT NULL UNIQUE REFERENCES organizations(organization_id),
      current_version_id  INTEGER REFERENCES response_versions(id) DEFERRABLE INITIALLY DEFERRED,
      needs_manual_review INTEGER NOT NULL CHECK (needs_manual_review IN (0, 1)),
      review_reasons      TEXT NOT NULL
            CHECK (json_valid(review_reasons) AND json_type(review_reasons) = 'array'),
      updated_at          TEXT NOT NULL,
      CHECK (needs_manual_review = (json_array_length(review_reasons) > 0))
    ) STRICT
    """,
    f"""
    CREATE TABLE IF NOT EXISTS response_versions (
      id                     INTEGER PRIMARY KEY,
      response_id            INTEGER NOT NULL REFERENCES responses(id),
      version_number         INTEGER NOT NULL CHECK (version_number >= 1),
      response_type          TEXT CHECK (response_type IN ({_sql_in(VERSION_RESPONSE_TYPES)})),
      status                 TEXT NOT NULL CHECK (status IN ({_sql_in(RESPONSE_STATUSES)})),
      attending_count_stated INTEGER CHECK (attending_count_stated >= 0),
      rejection_reason       TEXT,
      contact_details        TEXT NOT NULL
            CHECK (json_valid(contact_details) AND json_type(contact_details) = 'object'),
      evidence               TEXT NOT NULL CHECK (json_valid(evidence) AND json_type(evidence) = 'array'),
      missing_fields         TEXT NOT NULL
            CHECK (json_valid(missing_fields) AND json_type(missing_fields) = 'array'),
      needs_manual_review    INTEGER NOT NULL CHECK (needs_manual_review IN (0, 1)),
      review_reasons         TEXT NOT NULL
            CHECK (json_valid(review_reasons) AND json_type(review_reasons) = 'array'),
      source                 TEXT NOT NULL CHECK (source IN ({_sql_in(VERSION_SOURCES)})),
      source_email_id        INTEGER REFERENCES emails(id),
      created_at             TEXT NOT NULL,
      UNIQUE (response_id, version_number),
      CHECK (needs_manual_review = (json_array_length(review_reasons) > 0)),
      CHECK (status <> 'NEEDS_REVIEW' OR needs_manual_review = 1),
      CHECK (rejection_reason IS NULL OR status = 'REJECTED'),
      CHECK ((source = 'ai' AND response_type IS NOT NULL AND source_email_id IS NOT NULL)
          OR (source = 'manual' AND response_type IS NULL))
    ) STRICT
    """,
    """
    CREATE TABLE IF NOT EXISTS representatives (
      id                  INTEGER PRIMARY KEY,
      response_version_id INTEGER NOT NULL REFERENCES response_versions(id),
      order_index         INTEGER NOT NULL CHECK (order_index >= 1),
      first_name          TEXT,
      last_name           TEXT,
      position            TEXT,
      email_normalized    TEXT
            CHECK (email_normalized IS NULL
                   OR (email_normalized = lower(trim(email_normalized)) AND email_normalized LIKE '_%@_%')),
      missing_fields      TEXT NOT NULL
            CHECK (json_valid(missing_fields) AND json_type(missing_fields) = 'array'),
      UNIQUE (response_version_id, order_index)
    ) STRICT
    """,
    f"""
    CREATE TABLE IF NOT EXISTS processing_logs (
      id         INTEGER PRIMARY KEY,
      email_id   INTEGER NOT NULL REFERENCES emails(id),
      step       TEXT NOT NULL CHECK (step IN ({_sql_in(LOG_STEPS)})),
      result     TEXT NOT NULL,
      ai_output  TEXT CHECK (ai_output IS NULL OR (json_valid(ai_output) AND json_type(ai_output) = 'object')),
      error      TEXT,
      created_at TEXT NOT NULL,
      CHECK (
        (step = 'STATE_CHANGE' AND result IN ({_STATES}))
        OR (step = 'MATCH' AND result IN ({_sql_in(MATCH_METHODS + MATCH_FAILURE_RESULTS)}))
        OR (step NOT IN ('STATE_CHANGE', 'MATCH') AND result IN ({_sql_in(GENERAL_LOG_RESULTS)}))
      )
    ) STRICT
    """,
    # ----- indexes -----
    """
    CREATE UNIQUE INDEX IF NOT EXISTS ux_representatives_version_email
      ON representatives (response_version_id, email_normalized)
      WHERE email_normalized IS NOT NULL
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS ux_response_versions_source_email
      ON response_versions (source_email_id)
      WHERE source_email_id IS NOT NULL
    """,
    "CREATE INDEX IF NOT EXISTS ix_emails_matched_org ON emails (matched_organization_id)",
    "CREATE INDEX IF NOT EXISTS ix_processing_logs_email ON processing_logs (email_id)",
    # ----- organizations -----
    """
    CREATE TRIGGER IF NOT EXISTS trg_organizations_no_update
    BEFORE UPDATE ON organizations
    BEGIN SELECT RAISE(ABORT, 'organizations are immutable'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_organizations_no_delete
    BEFORE DELETE ON organizations
    BEGIN SELECT RAISE(ABORT, 'organizations cannot be deleted'); END
    """,
    # ----- emails -----
    """
    CREATE TRIGGER IF NOT EXISTS trg_emails_duplicate_reference
    BEFORE INSERT ON emails
    WHEN NEW.duplicate_of_email_id IS NOT NULL
    BEGIN
      SELECT RAISE(ABORT, 'an email cannot be a duplicate of itself')
      WHERE NEW.id IS NOT NULL AND NEW.id = NEW.duplicate_of_email_id;
      SELECT RAISE(ABORT, 'duplicate_of_email_id must reference an existing canonical email with the same content_fingerprint')
      WHERE NOT EXISTS (
        SELECT 1 FROM emails o
        WHERE o.id = NEW.duplicate_of_email_id
          AND o.content_fingerprint = NEW.content_fingerprint
          AND o.duplicate_of_email_id IS NULL);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_emails_no_match_on_insert
    BEFORE INSERT ON emails
    WHEN NEW.matched_organization_id IS NOT NULL OR NEW.match_method IS NOT NULL
    BEGIN SELECT RAISE(ABORT, 'organization match must be assigned after insert'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_emails_immutable_content
    BEFORE UPDATE ON emails
    WHEN NEW.id IS NOT OLD.id
      OR NEW.source IS NOT OLD.source
      OR NEW.provider_message_id IS NOT OLD.provider_message_id
      OR NEW.rfc_message_id IS NOT OLD.rfc_message_id
      OR NEW.thread_id IS NOT OLD.thread_id
      OR NEW.sender_email_normalized IS NOT OLD.sender_email_normalized
      OR NEW.subject IS NOT OLD.subject
      OR NEW.body IS NOT OLD.body
      OR NEW.received_at IS NOT OLD.received_at
      OR NEW.content_fingerprint IS NOT OLD.content_fingerprint
      OR NEW.duplicate_of_email_id IS NOT OLD.duplicate_of_email_id
    BEGIN SELECT RAISE(ABORT, 'email content and metadata are immutable'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_emails_match_write_once
    BEFORE UPDATE OF matched_organization_id, match_method ON emails
    WHEN OLD.matched_organization_id IS NOT NULL
      AND (NEW.matched_organization_id IS NOT OLD.matched_organization_id
           OR NEW.match_method IS NOT OLD.match_method)
    BEGIN SELECT RAISE(ABORT, 'organization match is write-once'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_emails_duplicate_terminal
    BEFORE UPDATE ON emails
    WHEN OLD.duplicate_of_email_id IS NOT NULL
      AND (NEW.processing_state IS NOT OLD.processing_state
           OR NEW.matched_organization_id IS NOT OLD.matched_organization_id)
    BEGIN SELECT RAISE(ABORT, 'content duplicates are terminal'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_emails_no_delete
    BEFORE DELETE ON emails
    BEGIN SELECT RAISE(ABORT, 'emails cannot be deleted'); END
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS trg_emails_log_insert
    AFTER INSERT ON emails
    BEGIN
      INSERT INTO processing_logs (email_id, step, result, created_at)
      VALUES (NEW.id, 'STATE_CHANGE', NEW.processing_state, {_NOW});
    END
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS trg_emails_log_state_change
    AFTER UPDATE OF processing_state ON emails
    WHEN NEW.processing_state IS NOT OLD.processing_state
    BEGIN
      INSERT INTO processing_logs (email_id, step, result, created_at)
      VALUES (NEW.id, 'STATE_CHANGE', NEW.processing_state, {_NOW});
    END
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS trg_emails_log_match
    AFTER UPDATE OF matched_organization_id ON emails
    WHEN OLD.matched_organization_id IS NULL AND NEW.matched_organization_id IS NOT NULL
    BEGIN
      INSERT INTO processing_logs (email_id, step, result, created_at)
      VALUES (NEW.id, 'MATCH', NEW.match_method, {_NOW});
    END
    """,
    # ----- responses -----
    """
    CREATE TRIGGER IF NOT EXISTS trg_responses_no_delete
    BEFORE DELETE ON responses
    BEGIN SELECT RAISE(ABORT, 'responses cannot be deleted'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_responses_identity_immutable
    BEFORE UPDATE ON responses
    WHEN NEW.id IS NOT OLD.id OR NEW.organization_id IS NOT OLD.organization_id
    BEGIN SELECT RAISE(ABORT, 'response identity is immutable'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_responses_no_pointer_on_insert
    BEFORE INSERT ON responses
    WHEN NEW.current_version_id IS NOT NULL
    BEGIN SELECT RAISE(ABORT, 'current_version_id is set only after the version is created'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_responses_pointer
    BEFORE UPDATE OF current_version_id ON responses
    WHEN NEW.current_version_id IS NOT OLD.current_version_id
    BEGIN
      SELECT RAISE(ABORT, 'current_version_id cannot be cleared')
      WHERE NEW.current_version_id IS NULL;
      SELECT RAISE(ABORT, 'current version must belong to this response')
      WHERE (SELECT response_id FROM response_versions WHERE id = NEW.current_version_id) IS NOT NEW.id;
      SELECT RAISE(ABORT, 'current version must be the latest version of this response')
      WHERE (SELECT version_number FROM response_versions WHERE id = NEW.current_version_id)
            IS NOT (SELECT MAX(version_number) FROM response_versions WHERE response_id = NEW.id);
    END
    """,
    f"""
    CREATE TRIGGER IF NOT EXISTS trg_responses_review_state
    BEFORE UPDATE OF review_reasons, needs_manual_review, current_version_id ON responses
    BEGIN
      SELECT RAISE(ABORT, 'unknown review reason')
      WHERE EXISTS (SELECT 1 FROM json_each(NEW.review_reasons) WHERE value NOT IN ({_REASONS}));
      SELECT RAISE(ABORT, 'organization review state must include the current version review reasons')
      WHERE NEW.current_version_id IS NOT NULL AND EXISTS (
        SELECT 1 FROM response_versions v, json_each(v.review_reasons) r
        WHERE v.id = NEW.current_version_id
          AND r.value NOT IN (SELECT value FROM json_each(NEW.review_reasons)));
    END
    """,
    # ----- response_versions -----
    f"""
    CREATE TRIGGER IF NOT EXISTS trg_versions_insert_rules
    BEFORE INSERT ON response_versions
    BEGIN
      SELECT RAISE(ABORT, 'version numbers must be sequential')
      WHERE NEW.version_number IS NOT (
        SELECT COALESCE(MAX(version_number), 0) + 1 FROM response_versions
        WHERE response_id = NEW.response_id);
      SELECT RAISE(ABORT, 'previous version must be current before a new version is created')
      WHERE NEW.version_number > 1 AND (
        SELECT current_version_id FROM responses WHERE id = NEW.response_id)
        IS NOT (SELECT id FROM response_versions
                WHERE response_id = NEW.response_id AND version_number = NEW.version_number - 1);
      SELECT RAISE(ABORT, 'unknown review reason')
      WHERE EXISTS (SELECT 1 FROM json_each(NEW.review_reasons) WHERE value NOT IN ({_REASONS}));
      SELECT RAISE(ABORT, 'source email must be matched to this organization and must not be a duplicate')
      WHERE NEW.source_email_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM emails e JOIN responses r ON r.id = NEW.response_id
        WHERE e.id = NEW.source_email_id
          AND e.matched_organization_id = r.organization_id
          AND e.duplicate_of_email_id IS NULL);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_versions_no_update
    BEFORE UPDATE ON response_versions
    BEGIN SELECT RAISE(ABORT, 'response versions are immutable'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_versions_no_delete
    BEFORE DELETE ON response_versions
    BEGIN SELECT RAISE(ABORT, 'response versions cannot be deleted'); END
    """,
    # ----- representatives -----
    """
    CREATE TRIGGER IF NOT EXISTS trg_representatives_open_version_only
    BEFORE INSERT ON representatives
    BEGIN
      SELECT RAISE(ABORT, 'representatives can only be added to a version that is still being created')
      WHERE EXISTS (
        SELECT 1 FROM response_versions v JOIN responses r ON r.id = v.response_id
        WHERE v.id = NEW.response_version_id
          AND (r.current_version_id = v.id
               OR EXISTS (SELECT 1 FROM response_versions later
                          WHERE later.response_id = v.response_id
                            AND later.version_number > v.version_number)));
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_representatives_no_update
    BEFORE UPDATE ON representatives
    BEGIN SELECT RAISE(ABORT, 'representatives are immutable'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_representatives_no_delete
    BEFORE DELETE ON representatives
    BEGIN SELECT RAISE(ABORT, 'representatives cannot be deleted'); END
    """,
    # ----- processing_logs -----
    """
    CREATE TRIGGER IF NOT EXISTS trg_logs_no_update
    BEFORE UPDATE ON processing_logs
    BEGIN SELECT RAISE(ABORT, 'processing logs are immutable'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_logs_no_delete
    BEFORE DELETE ON processing_logs
    BEGIN SELECT RAISE(ABORT, 'processing logs cannot be deleted'); END
    """,
)

# Schema version 2 (Phase 7, P7-8): one additive, append-only table that records
# "email E was applied by manual version V". Nothing existing is altered.
SCHEMA_V2_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS manual_resolutions (
      id                  INTEGER PRIMARY KEY,
      email_id            INTEGER NOT NULL UNIQUE REFERENCES emails(id),
      response_version_id INTEGER NOT NULL REFERENCES response_versions(id),
      created_at          TEXT NOT NULL
    ) STRICT
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_resolutions_insert_rules
    BEFORE INSERT ON manual_resolutions
    BEGIN
      SELECT RAISE(ABORT, 'a resolution must reference a manual response version')
      WHERE (SELECT source FROM response_versions WHERE id = NEW.response_version_id) IS NOT 'manual';
      SELECT RAISE(ABORT, 'the resolved email must be in NEEDS_REVIEW, not a duplicate, and matched to the version organization')
      WHERE NOT EXISTS (
        SELECT 1 FROM emails e
        JOIN response_versions v ON v.id = NEW.response_version_id
        JOIN responses r ON r.id = v.response_id
        WHERE e.id = NEW.email_id
          AND e.processing_state = 'NEEDS_REVIEW'
          AND e.duplicate_of_email_id IS NULL
          AND e.matched_organization_id = r.organization_id);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_resolutions_no_update
    BEFORE UPDATE ON manual_resolutions
    BEGIN SELECT RAISE(ABORT, 'manual resolutions are immutable'); END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_resolutions_no_delete
    BEFORE DELETE ON manual_resolutions
    BEGIN SELECT RAISE(ABORT, 'manual resolutions cannot be deleted'); END
    """,
)

EXPECTED_TABLES = (
    "organizations", "emails", "responses", "response_versions",
    "representatives", "processing_logs", "manual_resolutions",
)


# ---------------------------------------------------------------------------
# Connections, transactions, initialization
# ---------------------------------------------------------------------------

def resolve_db_path(db_path: str | Path | None = None) -> Path:
    """Return the database path; relative paths resolve against the project root."""
    raw = db_path if db_path is not None else load_settings().database_path
    path = Path(raw)
    return path if path.is_absolute() else PROJECT_ROOT / path


def connect(db_path: str | Path | None = None, *, any_thread: bool = False) -> sqlite3.Connection:
    """Open a connection with foreign keys enforced and a 5-second busy timeout.

    The connection runs in autocommit mode; writes are grouped with
    :func:`transaction`. ``any_thread=True`` allows use from a thread other than
    the one that opened it. Only for a connection that is still used by one
    caller at a time (the API's per-request connection: FastAPI may open it and
    run the route in different worker threads).
    """
    path = resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None, timeout=BUSY_TIMEOUT_MS / 1000,
                           check_same_thread=not any_thread)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(f"PRAGMA busy_timeout = {int(BUSY_TIMEOUT_MS)}")
    if conn.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        conn.close()
        raise DatabaseError("SQLite foreign key enforcement could not be enabled")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Run the block in one write transaction; roll back on any error.

    If a transaction is already open, the block joins it and the outermost
    transaction decides whether everything is committed or rolled back.
    """
    if conn.in_transaction:
        yield conn
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


SUPPORTED_SCHEMA_VERSIONS = (0, 1, 2, SCHEMA_VERSION)


def init_db(conn: sqlite3.Connection) -> None:
    """Create the schema if needed. Safe to run repeatedly; never drops anything.

    Version 0 (new file) and version 1 (Phase 3-6 database) are upgraded to
    version 3 by additive table creation and a defaulted initial_status column.
    """
    if sqlite3.sqlite_version_info < (3, 37, 0):
        raise DatabaseError(f"SQLite >= 3.37 required (found {sqlite3.sqlite_version})")
    with transaction(conn):
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version not in SUPPORTED_SCHEMA_VERSIONS:
            raise SchemaVersionError(
                f"database schema version {version} is not supported (expected {SCHEMA_VERSION})")
        for statement in SCHEMA_STATEMENTS + SCHEMA_V2_STATEMENTS:
            conn.execute(statement)
        if "initial_status" not in {row[1] for row in conn.execute("PRAGMA table_info(organizations)")}:
            conn.execute("ALTER TABLE organizations ADD COLUMN initial_status TEXT NOT NULL DEFAULT 'WAITING' CHECK (initial_status = 'WAITING')")
        if version != SCHEMA_VERSION:
            conn.execute(f"PRAGMA user_version = {int(SCHEMA_VERSION)}")


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def utc_now() -> str:
    """Current UTC time in the same format the triggers use."""
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def normalize_email(value: str) -> str:
    return value.strip().lower()


def normalize_name(value: str) -> str:
    """Unicode NFC + casefold + collapsed whitespace (organization name comparison)."""
    folded = unicodedata.normalize("NFC", value).casefold()
    return " ".join(unicodedata.normalize("NFC", folded).split())


def _require_email(value: str, field: str) -> str:
    normalized = normalize_email(value)
    if not _EMAIL_RE.match(normalized):
        raise ValueError(f"{field} is not a valid email address")
    return normalized


def _require_choice(value: Any, allowed: Iterable[Any], field: str) -> Any:
    if value not in tuple(allowed):
        raise ValueError(f"{field} has an unsupported value: {value!r}")
    return value


def _require_tz_timestamp(value: str, field: str) -> str:
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an ISO 8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include timezone information")
    return value


def _dedupe(items: Iterable[str]) -> list[str]:
    seen: list[str] = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return seen


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


# ---------------------------------------------------------------------------
# Secret redaction (logs only)
# ---------------------------------------------------------------------------

_SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-~+/]{8,}=*"),
)
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(api[_-]?key|secret|token|password|passwd|authorization)(\s*[:=]\s*)([^\s,;]{4,})")
_SENSITIVE_KEYS = re.compile(r"(?i)^(api[_-]?key|secret|token|password|passwd|authorization|private[_-]?key)$")


def redact_text(text: str) -> str:
    """Replace secret-looking substrings with ``[REDACTED]``."""
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(REDACTED, text)
    return _SECRET_ASSIGNMENT.sub(lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}", text)


def redact_json_value(value: Any) -> Any:
    """Recursively redact string values (and values under sensitive keys)."""
    if isinstance(value, dict):
        return {
            key: (REDACTED if isinstance(key, str) and _SENSITIVE_KEYS.match(key) and value[key] is not None
                  else redact_json_value(value[key]))
            for key in value
        }
    if isinstance(value, list):
        return [redact_json_value(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


# ---------------------------------------------------------------------------
# Organizations
# ---------------------------------------------------------------------------

def import_organizations(conn: sqlite3.Connection,
                         csv_path: str | Path | None = None) -> dict[str, int]:
    """Idempotently import invited organizations from the approved CSV.

    Identical existing rows are counted as unchanged. Any conflict raises
    :class:`OrganizationImportError` and the whole import is rolled back.
    """
    path = Path(csv_path) if csv_path is not None else DEFAULT_ORGANIZATIONS_CSV
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return import_organizations_text(conn, handle.read())


def import_organizations_text(conn: sqlite3.Connection, csv_text: str) -> dict[str, int]:
    """Same rules as :func:`import_organizations`, for CSV text (e.g. an uploaded file).

    A leading UTF-8 BOM is ignored. All-or-nothing: any invalid row rejects the file.
    """
    if not isinstance(csv_text, str):
        raise OrganizationImportError("CSV must be text")
    reader = csv.DictReader(io.StringIO(csv_text.removeprefix("\ufeff"), newline=""))
    if tuple(reader.fieldnames or ()) != ORGANIZATION_CSV_HEADERS:
        raise OrganizationImportError(
            f"CSV headers must be exactly {list(ORGANIZATION_CSV_HEADERS)}, got {reader.fieldnames}")
    raw_rows = list(reader)
    if not raw_rows:
        raise OrganizationImportError("CSV has no organization rows")

    records = []
    seen_ids: set[str] = set()
    for line_no, raw in enumerate(raw_rows, start=2):
        if None in raw or any(raw.get(h) is None for h in ORGANIZATION_CSV_HEADERS):
            raise OrganizationImportError(f"line {line_no}: wrong number of fields")
        values = {h: raw[h].strip() for h in ORGANIZATION_CSV_HEADERS}
        empty = [h for h, v in values.items() if not v]
        if empty:
            raise OrganizationImportError(f"line {line_no}: empty fields {empty}")
        email = normalize_email(values["invited_contact_email"])
        if not _EMAIL_RE.match(email):
            raise OrganizationImportError(f"line {line_no}: invalid invited_contact_email")
        domain = values["email_domain"].lower()
        if email.split("@", 1)[1] != domain:
            raise OrganizationImportError(f"line {line_no}: email_domain does not match invited_contact_email")
        if values["organization_id"] in seen_ids:
            raise OrganizationImportError(f"line {line_no}: duplicate organization_id in CSV")
        seen_ids.add(values["organization_id"])
        records.append({
            "organization_id": values["organization_id"],
            "organization_name": values["organization_name"],
            "normalized_name": normalize_name(values["organization_name"]),
            "invited_contact_email": email,
            "email_domain": domain,
            "invitation_thread_id": values["invitation_thread_id"],
        })

    inserted = unchanged = 0
    with transaction(conn):
        for rec in records:
            existing = _row_to_dict(conn.execute(
                "SELECT * FROM organizations WHERE organization_id = ?",
                (rec["organization_id"],)).fetchone())
            if existing is not None:
                differing = [k for k in rec if existing[k] != rec[k]]
                if differing:
                    raise OrganizationImportError(
                        f"{rec['organization_id']}: conflicts with stored data in fields {differing}")
                unchanged += 1
                continue
            clash = conn.execute(
                "SELECT organization_id FROM organizations "
                "WHERE invited_contact_email = ? OR invitation_thread_id = ?",
                (rec["invited_contact_email"], rec["invitation_thread_id"])).fetchone()
            if clash is not None:
                raise OrganizationImportError(
                    f"{rec['organization_id']}: invited_contact_email or invitation_thread_id "
                    f"already belongs to {clash['organization_id']}")
            conn.execute(
                "INSERT INTO organizations (organization_id, organization_name, normalized_name, "
                "invited_contact_email, email_domain, invitation_thread_id) VALUES (?, ?, ?, ?, ?, ?)",
                (rec["organization_id"], rec["organization_name"], rec["normalized_name"],
                 rec["invited_contact_email"], rec["email_domain"], rec["invitation_thread_id"]))
            inserted += 1
    return {"inserted": inserted, "unchanged": unchanged}


def get_organization(conn: sqlite3.Connection, organization_id: str) -> dict[str, Any] | None:
    return _row_to_dict(conn.execute(
        "SELECT * FROM organizations WHERE organization_id = ?", (organization_id,)).fetchone())


def list_organizations(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM organizations ORDER BY organization_id").fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Emails
# ---------------------------------------------------------------------------

def insert_email(conn: sqlite3.Connection, *, source: str, provider_message_id: str,
                 rfc_message_id: str | None, thread_id: str | None, sender_email: str,
                 subject: str | None, body: str, received_at: str, content_fingerprint: str,
                 duplicate_of_email_id: int | None = None) -> int:
    """Store an email (content becomes immutable). Returns the new email id.

    The fingerprint and any duplicate reference are computed by the caller
    (Phase 5); the database verifies the reference is a canonical original
    with the same fingerprint. Duplicates are stored as DUPLICATE_CONTENT.
    """
    _require_choice(source, EMAIL_SOURCES, "source")
    if not provider_message_id:
        raise ValueError("provider_message_id is required")
    sender = _require_email(sender_email, "sender_email")
    _require_tz_timestamp(received_at, "received_at")
    state = "DUPLICATE_CONTENT" if duplicate_of_email_id is not None else "RECEIVED"
    with transaction(conn):
        cursor = conn.execute(
            "INSERT INTO emails (source, provider_message_id, rfc_message_id, thread_id, "
            "sender_email_normalized, subject, body, received_at, content_fingerprint, "
            "duplicate_of_email_id, processing_state) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (source, provider_message_id, rfc_message_id, thread_id, sender, subject, body,
             received_at, content_fingerprint, duplicate_of_email_id, state))
        return int(cursor.lastrowid)


def get_email(conn: sqlite3.Connection, email_id: int) -> dict[str, Any] | None:
    return _row_to_dict(conn.execute("SELECT * FROM emails WHERE id = ?", (email_id,)).fetchone())


def list_emails(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """List stored emails without their bodies or content fingerprints."""
    rows = conn.execute(
        "SELECT id AS email_id, source, provider_message_id, rfc_message_id, thread_id, "
        "sender_email_normalized AS sender_email, subject, received_at, duplicate_of_email_id, "
        "matched_organization_id, match_method, processing_state "
        "FROM emails ORDER BY julianday(received_at), id"
    ).fetchall()
    return [dict(row) for row in rows]


def _text_matches(query: str | None, *values: Any) -> bool:
    """Case-insensitive substring search (Unicode casefold, collapsed whitespace)."""
    if query is None:
        return True
    needle = normalize_name(query)
    return any(value is not None and needle in normalize_name(str(value)) for value in values)


def search_emails(conn: sqlite3.Connection, *, query: str | None = None,
                  processing_state: str | None = None, matched: bool | None = None,
                  review_reason: str | None = None) -> list[dict[str, Any]]:
    """Filter stored emails (P7.2, #36). Same fields and order as :func:`list_emails`.

    ``query`` matches sender, subject or provider message ID. ``review_reason``
    matches the current reasons of emails waiting in ``NEEDS_REVIEW``.
    Bodies and fingerprints are never returned.
    """
    if processing_state is not None:
        _require_choice(processing_state, PROCESSING_STATES, "processing_state")
    if review_reason is not None:
        _require_choice(review_reason, REVIEW_REASONS, "review_reason")
    conditions, params = [], []
    if processing_state is not None:
        conditions.append("processing_state = ?")
        params.append(processing_state)
    if matched is not None:
        conditions.append("matched_organization_id IS NOT NULL" if matched
                          else "matched_organization_id IS NULL")
    if review_reason is not None:
        conditions.append("processing_state = 'NEEDS_REVIEW'")
    where = f"WHERE {' AND '.join(conditions)} " if conditions else ""
    rows = conn.execute(
        "SELECT id AS email_id, source, provider_message_id, rfc_message_id, thread_id, "
        "sender_email_normalized AS sender_email, subject, received_at, duplicate_of_email_id, "
        "matched_organization_id, match_method, processing_state "
        f"FROM emails {where}ORDER BY julianday(received_at), id", params).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        if not _text_matches(query, item["sender_email"], item["subject"],
                             item["provider_message_id"]):
            continue
        if review_reason is not None and review_reason not in get_pending_email_review_reasons(
                conn, item["email_id"]):
            continue
        items.append(item)
    return items


def get_email_by_provider_id(conn: sqlite3.Connection, source: str,
                             provider_message_id: str) -> dict[str, Any] | None:
    return _row_to_dict(conn.execute(
        "SELECT * FROM emails WHERE source = ? AND provider_message_id = ?",
        (source, provider_message_id)).fetchone())


def get_canonical_email_by_fingerprint(conn: sqlite3.Connection, fingerprint: str) -> dict[str, Any] | None:
    """Find the earliest stored canonical email; never return a duplicate."""
    return _row_to_dict(conn.execute(
        "SELECT * FROM emails WHERE content_fingerprint = ? AND duplicate_of_email_id IS NULL "
        "ORDER BY id LIMIT 1", (fingerprint,)).fetchone())


def assign_email_match(conn: sqlite3.Connection, email_id: int, organization_id: str,
                       match_method: str) -> None:
    """Record the organization match once (NULL -> value). Logged automatically."""
    _require_choice(match_method, MATCH_METHODS, "match_method")
    with transaction(conn):
        cursor = conn.execute(
            "UPDATE emails SET matched_organization_id = ?, match_method = ? "
            "WHERE id = ? AND matched_organization_id IS NULL",
            (organization_id, match_method, email_id))
        if cursor.rowcount != 1:
            if get_email(conn, email_id) is None:
                raise ValueError(f"email {email_id} does not exist")
            raise ValueError(f"email {email_id} already has an organization match (write-once)")
        refresh_response_review_state(conn, organization_id)


def set_processing_state(conn: sqlite3.Connection, email_id: int, new_state: str) -> None:
    """Approved helper for processing_state changes (logged automatically)."""
    _require_choice(new_state, PROCESSING_STATES, "processing_state")
    with transaction(conn):
        cursor = conn.execute(
            "UPDATE emails SET processing_state = ? WHERE id = ?", (new_state, email_id))
        if cursor.rowcount != 1:
            raise ValueError(f"email {email_id} does not exist")
        org = conn.execute(
            "SELECT matched_organization_id FROM emails WHERE id = ?", (email_id,)).fetchone()[0]
        if org is not None:
            refresh_response_review_state(conn, org)


# ---------------------------------------------------------------------------
# Processing logs
# ---------------------------------------------------------------------------

def add_processing_log(conn: sqlite3.Connection, email_id: int, step: str, result: str,
                       ai_output: dict[str, Any] | str | None = None,
                       error: str | None = None) -> int:
    """Append a processing log entry. Secret-like text is redacted.

    STATE_CHANGE entries and successful MATCH entries are written by triggers
    and cannot be added here.
    """
    _require_choice(step, LOG_STEPS, "step")
    if step == "STATE_CHANGE":
        raise ValueError("STATE_CHANGE logs are written automatically")
    if step == "MATCH":
        _require_choice(result, MATCH_FAILURE_RESULTS, "MATCH result")
    else:
        _require_choice(result, GENERAL_LOG_RESULTS, "result")

    ai_json = None
    if ai_output is not None:
        parsed = json.loads(ai_output) if isinstance(ai_output, str) else ai_output
        if not isinstance(parsed, dict):
            raise ValueError("ai_output must be a JSON object")
        ai_json = _dumps(redact_json_value(parsed))
    error_text = redact_text(error)[:MAX_ERROR_LENGTH] if error is not None else None

    with transaction(conn):
        cursor = conn.execute(
            "INSERT INTO processing_logs (email_id, step, result, ai_output, error, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (email_id, step, result, ai_json, error_text, utc_now()))
        org = conn.execute(
            "SELECT matched_organization_id FROM emails WHERE id = ?", (email_id,)).fetchone()
        if org is not None and org[0] is not None:
            refresh_response_review_state(conn, org[0])
        return int(cursor.lastrowid)


def get_processing_logs(conn: sqlite3.Connection, email_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM processing_logs WHERE email_id = ? ORDER BY id", (email_id,)).fetchall()
    logs = []
    for row in rows:
        entry = dict(row)
        entry["ai_output"] = json.loads(entry["ai_output"]) if entry["ai_output"] else None
        logs.append(entry)
    return logs


def review_entered_at(conn: sqlite3.Connection, email_id: int) -> str | None:
    """Time of the email's latest STATE_CHANGE -> NEEDS_REVIEW log (None if never)."""
    row = conn.execute(
        "SELECT created_at FROM processing_logs WHERE email_id = ? AND step = 'STATE_CHANGE' "
        "AND result = 'NEEDS_REVIEW' ORDER BY id DESC LIMIT 1", (email_id,)).fetchone()
    return row[0] if row is not None else None


# ---------------------------------------------------------------------------
# Manual resolutions (schema v2, Phase 7)
# ---------------------------------------------------------------------------

def add_manual_resolution(conn: sqlite3.Connection, email_id: int, response_version_id: int) -> int:
    """Record that ``email_id`` was applied by manual version ``response_version_id``.

    Append-only and once per email (``email_id UNIQUE``). The insert trigger
    checks the version is manual and belongs to the email's matched
    organization, and that the email is still in NEEDS_REVIEW.
    """
    with transaction(conn):
        cursor = conn.execute(
            "INSERT INTO manual_resolutions (email_id, response_version_id, created_at) "
            "VALUES (?, ?, ?)", (email_id, response_version_id, utc_now()))
        return int(cursor.lastrowid)


def get_manual_resolution(conn: sqlite3.Connection, email_id: int) -> dict[str, Any] | None:
    return _row_to_dict(conn.execute(
        "SELECT * FROM manual_resolutions WHERE email_id = ?", (email_id,)).fetchone())


def get_response_version(conn: sqlite3.Connection, version_id: int) -> dict[str, Any] | None:
    """One response version with its organization ID (None if unknown)."""
    return _row_to_dict(conn.execute(
        "SELECT v.*, r.organization_id, r.current_version_id FROM response_versions v "
        "JOIN responses r ON r.id = v.response_id WHERE v.id = ?", (version_id,)).fetchone())


# ---------------------------------------------------------------------------
# Responses and versions
# ---------------------------------------------------------------------------

def get_pending_email_review_reasons(conn: sqlite3.Connection, email_id: int) -> list[str]:
    """Return current review reasons for one email waiting in NEEDS_REVIEW."""
    email = conn.execute(
        "SELECT processing_state FROM emails WHERE id = ?", (email_id,)).fetchone()
    if email is None or email["processing_state"] != "NEEDS_REVIEW":
        return []

    placeholders = ", ".join("?" for _ in REVIEW_REASONS)
    match_failure_placeholders = ", ".join("?" for _ in MATCH_FAILURE_RESULTS)
    rows = conn.execute(
        f"SELECT result FROM processing_logs "
        f"WHERE email_id = ? AND step <> 'STATE_CHANGE' "
        f"AND (step <> 'MATCH' OR result IN ({match_failure_placeholders})) "
        f"AND result IN ({placeholders}) "
        f"AND id > (SELECT COALESCE(MAX(id), 0) FROM processing_logs "
        f"          WHERE email_id = ? AND step = 'STATE_CHANGE' AND result <> 'NEEDS_REVIEW') "
        f"ORDER BY id",
        (email_id, *MATCH_FAILURE_RESULTS, *REVIEW_REASONS, email_id)).fetchall()
    return _dedupe(row["result"] for row in rows)


def _pending_email_review_reasons(conn: sqlite3.Connection, organization_id: str) -> list[str]:
    """Review reasons of this organization's emails still waiting in NEEDS_REVIEW.

    Only reasons logged since the email last left the NEEDS_REVIEW state count.
    """
    emails = conn.execute(
        "SELECT id FROM emails WHERE matched_organization_id = ? AND processing_state = 'NEEDS_REVIEW' "
        "ORDER BY julianday(received_at), id", (organization_id,)).fetchall()
    reasons: list[str] = []
    for (email_id,) in emails:
        reasons.extend(get_pending_email_review_reasons(conn, email_id))
    return reasons


def _compute_review_reasons(conn: sqlite3.Connection, organization_id: str,
                            version_id: int | None) -> list[str]:
    version_reasons: list[str] = []
    if version_id is not None:
        row = conn.execute(
            "SELECT review_reasons FROM response_versions WHERE id = ?", (version_id,)).fetchone()
        version_reasons = json.loads(row[0])
    return _dedupe(version_reasons + _pending_email_review_reasons(conn, organization_id))


def refresh_response_review_state(conn: sqlite3.Connection, organization_id: str) -> None:
    """Recompute the organization-level review state from stored data.

    responses.review_reasons = current version's own reasons
                              + reasons of the organization's emails still in NEEDS_REVIEW.
    Organizations without a response row are left unchanged.
    """
    with transaction(conn):
        response = conn.execute(
            "SELECT id, current_version_id, needs_manual_review, review_reasons "
            "FROM responses WHERE organization_id = ?", (organization_id,)).fetchone()
        if response is None:
            return
        reasons = _compute_review_reasons(conn, organization_id, response["current_version_id"])
        flag = 1 if reasons else 0
        if reasons != json.loads(response["review_reasons"]) or flag != response["needs_manual_review"]:
            conn.execute(
                "UPDATE responses SET needs_manual_review = ?, review_reasons = ?, updated_at = ? "
                "WHERE id = ?", (flag, _dumps(reasons), utc_now(), response["id"]))


def _prepare_representative(rep: dict[str, Any]) -> tuple[Any, ...]:
    allowed = {"first_name", "last_name", "position", "email", "missing_fields"}
    unknown = set(rep) - allowed
    if unknown:
        raise ValueError(f"unknown representative fields: {sorted(unknown)}")
    email = rep.get("email")
    email_normalized = _require_email(email, "representative email") if email is not None else None
    missing = list(rep.get("missing_fields", []))
    for field in missing:
        _require_choice(field, REPRESENTATIVE_REQUIRED_FIELDS, "representative missing_fields")
    return (rep.get("first_name"), rep.get("last_name"), rep.get("position"),
            email_normalized, _dumps(missing))


def create_response_version(conn: sqlite3.Connection, *, organization_id: str, status: str,
                            source: str, response_type: str | None = None,
                            source_email_id: int | None = None,
                            attending_count_stated: int | None = None,
                            rejection_reason: str | None = None,
                            contact_details: dict[str, Any] | None = None,
                            evidence: list[Any] | None = None,
                            missing_fields: list[str] | None = None,
                            review_reasons: list[str] | None = None,
                            representatives: list[dict[str, Any]] | None = None) -> int:
    """Append a new response version and make it current (one transaction).

    ``status`` is the organization's *effective* status after applying the
    email (e.g. CONFIRMED carried forward for ADDITIONAL_INFO), not the raw AI
    status. Whether a version should be created is decided by the caller
    (Phase 5); this function only stores it. Returns the new version id.
    """
    _require_choice(status, RESPONSE_STATUSES, "status")
    _require_choice(source, VERSION_SOURCES, "source")
    if source == "ai":
        _require_choice(response_type, VERSION_RESPONSE_TYPES, "response_type")
        if source_email_id is None:
            raise ValueError("AI versions require source_email_id")
    elif response_type is not None:
        raise ValueError("manual versions must not have a response_type")
    reasons = _dedupe(review_reasons or [])
    for reason in reasons:
        _require_choice(reason, REVIEW_REASONS, "review reason")
    details = dict(contact_details) if contact_details is not None else {k: None for k in CONTACT_DETAIL_KEYS}
    if set(details) != set(CONTACT_DETAIL_KEYS):
        raise ValueError(f"contact_details must have exactly the keys {list(CONTACT_DETAIL_KEYS)}")
    rep_rows = [_prepare_representative(rep) for rep in (representatives or [])]

    with transaction(conn):
        response = conn.execute(
            "SELECT id FROM responses WHERE organization_id = ?", (organization_id,)).fetchone()
        if response is None:
            response_id = int(conn.execute(
                "INSERT INTO responses (organization_id, needs_manual_review, review_reasons, updated_at) "
                "VALUES (?, 0, '[]', ?)", (organization_id, utc_now())).lastrowid)
        else:
            response_id = int(response["id"])
        next_number = conn.execute(
            "SELECT COALESCE(MAX(version_number), 0) + 1 FROM response_versions WHERE response_id = ?",
            (response_id,)).fetchone()[0]
        version_id = int(conn.execute(
            "INSERT INTO response_versions (response_id, version_number, response_type, status, "
            "attending_count_stated, rejection_reason, contact_details, evidence, missing_fields, "
            "needs_manual_review, review_reasons, source, source_email_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (response_id, next_number, response_type, status, attending_count_stated,
             rejection_reason, _dumps(details), _dumps(list(evidence or [])),
             _dumps(list(missing_fields or [])), 1 if reasons else 0, _dumps(reasons),
             source, source_email_id, utc_now())).lastrowid)
        for order_index, rep_row in enumerate(rep_rows, start=1):
            conn.execute(
                "INSERT INTO representatives (response_version_id, order_index, first_name, "
                "last_name, position, email_normalized, missing_fields) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (version_id, order_index, *rep_row))
        merged = _compute_review_reasons(conn, organization_id, version_id)
        conn.execute(
            "UPDATE responses SET current_version_id = ?, needs_manual_review = ?, "
            "review_reasons = ?, updated_at = ? WHERE id = ?",
            (version_id, 1 if merged else 0, _dumps(merged), utc_now(), response_id))
        return version_id


def _representatives(conn: sqlite3.Connection, version_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT first_name, last_name, position, email_normalized, missing_fields "
        "FROM representatives WHERE response_version_id = ? ORDER BY order_index",
        (version_id,)).fetchall()
    return [{"first_name": r["first_name"], "last_name": r["last_name"], "position": r["position"],
             "email": r["email_normalized"], "missing_fields": json.loads(r["missing_fields"])}
            for r in rows]


def _version_dict(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    source_pid = None
    if row["source_email_id"] is not None:
        source_pid = conn.execute(
            "SELECT provider_message_id FROM emails WHERE id = ?",
            (row["source_email_id"],)).fetchone()[0]
    return {
        "version_id": row["id"],
        "version_number": row["version_number"],
        "source": row["source"],
        "source_email_id": row["source_email_id"],
        "source_provider_message_id": source_pid,
        "response_type": row["response_type"],
        "status": row["status"],
        "attending_count_stated": row["attending_count_stated"],
        "rejection_reason": row["rejection_reason"],
        "contact_details": json.loads(row["contact_details"]),
        "evidence": json.loads(row["evidence"]),
        "missing_fields": json.loads(row["missing_fields"]),
        "needs_manual_review": bool(row["needs_manual_review"]),
        "review_reasons": json.loads(row["review_reasons"]),
        "created_at": row["created_at"],
        "representatives": _representatives(conn, row["id"]),
    }


def get_response_history(conn: sqlite3.Connection, organization_id: str) -> list[dict[str, Any]]:
    """All versions of an organization's response, oldest first, each with its own review state."""
    rows = conn.execute(
        "SELECT v.* FROM response_versions v JOIN responses r ON r.id = v.response_id "
        "WHERE r.organization_id = ? ORDER BY v.version_number", (organization_id,)).fetchall()
    return [_version_dict(conn, row) for row in rows]


_ID_CHUNK = 500   # stay well below SQLite's bound-parameter limit


def _chunks(values: list[Any]) -> Iterator[list[Any]]:
    for i in range(0, len(values), _ID_CHUNK):
        yield values[i:i + _ID_CHUNK]


def _current_responses(conn: sqlite3.Connection,
                       organization_ids: list[str] | None = None) -> list[dict[str, Any]]:
    """Build current responses with a fixed number of queries (not ~10 per organization).

    ``organization_ids=None`` means every organization with a current response.
    Result is ordered by organization ID; organizations without one are skipped.
    """
    base = ("SELECT r.*, o.invited_contact_email FROM responses r "
            "JOIN organizations o ON o.organization_id = r.organization_id "
            "WHERE r.current_version_id IS NOT NULL")
    if organization_ids is None:
        responses = conn.execute(base + " ORDER BY r.organization_id").fetchall()
    else:
        responses = []
        for chunk in _chunks(sorted(set(organization_ids))):
            responses += conn.execute(
                base + f" AND r.organization_id IN ({', '.join('?' for _ in chunk)})", chunk).fetchall()
        responses.sort(key=lambda row: row["organization_id"])
    if not responses:
        return []

    versions: dict[int, list[sqlite3.Row]] = {}
    for chunk in _chunks([row["id"] for row in responses]):
        for row in conn.execute(
                "SELECT v.*, e.provider_message_id AS source_pid, e.sender_email_normalized AS source_sender "
                "FROM response_versions v LEFT JOIN emails e ON e.id = v.source_email_id "
                f"WHERE v.response_id IN ({', '.join('?' for _ in chunk)}) "
                "ORDER BY v.response_id, v.version_number", chunk):
            versions.setdefault(row["response_id"], []).append(row)

    representatives: dict[int, list[dict[str, Any]]] = {}
    for chunk in _chunks([row["current_version_id"] for row in responses]):
        for r in conn.execute(
                "SELECT response_version_id, first_name, last_name, position, email_normalized, "
                "missing_fields FROM representatives "
                f"WHERE response_version_id IN ({', '.join('?' for _ in chunk)}) "
                "ORDER BY response_version_id, order_index", chunk):
            representatives.setdefault(r["response_version_id"], []).append(
                {"first_name": r["first_name"], "last_name": r["last_name"], "position": r["position"],
                 "email": r["email_normalized"], "missing_fields": json.loads(r["missing_fields"])})

    result = []
    for response in responses:
        history = versions.get(response["id"], [])
        current = next(v for v in history if v["id"] == response["current_version_id"])
        # Manual version: the sender of the latest AI version's email up to the current one.
        sender = current["source_sender"]
        if current["source_email_id"] is None:
            sender = next((v["source_sender"] for v in reversed(history)
                           if v["source_email_id"] is not None
                           and v["version_number"] <= current["version_number"]), None)
        result.append({
            "organization_id": response["organization_id"],
            "response_id": response["id"],
            "version_id": current["id"],
            "version_number": current["version_number"],
            "source": current["source"],
            "source_provider_message_id": current["source_pid"],
            "response_type": current["response_type"],
            "status": current["status"],
            "contact_email": response["invited_contact_email"],
            "response_sender_email": sender,
            "attending_count_stated": current["attending_count_stated"],
            "rejection_reason": current["rejection_reason"],
            "contact_details": json.loads(current["contact_details"]),
            "evidence": json.loads(current["evidence"]),
            "representatives": representatives.get(current["id"], []),
            "missing_fields": json.loads(current["missing_fields"]),
            "needs_manual_review": bool(response["needs_manual_review"]),
            "review_reasons": json.loads(response["review_reasons"]),
            "version_needs_manual_review": bool(current["needs_manual_review"]),
            "version_review_reasons": json.loads(current["review_reasons"]),
            "previous_versions": [
                {"version_number": v["version_number"], "status": v["status"],
                 "source_provider_message_id": v["source_pid"],
                 "needs_manual_review": bool(v["needs_manual_review"]),
                 "review_reasons": json.loads(v["review_reasons"])}
                for v in history if v["version_number"] < current["version_number"]
            ],
            "updated_at": response["updated_at"],
        })
    return result


def get_current_response(conn: sqlite3.Connection, organization_id: str) -> dict[str, Any] | None:
    """Current response of an organization, with its history summary.

    ``needs_manual_review`` / ``review_reasons`` are the organization-level
    (aggregated) state; ``version_needs_manual_review`` /
    ``version_review_reasons`` belong to the current version only.
    ``contact_email`` is the canonical invited contact address;
    ``response_sender_email`` is who actually sent the source email.
    """
    found = _current_responses(conn, [organization_id])
    return found[0] if found else None


def list_current_responses(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """List the current response for every organization that has one."""
    return _current_responses(conn)


def search_current_responses(conn: sqlite3.Connection, *, query: str | None = None,
                             status: str | None = None, needs_review: bool | None = None,
                             version_review: bool | None = None) -> list[dict[str, Any]]:
    """Filter current responses (P7.2, #36). Same shape and order as :func:`list_current_responses`.

    ``query`` matches the organization ID or name. ``needs_review`` filters on the
    organization-level (aggregated) flag; ``version_review`` filters on the current
    version's own reasons (review item Type A, PHASE_7 design §3).
    """
    if status is not None:
        _require_choice(status, RESPONSE_STATUSES, "status")
    conditions, params = ["r.current_version_id IS NOT NULL"], []
    if status is not None:
        conditions.append("v.status = ?")
        params.append(status)
    if needs_review is not None:
        conditions.append("r.needs_manual_review = ?")
        params.append(1 if needs_review else 0)
    if version_review is not None:
        conditions.append("v.needs_manual_review = ?")
        params.append(1 if version_review else 0)
    rows = conn.execute(
        "SELECT r.organization_id, o.organization_name FROM responses r "
        "JOIN organizations o ON o.organization_id = r.organization_id "
        "JOIN response_versions v ON v.id = r.current_version_id "
        f"WHERE {' AND '.join(conditions)} ORDER BY r.organization_id", params).fetchall()
    return _current_responses(conn, [row["organization_id"] for row in rows
                                     if _text_matches(query, row["organization_id"], row["organization_name"])])
