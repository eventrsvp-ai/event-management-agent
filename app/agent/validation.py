"""P5.7: pure business validation; no DB writes, API calls or fixture reads.

Evidence comparison is literal per ARCHITECTURE §5.4, as approved in P5.1 (#8). Completeness for additional information is evaluated after merge.
"""
import re
from dataclasses import dataclass
from typing import Any
from app import db


@dataclass(frozen=True)
class ValidationResult:
    analysis: dict[str, Any] | None
    reasons: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return self.analysis is not None


def _name_occurs(value: str, body: str) -> bool:
    """Require a complete literal name, not a substring of another name.

    Matching is deliberately case-sensitive; uncertain spelling/case goes to
    review rather than weakening the evidence requirement.
    """
    return re.search(r"(?<!\w)" + re.escape(value) + r"(?!\w)", body) is not None


def validate_analysis(raw: Any, body: str) -> ValidationResult:
    # Reuse the approved schema and null normalization from Phase 4.
    from app.analyzer import validate_structure, _empty_strings_to_none
    p = _empty_strings_to_none(raw)
    errors = validate_structure(p)
    if errors:
        return ValidationResult(None, ("VALIDATION_FAILED",), tuple(errors))
    errors, reasons = [], []
    if not isinstance(body, str):
        return ValidationResult(None, ("VALIDATION_FAILED",), ("body must be text",))
    kind, status = p["response_type"], p["status"]
    if (kind in ("INITIAL_REPLY", "CORRECTION")) != (status is not None):
        errors.append("response_type/status mismatch")
    quotes = p["evidence"]
    if any(not q["quote"] or not q["quote"].strip() or q["quote"] not in body for q in quotes):
        errors.append("evidence quote absent from body")
    if kind in ("INITIAL_REPLY", "CORRECTION") and not any(q["supports"] == "status" for q in quotes):
        errors.append("status evidence required")
    if kind == "CORRECTION" and not any(q["supports"] == "correction" for q in quotes):
        errors.append("correction evidence required")
        reasons.append("CORRECTION_WITHOUT_EVIDENCE")
    for key in ("name", "evidence"):
        v = p["organization"][key]
        if v is not None:
            present = _name_occurs(v, body) if key == "name" else v in body
            if not present:
                errors.append(f"organization.{key} absent from body")
    fields_to_check = [
        (f"representatives[{i}]", r, (*db.REPRESENTATIVE_REQUIRED_FIELDS, "email"))
        for i, r in enumerate(p["representatives"])
    ]
    fields_to_check.append(("contact_details", p["contact_details"], db.CONTACT_DETAIL_KEYS))
    for label, obj, fields in fields_to_check:
        for field in fields:
            v = obj[field]
            if v is None:
                continue
            if field == "email":
                try:
                    norm = db._require_email(v, "email")
                except ValueError:
                    errors.append(f"{label}.email invalid")
                    continue
                if v.casefold() not in body.casefold():
                    errors.append(f"{label}.email absent from body")
                obj[field] = norm
            elif field in ("first_name", "last_name", "name"):
                if not _name_occurs(v, body):
                    errors.append(f"{label}.{field} absent from body")
            elif v not in body:
                errors.append(f"{label}.{field} absent from body")
    if p["rejection_reason"] is not None and p["rejection_reason"] not in body:
        errors.append("rejection_reason absent from body")
    count, reps = p["attending_count_stated"], p["representatives"]
    if count is not None and count < 0:
        errors.append("negative attending_count_stated")
    if ((status == "PARTIAL" and (count not in (None, 1) or len(reps) > 1))
        or (status == "CONFIRMED" and count == 1)
        or (status == "REJECTED" and reps)
        or (status != "REJECTED" and p["rejection_reason"] is not None)):
        errors.append("inconsistent status/count/representatives/reason")
        reasons.append("CONFLICTING_INFORMATION")
    if errors:
        return ValidationResult(None, tuple(dict.fromkeys(["VALIDATION_FAILED", *reasons])), tuple(errors))
    # Ignore AI completeness guesses, but preserve other allowed review reasons.
    review = [r for r in p["review_reasons"] if r not in ("MISSING_REQUIRED_FIELD", "MORE_THAN_TWO_REPRESENTATIVES")]
    for rep in reps:
        rep["missing_fields"] = [k for k in db.REPRESENTATIVE_REQUIRED_FIELDS if rep[k] is None]
    expected = {"CONFIRMED": 2, "PARTIAL": 1}.get(status, 0)
    p["missing_fields"] = [f"representative_{i}" for i in range(len(reps)+1, expected+1)]
    if expected and (p["missing_fields"] or any(r["missing_fields"] for r in reps)):
        review.append("MISSING_REQUIRED_FIELD")
    if len(reps)>2 or (count is not None and count>2):
        review.append("MORE_THAN_TWO_REPRESENTATIVES")
    if status == "NEEDS_REVIEW":
        review.append("AMBIGUOUS_DECISION")
    if p["contains_instructions"]:
        review.append("SUSPICIOUS_INSTRUCTIONS")
    if p["needs_manual_review"] and not p["review_reasons"] and not review:
        review.append("OTHER")
    p["review_reasons"] = list(dict.fromkeys(review))
    p["needs_manual_review"] = bool(p["review_reasons"])
    return ValidationResult(p, tuple(p["review_reasons"]))
