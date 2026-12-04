"""P7.3 (#37): CSV export of the participant table (Phase 7 design §11, P7-7).

One row per invited organization, including organizations without a response,
which are shown with the display label "Cavab gözlənilir" (not a status; the
four statuses are unchanged). Read-only: nothing is written to the database.

Cells are protected against spreadsheet formula injection: after skipping
leading whitespace and control characters (Unicode Zs, Cc, Cf), a cell whose
first meaningful character is ``=``, ``+``, ``-`` or ``@``, or a cell that starts
with a tab or carriage return, gets a leading ``'``. The file is UTF-8 with BOM
so Excel shows Azerbaijani letters correctly.
"""

from __future__ import annotations

import csv
import io
import sqlite3
import unicodedata
from typing import Any

from app import db
from app.sheets import FIELD_LABELS, REVIEW_REASON_LABELS, STATUS_LABELS

NO_RESPONSE_LABEL = "Cavab gözlənilir"
FORMULA_TRIGGERS = frozenset("=+-@")
_SKIPPED_CATEGORIES = frozenset({"Zs", "Cc", "Cf"})

HEADERS = (
    "Təşkilat ID", "Təşkilat", "Dəvət olunan e-poçt", "Status", "Bildirilən iştirakçı sayı",
    "İmtina səbəbi", "Əlaqə şəxsi", "Əlaqə şəxsi vəzifəsi", "Telefon", "Əlaqə e-poçtu",
    "Nümayəndə 1 ad", "Nümayəndə 1 soyad", "Nümayəndə 1 vəzifə", "Nümayəndə 1 e-poçt",
    "Nümayəndə 2 ad", "Nümayəndə 2 soyad", "Nümayəndə 2 vəzifə", "Nümayəndə 2 e-poçt",
    "Digər nümayəndələr", "Əl ilə yoxlama", "Yoxlama səbəbləri", "Çatışmayan sahələr",
    "Son məktub tarixi",
)


def safe_cell(value: Any) -> Any:
    """Return ``value`` with a leading ``'`` if a spreadsheet could read it as a formula."""
    if not isinstance(value, str) or not value:
        return value
    if value[0] in "\t\r":
        return "'" + value
    for char in value:
        if unicodedata.category(char) in _SKIPPED_CATEGORIES:
            continue
        return "'" + value if char in FORMULA_TRIGGERS else value
    return value


def _labels(codes: list[str], mapping: dict[str, str]) -> str:
    return ", ".join(mapping.get(code, code) for code in codes)


def _rep_name(rep: dict[str, Any]) -> str:
    name = " ".join(part for part in (rep.get("first_name"), rep.get("last_name")) if part)
    return f"{name} ({rep['position']})" if rep.get("position") else name


def _last_email_dates(conn: sqlite3.Connection) -> dict[str, str]:
    """Latest non-duplicate email per organization, in one query (not one per organization)."""
    rows = conn.execute(
        "SELECT matched_organization_id, received_at FROM ("
        "  SELECT matched_organization_id, received_at, ROW_NUMBER() OVER ("
        "    PARTITION BY matched_organization_id ORDER BY julianday(received_at) DESC, id DESC) AS rn"
        "  FROM emails WHERE matched_organization_id IS NOT NULL AND duplicate_of_email_id IS NULL"
        ") WHERE rn = 1").fetchall()
    return {row[0]: row[1] for row in rows}


def participant_rows(conn: sqlite3.Connection) -> list[list[Any]]:
    """Rows of the participant table in organization ID order (unprotected values)."""
    responses = {r["organization_id"]: r for r in db.list_current_responses(conn)}
    last_dates = _last_email_dates(conn)
    rows = []
    for org in db.list_organizations(conn):
        org_id = org["organization_id"]
        response = responses.get(org_id)
        row: list[Any] = [org_id, org["organization_name"], org["invited_contact_email"]]
        if response is None:
            # status label, then 15 empty data cells (count .. other representatives)
            row += [NO_RESPONSE_LABEL] + [""] * 15 + ["Xeyr", "", "", last_dates.get(org_id, "")]
            rows.append(row)
            continue
        details = response["contact_details"] or {}
        reps = response["representatives"]
        first_two = reps[:2] + [{}] * (2 - len(reps[:2]))
        row += [
            STATUS_LABELS.get(response["status"], response["status"]),
            response["attending_count_stated"] if response["attending_count_stated"] is not None else "",
            response["rejection_reason"] or "",
            details.get("name") or "", details.get("position") or "",
            details.get("phone") or "", details.get("email") or "",
        ]
        for rep in first_two:
            row += [rep.get("first_name") or "", rep.get("last_name") or "",
                    rep.get("position") or "", rep.get("email") or ""]
        row += [
            "; ".join(_rep_name(rep) for rep in reps[2:]),
            "Bəli" if response["needs_manual_review"] else "Xeyr",
            _labels(response["review_reasons"], REVIEW_REASON_LABELS),
            _labels(response["missing_fields"], FIELD_LABELS),
            last_dates.get(org_id, ""),
        ]
        rows.append(row)
    for row in rows:
        if len(row) != len(HEADERS):
            raise RuntimeError("export row does not match its header")
    return rows


def participants_csv(conn: sqlite3.Connection) -> str:
    """The participant table as CSV text with a UTF-8 BOM and protected cells."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(HEADERS)
    for row in participant_rows(conn):
        writer.writerow([safe_cell(value) for value in row])
    return "﻿" + buffer.getvalue()
