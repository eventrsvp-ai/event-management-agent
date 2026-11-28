"""Build analyzer context from one organization's current response."""

import sqlite3

from app import db
from app.analyzer import CurrentResponseContext, KnownRepresentative


def build_current_response_context(
    conn: sqlite3.Connection, organization_id: str
) -> CurrentResponseContext | None:
    """Return only the current representatives for an organization, if present."""
    response = db.get_current_response(conn, organization_id)
    if response is None:
        return None

    return CurrentResponseContext(
        representatives=tuple(
            KnownRepresentative(
                first_name=representative["first_name"],
                last_name=representative["last_name"],
                position=representative["position"],
                email=representative["email"],
            )
            for representative in response["representatives"]
        )
    )
