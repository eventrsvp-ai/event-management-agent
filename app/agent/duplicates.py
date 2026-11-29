"""P5.3 exact deduplication; no analyzer or response-version writes."""
from dataclasses import asdict, dataclass
import hashlib
import sqlite3
from app import db
from app.agent.contracts import IncomingEmail


def content_fingerprint(sender: str, subject: str | None, body: str) -> str:
    def norm(text):
        return text.replace("\r\n", "\n").replace("\r", "\n").strip()
    raw = "\n".join((db.normalize_email(sender), norm(subject or ""), norm(body)))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class IngestResult:
    email_id: int
    action: str
    duplicate_of_email_id: int | None = None

    @property
    def should_analyze(self) -> bool:
        return self.action == "RECEIVED"


def ingest_email(conn: sqlite3.Connection, email: IncomingEmail) -> IngestResult:
    # BEGIN IMMEDIATE protects lookup + insert against concurrent writers.
    with db.transaction(conn):
        existing = db.get_email_by_provider_id(conn, email.source, email.provider_message_id)
        if existing is not None:
            db.add_processing_log(conn, existing["id"], "INGEST", "DUPLICATE_MESSAGE_ID")
            return IngestResult(existing["id"], "DUPLICATE_MESSAGE_ID", existing["duplicate_of_email_id"])
        fingerprint = content_fingerprint(email.sender_email, email.subject, email.body)
        original = db.get_canonical_email_by_fingerprint(conn, fingerprint)
        original_id = original["id"] if original is not None else None
        email_id = db.insert_email(conn, **asdict(email), content_fingerprint=fingerprint,
                                   duplicate_of_email_id=original_id)
        db.add_processing_log(conn, email_id, "INGEST", "OK")
        action = "DUPLICATE_CONTENT" if original_id is not None else "RECEIVED"
        db.add_processing_log(conn, email_id, "DUPLICATE_CHECK", "DUPLICATE_CONTENT" if original_id is not None else "OK")
        return IngestResult(email_id, action, original_id)
