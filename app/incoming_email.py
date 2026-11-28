"""Provider-neutral incoming email contract (P5.2, REQUIREMENTS §6)."""
from dataclasses import dataclass
import json
from pathlib import Path
from collections.abc import Mapping

from app import db

DEMO_PATH = Path(__file__).resolve().parents[1] / "data" / "demo" / "emails.json"


class IncomingEmailError(ValueError):
    """Invalid input or malformed demo dataset; messages omit email content."""


@dataclass(frozen=True)
class IncomingEmail:
    source: str
    provider_message_id: str
    sender_email: str
    received_at: str
    body: str
    rfc_message_id: str | None = None
    thread_id: str | None = None
    subject: str | None = None

    def __post_init__(self):
        if not isinstance(self.source, str) or self.source not in db.EMAIL_SOURCES:
            raise IncomingEmailError("source must be demo or gmail")
        if not isinstance(self.provider_message_id, str) or not self.provider_message_id.strip():
            raise IncomingEmailError("provider_message_id is required")
        if not isinstance(self.sender_email, str):
            raise IncomingEmailError("sender_email must be a string")
        if not isinstance(self.received_at, str):
            raise IncomingEmailError("received_at must be an ISO 8601 timestamp")
        try:
            sender = db._require_email(self.sender_email, "sender_email")
            db._require_tz_timestamp(self.received_at, "received_at")
        except ValueError as exc:
            raise IncomingEmailError(str(exc)) from None
        if not isinstance(self.body, str):
            raise IncomingEmailError("body must be a string")
        for name in ("subject", "rfc_message_id", "thread_id"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, str):
                raise IncomingEmailError(f"{name} must be a string or null")
        object.__setattr__(self, "sender_email", sender)

    @classmethod
    def from_mapping(cls, row):
        if not isinstance(row, Mapping):
            raise IncomingEmailError("email record must be an object")
        try:
            return cls(**row)
        except TypeError:
            raise IncomingEmailError("email record has missing or unexpected fields") from None


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise IncomingEmailError("duplicate JSON object key")
        result[key] = value
    return result


def load_demo_emails(path: str | Path = DEMO_PATH) -> list[IncomingEmail]:
    """Read only a demo email file. Optional metadata stays null, text is verbatim."""
    path = Path(path)
    if path.name != "emails.json":
        raise IncomingEmailError("demo loader requires emails.json")
    try:
        rows = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise IncomingEmailError("cannot read demo emails JSON") from None
    if not isinstance(rows, list):
        raise IncomingEmailError("demo emails must be a JSON array")
    result, seen = [], set()
    for index, row in enumerate(rows, 1):
        try:
            email = IncomingEmail.from_mapping(row)
            if email.source != "demo":
                raise IncomingEmailError("demo dataset requires source=demo")
            if email.provider_message_id in seen:
                raise IncomingEmailError("duplicate provider_message_id")
        except IncomingEmailError as exc:
            raise IncomingEmailError(f"demo record {index}: {exc}") from None
        seen.add(email.provider_message_id)
        result.append(email)
    return result
