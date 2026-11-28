"""P5.4 proposal: exact transition table requires P5.1 owner confirmation."""
from types import MappingProxyType
import sqlite3
from app import db

# No implicit self-transition or retry from a successful state.
TRANSITIONS = MappingProxyType({
    "RECEIVED": frozenset({"ANALYZED", "NEEDS_REVIEW", "FAILED"}),
    "ANALYZED": frozenset({"APPLIED", "NO_CHANGE", "NEEDS_REVIEW", "FAILED"}),
    "FAILED": frozenset({"RECEIVED"}),
    "APPLIED": frozenset(), "NO_CHANGE": frozenset(),
    "NEEDS_REVIEW": frozenset(), "DUPLICATE_CONTENT": frozenset(),
})


class InvalidTransitionError(ValueError):
    """An email does not exist or its requested transition is not permitted."""


def transition(conn: sqlite3.Connection, email_id: int, target: str, *, retry: bool = False) -> None:
    with db.transaction(conn):
        row = db.get_email(conn, email_id)
        if row is None:
            raise InvalidTransitionError("email does not exist")
        current = row["processing_state"]
        if not isinstance(target, str) or target not in TRANSITIONS[current]:
            raise InvalidTransitionError(f"illegal transition from {current}")
        if (current == "FAILED") != retry:
            raise InvalidTransitionError("FAILED to RECEIVED requires an explicit retry")
        db.set_processing_state(conn, email_id, target)
