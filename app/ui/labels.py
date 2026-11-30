"""Azerbaijani display labels for processing codes returned by the API (NFR-01).

Codes stay in English in the API and the database; the UI shows only these labels.
An unknown code (e.g. a value added to the API later) is shown as-is instead of
being guessed, so the interface never invents a meaning.

Badge colours are limited to ``layout.BADGE_COLORS``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

# REQUIREMENTS §4 — participation status (labels are the approved wording).
RESPONSE_STATUSES: dict[str, tuple[str, str]] = {
    "CONFIRMED": ("İştirak təsdiqləndi", "green"),
    "REJECTED": ("İştirakdan imtina edildi", "red"),
    "PARTIAL": ("Qismən təsdiqləndi", "blue"),
    "NEEDS_REVIEW": ("Yoxlama tələb olunur", "orange"),
}
NO_RESPONSE: tuple[str, str] = ("Cavab gözlənilir", "gray")

PROCESSING_STATES: dict[str, tuple[str, str]] = {
    "RECEIVED": ("Qəbul edildi", "gray"),
    "ANALYZED": ("Analiz edildi", "blue"),
    "APPLIED": ("Nəticə yazıldı", "green"),
    "NO_CHANGE": ("Dəyişiklik yoxdur", "gray"),
    "NEEDS_REVIEW": ("Əl ilə yoxlama", "orange"),
    "FAILED": ("Emal alınmadı", "red"),
    "DUPLICATE_CONTENT": ("Təkrar məktub", "gray"),
}

MATCH_METHODS: dict[str, str] = {
    "EXACT_INVITED_CONTACT": "Dəvət ünvanı ilə",
    "ALTERNATIVE_SENDER": "Digər göndərən",
    "MANUAL": "Əl ilə",
}

REVIEW_REASONS: dict[str, str] = {
    # AI review reasons
    "AMBIGUOUS_DECISION": "Qərar aydın deyil",
    "ORGANIZATION_UNCLEAR": "Təşkilat aydın deyil",
    "CONFLICTING_INFORMATION": "Ziddiyyətli məlumat",
    "MISSING_REQUIRED_FIELD": "Məcburi sahə çatışmır",
    "MORE_THAN_TWO_REPRESENTATIVES": "İkidən çox nümayəndə",
    "SENDER_RELATIONSHIP_UNCLEAR": "Göndərənin əlaqəsi aydın deyil",
    "REFERS_TO_ATTACHMENT": "Qoşmaya istinad edir",
    "SUSPICIOUS_INSTRUCTIONS": "Şübhəli təlimatlar",
    "OTHER": "Digər səbəb",
    # Backend review reasons
    "ORGANIZATION_NOT_MATCHED": "Təşkilat tapılmadı",
    "INVITATION_NOT_ESTABLISHED": "Dəvət təsdiqlənmədi",
    "VALIDATION_FAILED": "Yoxlamadan keçmədi",
    "CORRECTION_WITHOUT_EVIDENCE": "Sübutsuz düzəliş",
    "STATUS_CHANGE_WITHOUT_CORRECTION": "Düzəlişsiz status dəyişikliyi",
    "OUT_OF_ORDER_CONFLICT": "Ardıcıllıq ziddiyyəti",
    "ADDITIONAL_INFO_WITHOUT_RESPONSE": "Cavabsız əlavə məlumat",
}

LOG_STEPS: dict[str, str] = {
    "INGEST": "Qəbul",
    "DUPLICATE_CHECK": "Dublikat yoxlaması",
    "PRE_CHECK": "İlkin yoxlama",
    "ANALYZE": "AI analizi",
    "VALIDATE": "Qaydalarla yoxlama",
    "MATCH": "Təşkilatla uyğunlaşdırma",
    "APPLY_UPDATE": "Nəticənin yazılması",
    "REVIEW": "Əl ilə yoxlamaya göndərmə",
    "STATE_CHANGE": "Vəziyyət dəyişikliyi",
}

LOG_RESULTS: dict[str, str] = {
    "OK": "Uğurlu",
    "DUPLICATE_MESSAGE_ID": "Təkrar məktub ID-si",
    "DUPLICATE_CONTENT": "Təkrar məzmun",
    "VERSION_CREATED": "Yeni versiya yaradıldı",
    "NO_CHANGE": "Dəyişiklik yoxdur",
    "SUPERSEDED": "Daha yeni cavab var",
    "FAILED": "Alınmadı",
    **MATCH_METHODS,
}

VERSION_SOURCES: dict[str, str] = {"ai": "AI", "manual": "Əl ilə"}
EMAIL_SOURCES: dict[str, str] = {"demo": "Demo", "gmail": "Gmail"}


def response_status(code: str | None) -> tuple[str, str]:
    """(label, badge colour) for a participation status; ``None`` means no response yet."""
    if code is None:
        return NO_RESPONSE
    return RESPONSE_STATUSES.get(code, (code, "gray"))


def processing_state(code: str) -> tuple[str, str]:
    return PROCESSING_STATES.get(code, (code, "gray"))


def match_method(code: str | None) -> str:
    return "—" if code is None else MATCH_METHODS.get(code, code)


def review_reason(code: str) -> str:
    return REVIEW_REASONS.get(code, code)


def review_reasons(codes: list[str] | None) -> str:
    """Comma-separated labels, or an em dash when there is no reason."""
    return ", ".join(review_reason(code) for code in codes) if codes else "—"


def log_step(code: str) -> str:
    return LOG_STEPS.get(code, code)


def log_result(code: str) -> str:
    """Log results are outcomes, state names, match methods or review reasons."""
    if code in LOG_RESULTS:
        return LOG_RESULTS[code]
    if code in PROCESSING_STATES:
        return PROCESSING_STATES[code][0]
    return REVIEW_REASONS.get(code, code)


def version_source(code: str) -> str:
    return VERSION_SOURCES.get(code, code)


def email_source(code: str) -> str:
    return EMAIL_SOURCES.get(code, code)


RESPONSE_TYPES: dict[str, str] = {
    "INITIAL_REPLY": "İlk cavab",
    "CORRECTION": "Düzəliş",
    "ADDITIONAL_INFO": "Əlavə məlumat",
    "UNRELATED": "Əlaqəsiz məktub",
}

# Representative / contact-detail field names (used in "missing fields" lists).
FIELDS: dict[str, str] = {
    "first_name": "Ad",
    "last_name": "Soyad",
    "position": "Vəzifə",
    "email": "E-poçt",
    "name": "Ad",
    "phone": "Telefon",
}


def response_type(code: str | None) -> str:
    return "—" if code is None else RESPONSE_TYPES.get(code, code)


def fields(codes: list[str] | None) -> str:
    return ", ".join(FIELDS.get(code, code) for code in codes) if codes else "—"


BAKU = timezone(timedelta(hours=4), "Bakı")  # Azerbaijan has no daylight saving time since 2016


def timestamp(value: str | None) -> str:
    """ISO 8601 time from the API as Baku local time ("30.11.2026 22:11"); unparsable → as-is."""
    if not value:
        return "—"
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return value
    if moment.tzinfo is not None:
        moment = moment.astimezone(BAKU)
    return moment.strftime("%d.%m.%Y %H:%M")
