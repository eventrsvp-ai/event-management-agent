"""Provider-neutral incoming email contract (P5.2, REQUIREMENTS §6)."""
from dataclasses import dataclass
from unicodedata import category
from collections.abc import Mapping

from app import db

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
        if self.provider_message_id != self.provider_message_id.strip():
            raise IncomingEmailError("provider_message_id must not have outer whitespace")
        if any(category(char) == "Cc" for char in self.provider_message_id):
            raise IncomingEmailError("provider_message_id must not contain control characters")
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
        if self.thread_id is not None and not self.thread_id.strip():
            raise IncomingEmailError("thread_id must be non-empty or null")
        object.__setattr__(self, "sender_email", sender)

    @classmethod
    def from_mapping(cls, row):
        if not isinstance(row, Mapping):
            raise IncomingEmailError("email record must be an object")
        try:
            return cls(**row)
        except TypeError:
            raise IncomingEmailError("email record has missing or unexpected fields") from None


@dataclass(frozen=True)
class ProcessingResult:
    """Safe workflow result; never includes raw AI output or technical errors."""
    email_id: int
    final_state: str
    organization_id: str | None
    action: str
    review_reasons: tuple[str, ...] = ()
    match_method: str | None = None
    error_code: str | None = None
