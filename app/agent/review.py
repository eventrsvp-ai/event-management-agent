"""Read-only review queue queries."""

import json
import sqlite3
from typing import Any

from app import db


def get_email_review_queue(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """List emails awaiting review, with their current reasons and match status."""
    rows = conn.execute(
        "SELECT id, source, provider_message_id, received_at, "
        "matched_organization_id, match_method "
        "FROM emails WHERE processing_state = 'NEEDS_REVIEW' "
        "ORDER BY julianday(received_at), id"
    ).fetchall()

    queue = []
    for row in rows:
        entry = dict(row)
        entry["email_id"] = entry.pop("id")
        entry["match_status"] = "matched" if entry["matched_organization_id"] else "unmatched"
        entry["review_reasons"] = db.get_pending_email_review_reasons(
            conn, entry["email_id"]
        )
        queue.append(entry)
    return queue


def get_failed_email_queue(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """List failed emails eligible for controlled reprocessing."""
    rows = conn.execute(
        "SELECT id AS email_id, source, provider_message_id, received_at, "
        "matched_organization_id, match_method "
        "FROM emails WHERE processing_state = 'FAILED' "
        "ORDER BY julianday(received_at), id"
    ).fetchall()
    return [dict(row) for row in rows]


def get_organization_review_queue(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """List review item Type A: organizations whose current version has its own reasons.

    Phase 7 design §3 (P7-9): an organization flagged only because of a pending
    email is not listed here; that email is listed once in the email queue.
    """
    rows = conn.execute(
        "SELECT r.organization_id, o.organization_name, "
        "r.review_reasons AS organization_review_reasons, "
        "v.version_number AS current_version_number, "
        "v.review_reasons AS version_review_reasons "
        "FROM responses r "
        "JOIN organizations o ON o.organization_id = r.organization_id "
        "JOIN response_versions v ON v.id = r.current_version_id "
        "WHERE v.needs_manual_review = 1 "
        "ORDER BY r.organization_id"
    ).fetchall()

    return [
        {
            "organization_id": row["organization_id"],
            "organization_name": row["organization_name"],
            "organization_review_reasons": json.loads(row["organization_review_reasons"]),
            "current_version_number": row["current_version_number"],
            "version_review_reasons": (
                json.loads(row["version_review_reasons"])
                if row["version_review_reasons"] is not None
                else []
            ),
        }
        for row in rows
    ]
