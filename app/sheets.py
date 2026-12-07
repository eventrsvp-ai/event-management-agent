"""Non-destructive, SQLite-to-Google-Sheets current-response synchronization."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import hmac
import json
from pathlib import Path
import re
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


class SheetsPlanError(SheetsSyncError):
    pass


class SheetsPlanMismatchError(SheetsPlanError):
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
class SyncOperation:
    organization_id: str
    organization_name: str
    action: str
    target_row: int
    changed_fields: tuple[str, ...]
    values: tuple[Any, ...] = field(repr=False)


@dataclass(frozen=True)
class SyncPreview:
    spreadsheet_title: str
    worksheet_title: str
    worksheet_id: int | None
    initialize_header: bool
    inserted: int
    updated: int
    actions: tuple[SyncOperation, ...] = field(repr=False)
    fingerprint: str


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
        message = "Google API rate limit was reached."
    elif status == 403:
        message = "Google API access was denied; verify service-account sharing and API scopes."
    elif status == 404:
        message = "The configured Google Drive folder or spreadsheet was not found."
    elif isinstance(status, int) and status >= 500:
        message = "Google API is temporarily unavailable."
    else:
        message = "Google API request failed; provider response details were suppressed."
    return SheetsApiError(message)


def credential_file(settings: Settings) -> str:
    # Explicit service account takes precedence; otherwise use the separate Sheets OAuth grant.
    return settings.google_service_account_file or settings.google_sheets_oauth_file


def build_google_clients(settings: Settings, *, read_only: bool = False):
    """Build Google clients with a service account or separate desktop OAuth grant.

    OAuth Sheets grant permits writes, but checks/preview issue read calls only.
    Gmail authorization is never reused here.
    """
    credential_path = validate_configuration(settings)
    try:
        from googleapiclient.discovery import build
        if settings.google_service_account_file:
            from google.oauth2.service_account import Credentials
            credentials = Credentials.from_service_account_file(
                str(credential_path), scopes=[DRIVE_SCOPE, SHEETS_READONLY_SCOPE if read_only else SHEETS_SCOPE])
        else:
            from google.oauth2.credentials import Credentials
            from google.auth.transport.requests import Request
            grant = json.loads(credential_path.read_text(encoding='utf-8-sig'))
            scopes = grant.get('scopes', [])
            if isinstance(scopes, str): scopes = scopes.split()
            if set(scopes) != {DRIVE_SCOPE, SHEETS_SCOPE} or not grant.get('refresh_token'):
                raise SheetsConfigurationError('Sheets OAuth token is invalid or has different scopes. Run Google-Sheets-Authorize.cmd.')
            credentials = Credentials.from_authorized_user_info(grant, [DRIVE_SCOPE, SHEETS_SCOPE])
            credentials.refresh(Request())
            granted = credentials.granted_scopes
            if granted and set(granted) != {DRIVE_SCOPE, SHEETS_SCOPE}:
                raise SheetsConfigurationError('Sheets OAuth granted scopes do not match. Reauthorize.')
        drive = build('drive', 'v3', credentials=credentials, cache_discovery=False)
        sheets = build('sheets', 'v4', credentials=credentials, cache_discovery=False)
        return drive, sheets
    except SheetsSyncError:
        raise
    except Exception as exc:
        if type(exc).__name__ == 'RefreshError':
            raise SheetsConfigurationError('Sheets OAuth token expired or was revoked. Run Google-Sheets-Authorize.cmd.') from None
        raise SheetsConfigurationError('Google service-account credentials could not be loaded.' if settings.google_service_account_file else 'Sheets OAuth credentials could not be loaded. Reauthorize and check connectivity.') from None


def _required_settings(settings: Settings) -> None:
    missing = []
    if not credential_file(settings):
        missing.append('GOOGLE_SERVICE_ACCOUNT_FILE or GOOGLE_SHEETS_OAUTH_FILE')
    if not settings.google_drive_folder_id:
        missing.append('GOOGLE_DRIVE_FOLDER_ID')
    if not settings.google_sheet_id:
        missing.append('GOOGLE_SHEET_ID')
    if missing:
        raise SheetsConfigurationError('Missing Google configuration: ' + ', '.join(missing))


def validate_configuration(settings: Settings) -> Path:
    """Validate IDs and local credential availability without loading secrets."""
    _required_settings(settings)
    credential_path = Path(credential_file(settings)).expanduser()
    if not credential_path.is_file():
        raise SheetsConfigurationError('Configured Google service-account file is unavailable.' if settings.google_service_account_file else 'Sheets OAuth token yoxdur. Google-Sheets-Authorize.cmd faylini acin.')
    try:
        with credential_path.open('rb') as key_file: key_file.read(1)
    except OSError:
        raise SheetsConfigurationError('Configured Google credential file is not readable.') from None
    return credential_path


def _execute(request, *, num_retries: int = MAX_RETRIES):
    try:
        return request.execute(num_retries=num_retries)
    except Exception as exc:
        # Do not relay Google HttpError content, which can contain request data.
        raise _safe_api_error(exc) from None


def _sheet_metadata(drive, sheets, settings: Settings) -> tuple[str, dict[str, Any]]:
    folder = _execute(drive.files().get(
        fileId=settings.google_drive_folder_id,
        fields="id,mimeType,trashed",
        supportsAllDrives=True,
    ))
    if folder.get("mimeType") != DRIVE_FOLDER_MIME_TYPE or folder.get("trashed"):
        raise SheetsConfigurationError("Configured Drive ID is not an accessible folder.")

    file = _execute(drive.files().get(
        fileId=settings.google_sheet_id,
        fields="id,name,mimeType,parents,trashed",
        supportsAllDrives=True,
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
    """Compute an exact, deterministic plan without issuing any write request."""
    settings = settings if settings is not None else load_settings()
    _required_settings(settings)
    if (drive_service is None) != (sheets_service is None):
        raise ValueError("Drive and Sheets test clients must be provided together.")
    # The timestamp is assigned only when applying the approved plan. A fixed marker
    # makes preview and confirmation fingerprints stable across invocations.
    rows_to_sync = current_response_rows(conn, synced_at="<SYNC_TIMESTAMP>")
    if drive_service is None:
        drive_service, sheets_service = build_google_clients(settings)
    try:
        spreadsheet_title, tab = _sheet_metadata(drive_service, sheets_service, settings)
        existing_rows = _read_rows(sheets_service, settings.google_sheet_id, tab["title"])
        existing = _validate_existing_rows(existing_rows)
    except SheetsSyncError:
        raise
    except Exception as exc:
        raise _safe_api_error(exc) from None
    operations: list[SyncOperation] = []
    next_row = max(2, len(existing_rows) + 1) if existing_rows else 2
    for row in sorted(rows_to_sync, key=lambda item: str(item[0])):
        organization_id = str(row[0])
        if organization_id in existing:
            target_row = existing[organization_id]
            old = list(existing_rows[target_row - 1])
            old += [""] * (len(HEADERS) - len(old))
            changed = tuple(HEADERS[i] for i, value in enumerate(row) if old[i] != value)
            action = "UPDATE"
        else:
            target_row = next_row
            next_row += 1
            changed = tuple(HEADERS[i] for i, value in enumerate(row) if value not in (None, ""))
            action = "INSERT"
        operations.append(SyncOperation(
            organization_id=organization_id,
            organization_name=str(row[1]),
            action=action,
            target_row=target_row,
            changed_fields=changed,
            values=tuple(row),
        ))
    plan_data = {
        "spreadsheet_id": settings.google_sheet_id,
        "spreadsheet_title": spreadsheet_title,
        "worksheet_id": tab.get("sheetId"),
        "worksheet_title": tab["title"],
        "initialize_header": not existing_rows,
        "existing_rows": existing_rows,
        "operations": [
            {"id": op.organization_id, "name": op.organization_name,
             "action": op.action, "row": op.target_row,
             "changed": op.changed_fields, "values": op.values}
            for op in operations
        ],
    }
    fingerprint = hashlib.sha256(json.dumps(
        plan_data, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")).hexdigest()
    insert_count = sum(op.action == "INSERT" for op in operations)
    return SyncPreview(
        spreadsheet_title=spreadsheet_title,
        worksheet_title=tab["title"],
        worksheet_id=tab.get("sheetId"),
        initialize_header=not existing_rows,
        inserted=insert_count,
        updated=len(operations) - insert_count,
        actions=tuple(operations),
        fingerprint=fingerprint,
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
    expected_fingerprint: str | None = None,
) -> SyncResult:
    """Recompute and apply only the exact plan authorized by its fingerprint."""
    if expected_fingerprint is None:
        raise SheetsPlanError("An approved plan fingerprint is required before writing.")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_fingerprint):
        raise SheetsPlanError("The approved plan fingerprint is invalid.")
    settings = settings if settings is not None else load_settings()
    _required_settings(settings)
    if (drive_service is None) != (sheets_service is None):
        raise ValueError("Drive and Sheets test clients must be provided together.")

    with _SYNC_LOCK:
        preview = preview_current_responses(
            conn, settings=settings, drive_service=drive_service, sheets_service=sheets_service,
        )
        if not hmac.compare_digest(preview.fingerprint, expected_fingerprint):
            raise SheetsPlanMismatchError("The sync plan changed; no rows were written. Run preview again.")
        if drive_service is None:
            drive_service, sheets_service = build_google_clients(settings)
        title = preview.worksheet_title
        updates = []
        new_rows = []
        for operation in preview.actions:
            row = list(operation.values)
            row[-1] = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
            if operation.action == "UPDATE":
                updates.append({
                    "range": _quoted_range(title, f"A{operation.target_row}:V{operation.target_row}"),
                    "values": [row],
                })
            else:
                new_rows.append(row)
        try:
            if preview.initialize_header:
                _execute(sheets_service.spreadsheets().values().update(
                    spreadsheetId=settings.google_sheet_id,
                    range=_quoted_range(title, "A1:V1"),
                    valueInputOption="RAW",
                    body={"values": [list(HEADERS)]},
                ))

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
                ), num_retries=0)
        except SheetsSyncError:
            raise
        except Exception as exc:
            raise _safe_api_error(exc) from None
    return SyncResult(inserted=len(new_rows), updated=len(updates))
