"""P7.6 (#40): manual review decisions — approve, correct, manual match, resolve.

Business rules come from docs/PHASE_7_MANUAL_REVIEW_DESIGN.md (approved P7-1..P7-9).
Every decision runs in one short write transaction and only appends records:
a new manual response version, a write-once match, a resolution link, a log row
and a logged state change. Nothing that exists is edited or deleted. Review
flags are never written directly; ``db`` recomputes them after every change.

Errors are raised as :class:`ManualReviewError` with a stable code, an HTTP
status and an Azerbaijani message; any error rolls the whole decision back.
"""

from __future__ import annotations

import sqlite3
from copy import deepcopy
from typing import Any

from app import db
from app.agent.states import transition
from app.agent.updates import completeness

EDITABLE_STATUSES = ("CONFIRMED", "REJECTED", "PARTIAL")
# A human decided these; Approve clears them (P7-6).
JUDGMENT_REASONS = (
    "AMBIGUOUS_DECISION", "ORGANIZATION_UNCLEAR", "CONFLICTING_INFORMATION",
    "SENDER_RELATIONSHIP_UNCLEAR", "REFERS_TO_ATTACHMENT", "SUSPICIOUS_INSTRUCTIONS", "OTHER",
)
# Recomputed from the data with the Phase 5 completeness rules.
DATA_REASONS = ("MISSING_REQUIRED_FIELD", "MORE_THAN_TWO_REPRESENTATIVES")
RESOLVE_OUTCOMES = ("NO_CHANGE", "APPLIED")

MAX_TEXT_LENGTH = 500
MAX_REPRESENTATIVES = 10
REPRESENTATIVE_KEYS = ("first_name", "last_name", "position", "email")


class ManualReviewError(Exception):
    """A decision was refused. ``code`` is stable; ``message`` is Azerbaijani."""

    def __init__(self, code: str, message: str, status_code: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _not_found(code: str, message: str) -> ManualReviewError:
    return ManualReviewError(code, message, 404)


def _conflict(code: str, message: str) -> ManualReviewError:
    return ManualReviewError(code, message, 409)


def _invalid(message: str) -> ManualReviewError:
    return ManualReviewError("INVALID_DECISION", message, 422)


STALE = ("STALE_VERSION",
         "Cavab bu səhifə açılandan sonra dəyişib. Səhifəni yeniləyin və yenidən yoxlayın.")


# ---------------------------------------------------------------- shared checks

def _require_organization(conn: sqlite3.Connection, organization_id: str) -> None:
    if db.get_organization(conn, organization_id) is None:
        raise _not_found("ORGANIZATION_NOT_FOUND", "Təşkilat tapılmadı.")


def _current_response(conn: sqlite3.Connection, organization_id: str,
                       expected_version_id: int | None) -> dict[str, Any] | None:
    """Current response after the stale check; None only if the org has no response yet."""
    _require_organization(conn, organization_id)
    current = db.get_current_response(conn, organization_id)
    current_id = current["version_id"] if current is not None else None
    if expected_version_id != current_id:
        raise _conflict(*STALE)
    return current


def _require_email(conn: sqlite3.Connection, email_id: int) -> dict[str, Any]:
    email = db.get_email(conn, email_id)
    if email is None:
        raise _not_found("EMAIL_NOT_FOUND", "Məktub tapılmadı.")
    if email["duplicate_of_email_id"] is not None:
        raise _conflict("DUPLICATE_EMAIL", "Təkrar məktub üzrə qərar verilmir; əsas məktuba baxın.")
    return email


def _require_in_review(conn: sqlite3.Connection, email: dict[str, Any]) -> None:
    if db.get_manual_resolution(conn, email["id"]) is not None:
        raise _conflict("ALREADY_RESOLVED", "Bu məktub üzrə qərar artıq verilib.")
    if email["processing_state"] != "NEEDS_REVIEW":
        raise _conflict("NOT_IN_REVIEW", "Məktub əl ilə yoxlama gözləmir.")


def _save_manual_version(conn: sqlite3.Connection, organization_id: str,
                         state: dict[str, Any], evidence: list[Any]) -> int:
    """Store a manual version; missing fields and data reasons come from the data."""
    state = deepcopy(state)
    missing, reasons = completeness(state)
    return db.create_response_version(
        conn, organization_id=organization_id, status=state["status"], source="manual",
        attending_count_stated=state["attending_count_stated"],
        rejection_reason=state["rejection_reason"],
        contact_details=state["contact_details"], evidence=deepcopy(evidence),
        missing_fields=missing, review_reasons=reasons,
        representatives=state["representatives"])


def _state_of(current: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": current["status"],
        "attending_count_stated": current["attending_count_stated"],
        "rejection_reason": current["rejection_reason"],
        "contact_details": deepcopy(current["contact_details"]),
        "representatives": [{key: rep[key] for key in REPRESENTATIVE_KEYS}
                            for rep in current["representatives"]],
    }


# ---------------------------------------------------------------- 4.1 approve

def approve(conn: sqlite3.Connection, organization_id: str, *,
            expected_version_id: int) -> dict[str, Any]:
    """Accept the current data: new manual version, judgment reasons cleared (§4.1)."""
    with db.transaction(conn):
        _require_organization(conn, organization_id)
        if db.get_current_response(conn, organization_id) is None:
            raise _not_found("RESPONSE_NOT_FOUND", "Təşkilatın qeydə alınmış cavabı tapılmadı.")
        current = _current_response(conn, organization_id, expected_version_id)
        if current["status"] not in EDITABLE_STATUSES:
            raise _invalid("Status «Yoxlama tələb olunur» olduqda cavab təsdiqlənmir — "
                           "düzəliş edin.")
        state = _state_of(current)
        _, recomputed = completeness(deepcopy(state))
        if set(recomputed) == set(current["version_review_reasons"]):
            raise _invalid("Təsdiq heç nəyi dəyişmir: qalan səbəblər məlumatın özündən gəlir. "
                           "Onları aradan qaldırmaq üçün düzəliş edin.")
        _save_manual_version(conn, organization_id, state, current["evidence"])
        return db.get_current_response(conn, organization_id)


# ---------------------------------------------------------------- 4.2 correct

def _clean_text(value: Any, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise _invalid(f"«{field}» mətn olmalıdır.")
    text = value.strip()
    if len(text) > MAX_TEXT_LENGTH:
        raise _invalid(f"«{field}» {MAX_TEXT_LENGTH} simvoldan uzun ola bilməz.")
    return text or None


def _clean_email(value: Any, field: str) -> str | None:
    text = _clean_text(value, field)
    if text is None:
        return None
    try:
        return db._require_email(text, field)
    except ValueError:
        raise _invalid(f"«{field}» düzgün e-poçt ünvanı deyil.") from None


def validate_correction(data: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize a correction with the Phase 5 rules (ARCHITECTURE §5.4, D9)."""
    status = data.get("status")
    if status not in EDITABLE_STATUSES:
        raise _invalid("Status yalnız təsdiq, imtina və ya qismən təsdiq ola bilər.")
    count = data.get("attending_count_stated")
    if count is not None and (isinstance(count, bool) or not isinstance(count, int) or count < 0):
        raise _invalid("İştirakçı sayı mənfi olmayan tam ədəd olmalıdır.")

    raw_contacts = data.get("contact_details") or {}
    if not isinstance(raw_contacts, dict) or set(raw_contacts) - set(db.CONTACT_DETAIL_KEYS):
        raise _invalid("Əlaqə məlumatlarında naməlum sahə var.")
    contacts = {key: _clean_text(raw_contacts.get(key), key) for key in db.CONTACT_DETAIL_KEYS}
    contacts["email"] = _clean_email(raw_contacts.get("email"), "Əlaqə e-poçtu")

    raw_reps = data.get("representatives") or []
    if not isinstance(raw_reps, list) or len(raw_reps) > MAX_REPRESENTATIVES:
        raise _invalid(f"Nümayəndələr siyahısı ən çox {MAX_REPRESENTATIVES} nəfər ola bilər.")
    representatives = []
    for rep in raw_reps:
        if not isinstance(rep, dict) or set(rep) - set(REPRESENTATIVE_KEYS):
            raise _invalid("Nümayəndə məlumatında naməlum sahə var.")
        cleaned = {key: _clean_text(rep.get(key), key) for key in REPRESENTATIVE_KEYS[:3]}
        cleaned["email"] = _clean_email(rep.get("email"), "Nümayəndənin e-poçtu")
        if all(value is None for value in cleaned.values()):
            continue  # an empty row is not a representative
        representatives.append(cleaned)
    emails = [rep["email"] for rep in representatives if rep["email"]]
    if len(emails) != len(set(emails)):
        raise _invalid("Eyni e-poçt ünvanı iki nümayəndədə ola bilməz.")

    rejection_reason = _clean_text(data.get("rejection_reason"), "İmtina səbəbi")
    if rejection_reason is not None and status != "REJECTED":
        raise _invalid("İmtina səbəbi yalnız imtina statusu ilə yazıla bilər.")
    if status == "REJECTED" and representatives:
        raise _invalid("İmtina statusunda nümayəndə ola bilməz.")
    if status == "PARTIAL" and (len(representatives) > 1 or count not in (None, 1)):
        raise _invalid("Qismən təsdiqdə ən çox bir nümayəndə və iştirakçı sayı 1 ola bilər.")
    if status == "CONFIRMED" and count == 1:
        raise _invalid("İştirakçı sayı 1-dirsə, status «Qismən təsdiqləndi» olmalıdır.")
    return {"status": status, "attending_count_stated": count,
            "rejection_reason": rejection_reason, "contact_details": contacts,
            "representatives": representatives}


def correct(conn: sqlite3.Connection, organization_id: str, *,
            expected_version_id: int | None, data: dict[str, Any]) -> dict[str, Any]:
    """Save validated data as a new manual version (§4.2).

    ``expected_version_id`` must be the current version; ``None`` is accepted only
    while the organization has no response yet (first response entered by hand,
    e.g. after a manual match). Evidence of the replaced version is kept.
    """
    state = validate_correction(data)
    with db.transaction(conn):
        current = _current_response(conn, organization_id, expected_version_id)
        evidence = current["evidence"] if current is not None else []
        _save_manual_version(conn, organization_id, state, evidence)
        return db.get_current_response(conn, organization_id)


# ---------------------------------------------------------------- 4.3 manual match

def manual_match(conn: sqlite3.Connection, email_id: int, organization_id: str) -> dict[str, Any]:
    """Link an unmatched email in review to an existing invited organization (§4.3)."""
    with db.transaction(conn):
        email = _require_email(conn, email_id)
        if email["matched_organization_id"] is not None:
            raise _conflict("ALREADY_MATCHED", "Məktub artıq təşkilata bağlanıb.")
        if email["processing_state"] != "NEEDS_REVIEW":
            raise _conflict("NOT_IN_REVIEW", "Məktub əl ilə yoxlama gözləmir.")
        _require_organization(conn, organization_id)
        db.assign_email_match(conn, email_id, organization_id, "MANUAL")
        return db.get_email(conn, email_id)


# ---------------------------------------------------------------- 4.4 resolve

def resolve_email(conn: sqlite3.Connection, email_id: int, outcome: str, *,
                  manual_version_id: int | None = None) -> dict[str, Any]:
    """Close a pending email as NO_CHANGE, or as APPLIED by a named manual version (§4.4)."""
    if outcome not in RESOLVE_OUTCOMES:
        raise _invalid("Nəticə yalnız «dəyişiklik yoxdur» və ya «tətbiq edildi» ola bilər.")
    with db.transaction(conn):
        email = _require_email(conn, email_id)
        _require_in_review(conn, email)
        if outcome == "NO_CHANGE":
            if manual_version_id is not None:
                raise _invalid("«Dəyişiklik yoxdur» qərarında versiya göstərilmir.")
        else:
            _check_applied_link(conn, email, manual_version_id)
            db.add_manual_resolution(conn, email_id, manual_version_id)
        transition(conn, email_id, outcome, manual=True)
        db.add_processing_log(conn, email_id, "REVIEW", "OK")
        return db.get_email(conn, email_id)


def _check_applied_link(conn: sqlite3.Connection, email: dict[str, Any],
                        manual_version_id: int | None) -> None:
    """The six APPLIED conditions of §4.4, inside the write transaction."""
    if manual_version_id is None:
        raise _invalid("«Tətbiq edildi» qərarı üçün əl ilə yaradılmış versiya göstərilməlidir.")
    if email["matched_organization_id"] is None:
        raise _invalid("Məktub təşkilata bağlanmayıb; əvvəlcə təşkilata bağlayın.")
    version = db.get_response_version(conn, manual_version_id)
    if version is None:
        raise _not_found("VERSION_NOT_FOUND", "Cavab versiyası tapılmadı.")
    if version["source"] != "manual":
        raise _invalid("Yalnız əl ilə yaradılmış versiya göstərilə bilər.")
    if version["organization_id"] != email["matched_organization_id"]:
        raise _invalid("Versiya məktubun bağlandığı təşkilata aid deyil.")
    if version["current_version_id"] != manual_version_id:
        raise _conflict(*STALE)
    entered = db.review_entered_at(conn, email["id"])
    if entered is None or version["created_at"] < entered:
        raise _invalid("Versiya məktub yoxlamaya düşməzdən əvvəl yaradılıb; "
                       "əvvəlcə cavabı düzəliş edin.")
