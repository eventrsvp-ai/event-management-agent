"""P5.4: processing state transitions approved in P5.1 (#8), extended in Phase 7 (#40).

Automated processing uses ``TRANSITIONS``. A reviewer's decision uses
``MANUAL_TRANSITIONS`` through ``manual=True`` (Phase 7 design §5, P7-1): an email
waiting in NEEDS_REVIEW may leave it only by an explicit human decision, and
``APPLIED`` additionally requires a stored manual resolution link.
"""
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

# Reviewer-only exits from NEEDS_REVIEW (Phase 7, approved P7-1).
MANUAL_TRANSITIONS = MappingProxyType({
    "NEEDS_REVIEW": frozenset({"NO_CHANGE", "APPLIED"}),
})


class InvalidTransitionError(ValueError):
    """An email does not exist or its requested transition is not permitted."""


def transition(conn: sqlite3.Connection, email_id: int, target: str, *, retry: bool = False,
               manual: bool = False) -> None:
    with db.transaction(conn):
        row = db.get_email(conn, email_id)
        if row is None:
            raise InvalidTransitionError("email does not exist")
        current = row["processing_state"]
        allowed = MANUAL_TRANSITIONS.get(current, frozenset()) if manual else TRANSITIONS[current]
        if not isinstance(target, str) or target not in allowed:
            raise InvalidTransitionError(f"illegal transition from {current}")
        if (current == "FAILED") != retry:
            raise InvalidTransitionError("FAILED to RECEIVED requires an explicit retry")
        if manual and target == "APPLIED" and db.get_manual_resolution(conn, email_id) is None:
            raise InvalidTransitionError("a manual APPLIED decision requires a resolution link")
        db.set_processing_state(conn, email_id, target)
