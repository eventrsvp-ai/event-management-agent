"""Non-destructive, SQLite-to-Google-Sheets current-response synchronization."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

from app import db
from app.config import Settings, load_settings

DRIVE_FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
SPREADSHEET_MIME_TYPE = "application/vnd.google-apps.spreadsheet"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.metadata.readonly"
SHEETS_SCOPE = "https://www.googleapis.com/auth/spreadsheets"
SHEETS_READONLY_SCOPE = "https://www.googleapis.com/auth/spreadsheets.readonly"
MAX_RETRIES = 3

HEADERS = (
    "Təşkilat ID", "Təşkilat", "Dəvət olunan e-poçt", "Status",
    "İmtina səbəbi", "Əlaqə şəxsi", "Əlaqə şəxsi vəzifəsi", "Telefon",
    "Əlaqə e-poçtu", "Nümayəndə 1 ad", "Nümayəndə 1 soyad",
    "Nümayəndə 1 vəzifə", "Nümayəndə 1 e-poçt", "Nümayəndə 2 ad",
    "Nümayəndə 2 soyad", "Nümayəndə 2 vəzifə", "Nümayəndə 2 e-poçt",
    "Əl ilə yoxlama", "Yoxlama səbəbləri", "Çatışmayan sahələr",
    "Son məktub tarixi", "Son sinxronizasiya",
)

STATUS_LABELS = {
    "CONFIRMED": "İştirak təsdiqləndi",
    "REJECTED": "İştirakdan imtina edildi",
    "PARTIAL": "Qismən təsdiqləndi",
    "NEEDS_REVIEW": "Yoxlama tələb olunur",
}
REVIEW_REASON_LABELS = {
    "AMBIGUOUS_DECISION": "Qərar aydın deyil",
    "ORGANIZATION_UNCLEAR": "Təşkilat aydın deyil",
    "CONFLICTING_INFORMATION": "Ziddiyyətli məlumat",
    "MISSING_REQUIRED_FIELD": "Məcburi sahə çatışmır",
    "MORE_THAN_TWO_REPRESENTATIVES": "İkidən çox nümayəndə",
    "SENDER_RELATIONSHIP_UNCLEAR": "Göndərənin əlaqəsi aydın deyil",
    "REFERS_TO_ATTACHMENT": "Qoşmaya istinad edir",
    "SUSPICIOUS_INSTRUCTIONS": "Şübhəli təlimatlar",
    "OTHER": "Digər səbəb",
    "ORGANIZATION_NOT_MATCHED": "Təşkilat tapılmadı",
    "INVITATION_NOT_ESTABLISHED": "Dəvət təsdiqlənmədi",
    "VALIDATION_FAILED": "Yoxlamadan keçmədi",
    "CORRECTION_WITHOUT_EVIDENCE": "Sübutsuz düzəliş",
    "STATUS_CHANGE_WITHOUT_CORRECTION": "Düzəlişsiz status dəyişikliyi",
    "OUT_OF_ORDER_CONFLICT": "Ardıcıllıq ziddiyyəti",
    "ADDITIONAL_INFO_WITHOUT_RESPONSE": "Cavabsız əlavə məlumat",
}
FIELD_LABELS = {
    "first_name": "Ad", "last_name": "Soyad", "position": "Vəzifə",
    "email": "E-poçt", "name": "Ad", "phone": "Telefon",
}


class SheetsSyncError(RuntimeError):
    """Safe-to-display synchronization error without provider response data."""


class SheetsConfigurationError(SheetsSyncError):
    pass


class SheetsDataError(SheetsSyncError):
    pass


class SheetsApiError(SheetsSyncError):
    pass


@dataclass(frozen=True)
class SyncResult:
    inserted: int
    updated: int


@dataclass(frozen=True)
class ConnectionCheck:
    spreadsheet_title: str
    worksheet_title: str
    worksheet_id: int | None
    worksheet_status: str
    keyed_row_count: int


@dataclass(frozen=True)
class SyncPreview:
    worksheet_title: str
    initialize_header: bool
    inserted: int
    updated: int


_SYNC_LOCK = Lock()


def _safe_api_error(exc: Exception) -> SheetsApiError:
    status = getattr(getattr(exc, "resp", None), "status", None)
    content = getattr(exc, "content", b"") or b""
    if isinstance(content, str):
        content = content.encode("utf-8", errors="ignore")
    rate_limited = status == 429 or (
        status == 403 and any(token in content for token in (b"rateLimitExceeded", b"userRateLimitExceeded"))
    )
    if rate_limited:
        message = "Google API rate limit was reached after retry attempts."
    elif status == 403:
        message = "Google API access was denied; verify service-account sharing and API scopes."
    elif status == 404:
        message = "The configured Google Drive folder or spreadsheet was not found."
    elif isinstance(status, int) and status >= 500:
        message = "Google API is temporarily unavailable after retry attempts."
    else:
        message = "Google API request failed; provider response details were suppressed."
    return SheetsApiError(message)


def build_google_clients(settings: Settings, *, read_only: bool = False):
    """Build narrowly scoped Drive metadata and Sheets clients from a local key."""
    if not settings.google_service_account_file:
        raise SheetsConfigurationError("GOOGLE_SERVICE_ACCOUNT_FILE is not configured.")
    credential_path = Path(settings.google_service_account_file).expanduser()
    if not credential_path.is_file():
        raise SheetsConfigurationError("Configured Google service-account file is unavailable.")
    try:
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build

        credentials = Credentials.from_service_account_file(
            str(credential_path),
            scopes=[DRIVE_SCOPE, SHEETS_READONLY_SCOPE if read_only else SHEETS_SCOPE],
        )
        drive = build("drive", "v3", credentials=credentials, cache_discovery=False)
        sheets = build("sheets", "v4", credentials=credentials, cache_discovery=False)
        return drive, sheets
    except SheetsSyncError:
        raise
    except Exception as exc:
        raise SheetsConfigurationError(
            "Google service-account credentials could not be loaded."
        ) from exc


def _required_settings(settings: Settings) -> None:
    missing = []
    if not settings.google_service_account_file:
        missing.append("GOOGLE_SERVICE_ACCOUNT_FILE")
    if not settings.google_drive_folder_id:
        missing.append("GOOGLE_DRIVE_FOLDER_ID")
    if not settings.google_sheet_id:
        missing.append("GOOGLE_SHEET_ID")
    if missing:
        raise SheetsConfigurationError("Missing Google configuration: " + ", ".join(missing))


def validate_configuration(settings: Settings) -> Path:
    """Validate required IDs and local credential readability without loading credentials."""
    _required_settings(settings)
    credential_path = Path(settings.google_service_account_file).expanduser()
    if not credential_path.is_file():
        raise SheetsConfigurationError("Configured Google service-account file is unavailable.")
    try:
        with credential_path.open("rb") as key_file:
            key_file.read(1)
    except OSError:
        raise SheetsConfigurationError("Configured Google service-account file is not readable.") from None
    return credential_path


def _execute(request):
    try:
        return request.execute(num_retries=MAX_RETRIES)
    except Exception as exc:
        # Do not relay Google HttpError content, which can contain request data.
        raise _safe_api_error(exc) from None


def _sheet_metadata(drive, sheets, settings: Settings) -> tuple[str, dict[str, Any]]:
    folder = _execute(drive.files().get(
        fileId=settings.google_drive_folder_id,
        fields="id,mimeType,trashed",
    ))
    if folder.get("mimeType") != DRIVE_FOLDER_MIME_TYPE or folder.get("trashed"):
        raise SheetsConfigurationError("Configured Drive ID is not an accessible folder.")

    file = _execute(drive.files().get(
        fileId=settings.google_sheet_id,
        fields="id,name,mimeType,parents,trashed",
    ))
    if file.get("mimeType") != SPREADSHEET_MIME_TYPE or file.get("trashed"):
        raise SheetsConfigurationError("Configured file ID is not an accessible spreadsheet.")
    if settings.google_drive_folder_id not in file.get("parents", []):
        raise SheetsConfigurationError("Configured spreadsheet is not in the designated Drive folder.")

    metadata = _execute(sheets.spreadsheets().get(
        spreadsheetId=settings.google_sheet_id,
        fields="sheets(properties(title,index,sheetId))",
    ))
    tabs = [entry["properties"] for entry in metadata.get("sheets", [])]
    if not tabs:
        raise SheetsDataError("Configured spreadsheet has no worksheet tab.")
    return file.get("name", ""), min(tabs, key=lambda item: item.get("index", 0))


def _sheet_title(drive, sheets, settings: Settings) -> str:
    return _sheet_metadata(drive, sheets, settings)[1]["title"]


def _quoted_range(title: str, cells: str) -> str:
    return "'" + title.replace("'", "''") + "'!" + cells


def _read_rows(sheets, spreadsheet_id: str, title: str) -> list[list[Any]]:
    response = _execute(sheets.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id,
        range=_quoted_range(title, f"A1:V"),
        valueRenderOption="UNFORMATTED_VALUE",
    ))
    return response.get("values", [])


def _validate_existing_rows(rows: list[list[Any]]) -> dict[str, int]:
    if not rows:
        return {}
    header = rows[0]
    if header != list(HEADERS):
        raise SheetsDataError("Spreadsheet headers do not match the configured synchronization format.")
    found: dict[str, int] = {}
    for row_number, row in enumerate(rows[1:], start=2):
        values = list(row)
        if not any(value not in (None, "") for value in values):
            continue
        if not values or not str(values[0]).strip():
            raise SheetsDataError(f"Spreadsheet row {row_number} has data but no organization ID.")
        organization_id = str(values[0]).strip()
        if organization_id in found:
            raise SheetsDataError("Spreadsheet contains duplicate organization IDs; no rows were changed.")
        found[organization_id] = row_number
    return found


def check_google_connection(
    settings: Settings | None = None,
    *,
    drive_service=None,
    sheets_service=None,
) -> ConnectionCheck:
    """Read-only check of credentials, resource access, metadata and worksheet shape."""
    settings = settings if settings is not None else load_settings()
    validate_configuration(settings)
    if (drive_service is None) != (sheets_service is None):
        raise ValueError("Drive and Sheets test clients must be provided together.")
    if drive_service is None:
        drive_service, sheets_service = build_google_clients(settings, read_only=True)
    try:
        spreadsheet_title, tab = _sheet_metadata(drive_service, sheets_service, settings)
        rows = _read_rows(sheets_service, settings.google_sheet_id, tab["title"])
        keys = _validate_existing_rows(rows)
    except SheetsSyncError:
        raise
    except Exception as exc:
        raise _safe_api_error(exc) from None
    return ConnectionCheck(
        spreadsheet_title=spreadsheet_title,
        worksheet_title=tab["title"],
        worksheet_id=tab.get("sheetId"),
        worksheet_status="empty" if not rows else "valid",
        keyed_row_count=len(keys),
    )


def preview_current_responses(
    conn,
    *,
    settings: Settings | None = None,
    drive_service=None,
    sheets_service=None,
) -> SyncPreview:
    """Inspect the destination and compute counts without issuing any write request."""
    settings = settings if settings is not None else load_settings()
    _required_settings(settings)
    if (drive_service is None) != (sheets_service is None):
        raise ValueError("Drive and Sheets test clients must be provided together.")
    rows_to_sync = current_response_rows(conn)
    if drive_service is None:
        drive_service, sheets_service = build_google_clients(settings)
    try:
        _, tab = _sheet_metadata(drive_service, sheets_service, settings)
        existing_rows = _read_rows(sheets_service, settings.google_sheet_id, tab["title"])
        existing = _validate_existing_rows(existing_rows)
    except SheetsSyncError:
        raise
    except Exception as exc:
        raise _safe_api_error(exc) from None
    update_count = sum(1 for row in rows_to_sync if row[0] in existing)
    return SyncPreview(
        worksheet_title=tab["title"],
        initialize_header=not existing_rows,
        inserted=len(rows_to_sync) - update_count,
        updated=update_count,
    )


def _field_labels(values: list[str]) -> str:
    return ", ".join(FIELD_LABELS.get(value, value) for value in values) if values else "—"


def _response_email_date(conn, response: dict[str, Any]) -> str:
    if not response.get("source_provider_message_id") or not response.get("source"):
        return ""
    email = db.get_email_by_provider_id(
        conn, response["source"], response["source_provider_message_id"]
    )
    return email["received_at"] if email else ""


def current_response_rows(conn, *, synced_at: str | None = None) -> list[list[Any]]:
    """Map current SQLite responses; unresolved and email contents are excluded."""
    timestamp = synced_at or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    organizations = {row["organization_id"]: row for row in db.list_organizations(conn)}
    responses = db.list_current_responses(conn)
    result = []
    for response in responses:
        organization_id = response["organization_id"]
        organization = organizations.get(organization_id)
        if organization is None:
            raise SheetsDataError("A stored response references an unknown organization.")
        reps = response.get("representatives", [])[:2]
        reps += [{}] * (2 - len(reps))
        details = response.get("contact_details") or {}
        status = response.get("status")
        if status not in STATUS_LABELS:
            raise SheetsDataError("A stored response has an unsupported status.")
        reasons = response.get("review_reasons", [])
        row = [
            organization_id,
            organization["organization_name"],
            organization["invited_contact_email"],
            STATUS_LABELS[status],
            response.get("rejection_reason") or "",
            details.get("name") or "",
            details.get("position") or "",
            details.get("phone") or "",
            details.get("email") or "",
        ]
        for rep in reps:
            row.extend([
                rep.get("first_name") or "", rep.get("last_name") or "",
                rep.get("position") or "", rep.get("email") or "",
            ])
        row.extend([
            "Bəli" if response.get("needs_manual_review") else "Xeyr",
            ", ".join(REVIEW_REASON_LABELS.get(reason, reason) for reason in reasons) or "—",
            _field_labels(response.get("missing_fields", [])),
            _response_email_date(conn, response),
            timestamp,
        ])
        if len(row) != len(HEADERS):
            raise SheetsDataError("Internal synchronization row does not match its declared header.")
        result.append(row)
    return result


def sync_current_responses(
    conn,
    *,
    settings: Settings | None = None,
    drive_service=None,
    sheets_service=None,
) -> SyncResult:
    """Upsert response rows into managed columns only; never delete sheet data."""
    settings = settings if settings is not None else load_settings()
    _required_settings(settings)
    if (drive_service is None) != (sheets_service is None):
        raise ValueError("Drive and Sheets test clients must be provided together.")

    rows_to_sync = current_response_rows(conn)
    with _SYNC_LOCK:
        if drive_service is None:
            drive_service, sheets_service = build_google_clients(settings)
        try:
            title = _sheet_title(drive_service, sheets_service, settings)
            existing_rows = _read_rows(sheets_service, settings.google_sheet_id, title)
            if not existing_rows:
                _execute(sheets_service.spreadsheets().values().update(
                    spreadsheetId=settings.google_sheet_id,
                    range=_quoted_range(title, f"A1:V1"),
                    valueInputOption="RAW",
                    body={"values": [list(HEADERS)]},
                ))
                existing_rows = [list(HEADERS)]
            existing = _validate_existing_rows(existing_rows)
        except SheetsSyncError:
            raise
        except Exception as exc:
            raise _safe_api_error(exc) from None

        updates = []
        new_rows = []
        for row in rows_to_sync:
            organization_id = row[0]
            if organization_id in existing:
                updates.append({
                    "range": _quoted_range(title, f"A{existing[organization_id]}:V{existing[organization_id]}"),
                    "values": [row],
                })
            else:
                new_rows.append(row)

        try:
            if updates:
                _execute(sheets_service.spreadsheets().values().batchUpdate(
                    spreadsheetId=settings.google_sheet_id,
                    body={"valueInputOption": "RAW", "data": updates},
                ))
            if new_rows:
                _execute(sheets_service.spreadsheets().values().append(
                    spreadsheetId=settings.google_sheet_id,
                    range=_quoted_range(title, "A:V"),
                    valueInputOption="RAW",
                    insertDataOption="INSERT_ROWS",
                    body={"values": new_rows},
                ))
        except SheetsSyncError:
            raise
        except Exception as exc:
            raise _safe_api_error(exc) from None
    return SyncResult(inserted=len(new_rows), updated=len(updates))
