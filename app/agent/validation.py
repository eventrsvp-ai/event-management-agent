"""P5.7: pure business validation; no DB writes, API calls or fixture reads.

Evidence comparison is literal per ARCHITECTURE §5.4, as approved in P5.1 (#8). Completeness for additional information is evaluated after merge.
"""
import re
from dataclasses import dataclass
from typing import Any
from unicodedata import category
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


# Match complete, ordinary unquoted addresses, not arbitrary substrings.
# The local part includes dot-atom punctuation (including plus addressing).
# A final sentence period is a delimiter, but a further domain label is not.
_EMAIL_TOKEN = re.compile(
    r"(?<![\w.!#$%&'*+/=?^`{|}~@-])"
    r"[\w.!#$%&'*+/=?^`{|}~-]+@[\w-]+(?:\.[\w-]+)+"
    r"(?![\w@-]|\.[\w.-])"
)


def _email_occurs(value: str, body: str) -> bool:
    """Compare whole addresses using the same normalization as persistence.

    Unrecognized address syntax is sent to review rather than guessed.
    The body and all evidence quotes remain verbatim.
    """
    return any(db.normalize_email(match.group()) == value
               for match in _EMAIL_TOKEN.finditer(body))


# Recognize known reply separators without overlapping regex quantifiers.
# Classification may ignore formatting characters; evidence itself stays verbatim.
_RUSSIAN_WEEKDAYS = frozenset({"пн", "вт", "ср", "чт", "пт", "сб", "вс"})


def _marker_text(line: str) -> str:
    """Remove invisible format controls only from the marker-detection view."""
    return "".join(char for char in line if category(char) != "Cf").strip()


def _is_quoted_header(marker: str) -> bool:
    """Recognize common EN/AZ/RU reply headers in linear time per line.

    This is deliberately conservative, not a general email-header parser.
    Unknown formats are not inferred; inline replies after a known history
    header remain excluded. No original text is rewritten.
    """
    folded = marker.casefold().replace("i\u0307", "i")
    if folded.startswith(("from:", "от:", "kimdən:")):
        return True
    if folded.startswith("--") and folded.endswith("--"):
        if folded.strip("-").strip() == "original message":
            return True

    words = folded.split()
    if not words:
        return False
    if len(words) >= 3 and words[0] == "on" and words[-1] == "wrote:":
        return True
    if len(words) >= 3 and "tarixində" in words[:-1] and words[-1] in {"yazdı:", "yazdi:"}:
        return True
    if len(words) >= 2 and words[-1] in {
        "пишет:", "писал:", "писала:", "написал(а):", "написал:", "написала:",
    }:
        return True

    # Russian date-style Gmail header, e.g. weekday, date/time, sender <email>:
    weekday, comma, remainder = folded.partition(",")
    if not comma or weekday.rstrip(".").strip() not in _RUSSIAN_WEEKDAYS:
        return False
    if not remainder.endswith(">:"):
        return False
    prefix, angle, address = remainder.rpartition("<")
    if not angle or address.count("@") != 1:
        return False
    date, comma, sender = prefix.strip().partition(",")
    if not comma or not sender.strip():
        return False
    # Require a numeric day, year and time; avoid mistaking a normal weekday
    # sentence or a bare sender address for a reply separator.
    date_words = date.split()
    return (
        len(date_words) >= 4
        and date_words[0].isdigit()
        and any(len(word) == 4 and word.isdigit() for word in date_words[1:])
        and any(":" in word and word.replace(":", "").isdigit() for word in date_words[1:])
    )


def _new_reply_segments(body: str) -> tuple[str, ...]:
    """Return contiguous verbatim spans, excluding recognizable quoted history.

    Never join across removed lines: that could manufacture a new evidence quote.
    The original email remains unchanged for storage and fingerprinting. Unknown
    mail-client formats and inline replies after a history header are not inferred.
    """
    segments = []
    lines = []
    for line in body.splitlines(keepends=True):
        marker = _marker_text(line)
        if _is_quoted_header(marker):
            break
        if marker.startswith(">"):
            if lines:
                segments.append("".join(lines))
                lines = []
        else:
            lines.append(line)
    if lines:
        segments.append("".join(lines))
    return tuple(segments)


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
    segments = _new_reply_segments(body)

    def occurs(value: str) -> bool:
        return any(value in segment for segment in segments)

    def name_occurs(value: str) -> bool:
        return any(_name_occurs(value, segment) for segment in segments)

    kind, status = p["response_type"], p["status"]
    if (kind in ("INITIAL_REPLY", "CORRECTION")) != (status is not None):
        errors.append("response_type/status mismatch")
    quotes = p["evidence"]
    if any(not q["quote"] or not q["quote"].strip() or not occurs(q["quote"]) for q in quotes):
        errors.append("evidence quote absent from body or supported only by quoted history")
    if kind in ("INITIAL_REPLY", "CORRECTION") and not any(q["supports"] == "status" for q in quotes):
        errors.append("status evidence required")
    if kind == "CORRECTION" and not any(q["supports"] == "correction" for q in quotes):
        errors.append("correction evidence required")
        reasons.append("CORRECTION_WITHOUT_EVIDENCE")
    for key in ("name", "evidence"):
        v = p["organization"][key]
        if v is not None:
            present = name_occurs(v) if key == "name" else occurs(v)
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
                if not any(_email_occurs(norm, segment) for segment in segments):
                    errors.append(f"{label}.email absent from body")
                obj[field] = norm
            elif field in ("first_name", "last_name", "name"):
                if not name_occurs(v):
                    errors.append(f"{label}.{field} absent from body")
            elif not occurs(v):
                errors.append(f"{label}.{field} absent from body")
    if p["rejection_reason"] is not None and not occurs(p["rejection_reason"]):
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
