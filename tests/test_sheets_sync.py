"""Offline tests for Phase 6 Google synchronization; no network is used."""

import re

import pytest
from google.oauth2.service_account import Credentials
from googleapiclient import discovery

from app import db
from app.config import Settings
from app import sync_sheets
from app import check_sheets
from app.sheets import (
    DRIVE_FOLDER_MIME_TYPE,
    HEADERS,
    MAX_RETRIES,
    REVIEW_REASON_LABELS,
    SheetsApiError,
    SheetsConfigurationError,
    SheetsDataError,
    SheetsPlanError,
    SheetsPlanMismatchError,
    SHEETS_READONLY_SCOPE,
    build_google_clients,
    current_response_rows,
    check_google_connection,
    preview_current_responses,
    sync_current_responses as _sync_current_responses,
)


def make_database(path):
    conn = db.connect(path)
    db.init_db(conn)
    db.import_organizations(conn)
    return conn


def add_response(conn, organization_id, status, *, rejection_reason=None, review_reasons=None):
    organization = db.get_organization(conn, organization_id)
    email_id = db.insert_email(
        conn,
        source="demo",
        provider_message_id=f"p6-{organization_id}",
        rfc_message_id=None,
        thread_id=organization["invitation_thread_id"],
        sender_email=organization["invited_contact_email"],
        subject="Synthetic reply",
        body="PRIVATE EMAIL BODY THAT MUST NOT BE SYNCHRONIZED",
        received_at="2026-12-01T09:00:00Z",
        content_fingerprint="a" * 64,
    )
    db.assign_email_match(conn, email_id, organization_id, "EXACT_INVITED_CONTACT")
    db.create_response_version(
        conn,
        organization_id=organization_id,
        status=status,
        source="ai",
        response_type="INITIAL_REPLY",
        source_email_id=email_id,
        rejection_reason=rejection_reason,
        contact_details={"name": "Aysel Məmmədova", "position": "Menecer", "phone": "+994 50 000 0000", "email": "contact@example.test"},
        review_reasons=review_reasons or [],
        representatives=[] if status == "REJECTED" else [
            {"first_name": "Nigar", "last_name": "Əliyeva", "position": "Direktor", "email": "nigar@example.test"}
        ],
    )


class Request:
    def __init__(self, response=None, *, error=None):
        self.response = response or {}
        self.error = error
        self.retry_count = None

    def execute(self, num_retries=0):
        self.retry_count = num_retries
        if self.error:
            raise self.error
        return self.response


class FakeDrive:
    def __init__(self, *, folder_type=DRIVE_FOLDER_MIME_TYPE, parents=None):
        self.folder_type = folder_type
        self.parents = ["folder-1"] if parents is None else parents
        self.last_request = None
        self.calls = []

    def files(self):
        return self

    def get(self, *, fileId, **kwargs):
        self.calls.append((fileId, kwargs))
        if fileId == "folder-1":
            self.last_request = Request({"id": fileId, "mimeType": self.folder_type, "trashed": False})
        else:
            self.last_request = Request({"id": fileId, "mimeType": "application/vnd.google-apps.spreadsheet", "parents": self.parents, "trashed": False})
        return self.last_request


class FakeValues:
    def __init__(self, rows):
        self.rows = [list(row) for row in rows]
        self.writes = []

    def get(self, **kwargs):
        return Request({"values": [list(row) for row in self.rows]})

    def update(self, **kwargs):
        self.writes.append(("update", kwargs))
        if not self.rows:
            self.rows = [list(kwargs["body"]["values"][0])]
        return Request({"updatedRows": 1})

    def batchUpdate(self, **kwargs):
        self.writes.append(("batchUpdate", kwargs))
        for item in kwargs["body"]["data"]:
            row_number = int(re.search(r"A(\d+):V", item["range"]).group(1))
            while len(self.rows) < row_number:
                self.rows.append([])
            old = self.rows[row_number - 1]
            new = list(item["values"][0])
            self.rows[row_number - 1] = new + old[len(new):]
        return Request({"totalUpdatedRows": len(kwargs["body"]["data"])})

    def append(self, **kwargs):
        self.writes.append(("append", kwargs))
        self.rows.extend([list(row) for row in kwargs["body"]["values"]])
        request = Request({"updates": {"updatedRows": len(kwargs["body"]["values"])}})
        self.last_append_request = request
        if getattr(self, "lose_next_append_response", False):
            self.lose_next_append_response = False
            request.error = ConnectionError("simulated lost response after remote append")
        return request


class FakeSpreadsheet:
    def __init__(self, rows, *, title="Responses", sheet_id=42):
        self.value_api = FakeValues(rows)
        self.title = title
        self.sheet_id = sheet_id

    def get(self, **kwargs):
        return Request({"sheets": [{"properties": {"title": self.title, "index": 0, "sheetId": self.sheet_id}}]})

    def values(self):
        return self.value_api


class FakeSheets:
    def __init__(self, rows, **kwargs):
        self.spreadsheet = FakeSpreadsheet(rows, **kwargs)

    def spreadsheets(self):
        return self.spreadsheet


def settings(**changes):
    base = {
        "google_service_account_file": "credentials/unused-for-mock.json",
        "google_drive_folder_id": "folder-1",
        "google_sheet_id": "sheet-1",
    }
    return Settings(**(base | changes))


def sync_current_responses(conn, **kwargs):
    """Tests of normal writes explicitly approve a freshly computed plan."""
    plan = preview_current_responses(conn, **kwargs)
    return _sync_current_responses(conn, expected_fingerprint=plan.fingerprint, **kwargs)


def test_sync_appends_then_updates_by_stable_id_without_duplicates(tmp_path):
    conn = make_database(tmp_path / "sync.db")
    add_response(conn, "ORG-001", "REJECTED", rejection_reason="Budget", review_reasons=["MISSING_REQUIRED_FIELD"])
    changes_before_sync = conn.total_changes
    sheets = FakeSheets([])
    try:
        first = sync_current_responses(conn, settings=settings(), drive_service=FakeDrive(), sheets_service=sheets)
        assert (first.inserted, first.updated) == (1, 0)
        assert len(sheets.spreadsheet.value_api.rows) == 2
        row = sheets.spreadsheet.value_api.rows[1]
        assert sheets.spreadsheet.value_api.rows[0] == list(HEADERS)
        assert row[0] == "ORG-001"
        assert row[3] == "İştirakdan imtina edildi"
        assert row[4] == "Budget"
        assert row[17] == "Bəli"
        assert row[18] == REVIEW_REASON_LABELS["MISSING_REQUIRED_FIELD"]
        assert "PRIVATE EMAIL BODY" not in " ".join(map(str, row))
        assert conn.total_changes == changes_before_sync
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
        assert sheets.spreadsheet.value_api.writes[-1][0] == "append"

        second = sync_current_responses(conn, settings=settings(), drive_service=FakeDrive(), sheets_service=sheets)
        assert (second.inserted, second.updated) == (0, 1)
        assert len(sheets.spreadsheet.value_api.rows) == 2
        assert sheets.spreadsheet.value_api.writes[-1][0] == "batchUpdate"
        assert all(
            write[1].get("valueInputOption", write[1].get("body", {}).get("valueInputOption")) == "RAW"
            for write in sheets.spreadsheet.value_api.writes
        )
    finally:
        conn.close()


def test_lost_append_response_is_not_retried_and_next_plan_reconciles_id(tmp_path):
    conn = make_database(tmp_path / "lost-append.db")
    add_response(conn, "ORG-001", "CONFIRMED")
    sheets = FakeSheets([])
    values = sheets.spreadsheet.value_api
    values.lose_next_append_response = True
    try:
        plan = preview_current_responses(conn, settings=settings(), drive_service=FakeDrive(), sheets_service=sheets)
        with pytest.raises(SheetsApiError):
            _sync_current_responses(conn, settings=settings(), drive_service=FakeDrive(), sheets_service=sheets,
                                    expected_fingerprint=plan.fingerprint)
        assert len(values.writes) == 2  # header and one append; no retry
        assert values.last_append_request.retry_count == 0
        assert values.rows[1][0] == "ORG-001"  # remote mutation happened
        reconciled = preview_current_responses(conn, settings=settings(), drive_service=FakeDrive(), sheets_service=sheets)
        assert (reconciled.inserted, reconciled.updated) == (0, 1)
        result = _sync_current_responses(conn, settings=settings(), drive_service=FakeDrive(), sheets_service=sheets,
                                         expected_fingerprint=reconciled.fingerprint)
        assert (result.inserted, result.updated) == (0, 1)
        assert sum(row[0] == "ORG-001" for row in values.rows) == 1
        assert values.writes[-1][0] == "batchUpdate"
    finally:
        conn.close()


def test_plan_fingerprint_guards_source_sheet_target_and_duplicate_invocation(tmp_path):
    conn = make_database(tmp_path / "plan-changes.db")
    add_response(conn, "ORG-001", "CONFIRMED")
    try:
        settings_obj = settings()
        empty = FakeSheets([])
        drive = FakeDrive()
        approved = preview_current_responses(conn, settings=settings_obj, drive_service=drive, sheets_service=empty)
        with pytest.raises(SheetsPlanError, match="fingerprint is required"):
            _sync_current_responses(conn, settings=settings_obj, drive_service=drive, sheets_service=empty)
        with pytest.raises(SheetsPlanError, match="fingerprint is invalid"):
            _sync_current_responses(conn, settings=settings_obj, drive_service=drive, sheets_service=empty,
                                    expected_fingerprint="not-a-fingerprint")

        add_response(conn, "ORG-002", "CONFIRMED")
        with pytest.raises(SheetsPlanMismatchError):
            _sync_current_responses(conn, settings=settings_obj, drive_service=drive, sheets_service=empty,
                                    expected_fingerprint=approved.fingerprint)
        assert empty.spreadsheet.value_api.writes == []

        changed_data = preview_current_responses(conn, settings=settings_obj, drive_service=drive, sheets_service=empty)
        # Even before a target row exists, a newly populated/changed worksheet invalidates approval.
        empty.spreadsheet.value_api.rows = [list(HEADERS), ["OTHER"] + [""] * (len(HEADERS) - 1)]
        with pytest.raises(SheetsPlanMismatchError):
            _sync_current_responses(conn, settings=settings_obj, drive_service=drive, sheets_service=empty,
                                    expected_fingerprint=changed_data.fingerprint)

        sheet_a = FakeSheets([])
        target_plan = preview_current_responses(conn, settings=settings_obj, drive_service=drive, sheets_service=sheet_a)
        sheet_a.spreadsheet.title = "Renamed"
        with pytest.raises(SheetsPlanMismatchError):
            _sync_current_responses(conn, settings=settings_obj, drive_service=drive, sheets_service=sheet_a,
                                    expected_fingerprint=target_plan.fingerprint)
        assert sheet_a.spreadsheet.value_api.writes == []

        fresh = preview_current_responses(conn, settings=settings_obj, drive_service=drive, sheets_service=sheet_a)
        applied = _sync_current_responses(conn, settings=settings_obj, drive_service=drive, sheets_service=sheet_a,
                                          expected_fingerprint=fresh.fingerprint)
        assert applied.inserted == 2
        with pytest.raises(SheetsPlanMismatchError):
            _sync_current_responses(conn, settings=settings_obj, drive_service=drive, sheets_service=sheet_a,
                                    expected_fingerprint=fresh.fingerprint)
        assert sum(row[0] == "ORG-001" for row in sheet_a.spreadsheet.value_api.rows) == 1
        assert sum(row[0] == "ORG-002" for row in sheet_a.spreadsheet.value_api.rows) == 1
    finally:
        conn.close()


def test_drive_file_get_requests_support_shared_drives_and_mydrive(tmp_path):
    drive = FakeDrive()
    credential = tmp_path / "mock-service-account.json"
    credential.write_text("mock", encoding="utf-8")
    check_google_connection(
        settings(google_service_account_file=str(credential)),
        drive_service=drive, sheets_service=FakeSheets([]),
    )
    assert len(drive.calls) == 2
    assert all(params["supportsAllDrives"] is True for _, params in drive.calls)
    assert [resource_id for resource_id, _ in drive.calls] == ["folder-1", "sheet-1"]


def test_sync_includes_confirmed_partial_and_rejected_responses(tmp_path):
    conn = make_database(tmp_path / "statuses.db")
    for organization_id, status in (("ORG-001", "CONFIRMED"), ("ORG-002", "PARTIAL"), ("ORG-003", "REJECTED")):
        add_response(conn, organization_id, status, rejection_reason="Not attending" if status == "REJECTED" else None)
    try:
        rows = current_response_rows(conn, synced_at="2026-12-03T12:00:00Z")
        assert [row[0] for row in rows] == ["ORG-001", "ORG-002", "ORG-003"]
        assert [row[3] for row in rows] == ["İştirak təsdiqləndi", "Qismən təsdiqləndi", "İştirakdan imtina edildi"]
        assert rows[0][-1] == "2026-12-03T12:00:00Z"
    finally:
        conn.close()


def test_duplicate_sheet_keys_abort_before_any_writes(tmp_path):
    conn = make_database(tmp_path / "duplicates.db")
    add_response(conn, "ORG-001", "CONFIRMED")
    duplicate = ["ORG-001"] + [""] * (len(HEADERS) - 1)
    sheets = FakeSheets([list(HEADERS), duplicate, duplicate])
    try:
        with pytest.raises(SheetsDataError, match="duplicate organization IDs"):
            sync_current_responses(conn, settings=settings(), drive_service=FakeDrive(), sheets_service=sheets)
        assert sheets.spreadsheet.value_api.writes == []
    finally:
        conn.close()


def test_sync_preserves_unmanaged_rows_and_cells_outside_managed_range(tmp_path):
    conn = make_database(tmp_path / "preserve.db")
    add_response(conn, "ORG-001", "CONFIRMED")
    managed = ["ORG-001"] + [""] * (len(HEADERS) - 1)
    sheet = FakeSheets([list(HEADERS), managed + ["user-owned column"] , ["CUSTOM", "manual row"]])
    try:
        result = sync_current_responses(conn, settings=settings(), drive_service=FakeDrive(), sheets_service=sheet)
        assert result.updated == 1 and result.inserted == 0
        assert sheet.spreadsheet.value_api.rows[1][-1] == "user-owned column"
        assert sheet.spreadsheet.value_api.rows[2] == ["CUSTOM", "manual row"]
        operation, arguments = sheet.spreadsheet.value_api.writes[0]
        assert operation == "batchUpdate"
        assert arguments["body"]["data"][0]["range"] == "'Responses'!A2:V2"
    finally:
        conn.close()


def test_malformed_header_or_unkeyed_data_aborts_before_writes(tmp_path):
    conn = make_database(tmp_path / "malformed.db")
    for rows in ((["Wrong header"],), (list(HEADERS), ["", "orphan data"])):
        sheets = FakeSheets(list(rows))
        try:
            with pytest.raises(SheetsDataError):
                sync_current_responses(conn, settings=settings(), drive_service=FakeDrive(), sheets_service=sheets)
            assert sheets.spreadsheet.value_api.writes == []
        finally:
            pass
    conn.close()


def test_wrong_folder_prevents_all_sheet_writes(tmp_path):
    conn = make_database(tmp_path / "folder.db")
    add_response(conn, "ORG-001", "CONFIRMED")
    sheets = FakeSheets([])
    try:
        with pytest.raises(SheetsConfigurationError, match="not in the designated Drive folder"):
            sync_current_responses(conn, settings=settings(), drive_service=FakeDrive(parents=["other"]), sheets_service=sheets)
        assert sheets.spreadsheet.value_api.writes == []
    finally:
        conn.close()


@pytest.mark.parametrize(
    "status, content, message",
    [(403, b"", "denied"), (404, b"", "not found"), (429, b"", "rate limit"),
     (403, b'{"reason":"rateLimitExceeded"}', "rate limit")],
)
def test_api_errors_are_sanitized_and_use_retries(tmp_path, status, content, message):
    provider_error = Exception("sensitive request body")
    provider_error.resp = type("Response", (), {"status": status})()
    provider_error.content = content

    class BrokenDrive(FakeDrive):
        def get(self, **kwargs):
            self.last_request = Request(error=provider_error)
            return self.last_request

    conn = make_database(tmp_path / "api-error.db")
    sheets = FakeSheets([])
    drive = BrokenDrive()
    try:
        with pytest.raises(SheetsApiError) as caught:
            sync_current_responses(conn, settings=settings(), drive_service=drive, sheets_service=sheets)
        assert "sensitive request body" not in str(caught.value)
        assert message in str(caught.value)
        assert drive.last_request.retry_count == MAX_RETRIES
        assert sheets.spreadsheet.value_api.writes == []
    finally:
        conn.close()


def test_missing_ids_fail_before_google_clients_are_used(tmp_path):
    conn = make_database(tmp_path / "config.db")
    try:
        with pytest.raises(SheetsConfigurationError, match="GOOGLE_DRIVE_FOLDER_ID"):
            sync_current_responses(conn, settings=settings(google_drive_folder_id=""), drive_service=FakeDrive(), sheets_service=FakeSheets([]))
    finally:
        conn.close()


def test_service_account_clients_use_scoped_credentials_without_network(tmp_path, monkeypatch):
    key_file = tmp_path / "synthetic-service-account.json"
    key_file.write_text("{}", encoding="utf-8")
    credential = object()
    observed = {}

    def make_credentials(filename, *, scopes):
        observed["filename"] = filename
        observed["scopes"] = scopes
        return credential

    def make_client(api, version, *, credentials, cache_discovery):
        observed.setdefault("clients", []).append((api, version, credentials, cache_discovery))
        return api

    monkeypatch.setattr(Credentials, "from_service_account_file", make_credentials)
    monkeypatch.setattr(discovery, "build", make_client)
    drive, sheets = build_google_clients(settings(google_service_account_file=str(key_file)))
    assert (drive, sheets) == ("drive", "sheets")
    assert set(observed["scopes"]) == {
        "https://www.googleapis.com/auth/drive.metadata.readonly",
        "https://www.googleapis.com/auth/spreadsheets",
    }
    assert all(client[2] is credential and client[3] is False for client in observed["clients"])


def test_read_only_client_uses_read_only_sheets_scope(tmp_path, monkeypatch):
    key_file = tmp_path / "synthetic-service-account.json"
    key_file.write_text("{}", encoding="utf-8")
    observed = {}
    monkeypatch.setattr(
        Credentials, "from_service_account_file",
        lambda filename, *, scopes: observed.setdefault("scopes", scopes) or object(),
    )
    monkeypatch.setattr(discovery, "build", lambda api, version, **kwargs: api)
    build_google_clients(settings(google_service_account_file=str(key_file)), read_only=True)
    assert SHEETS_READONLY_SCOPE in observed["scopes"]
    assert "https://www.googleapis.com/auth/spreadsheets" not in observed["scopes"]


def test_missing_service_account_file_is_safe(tmp_path):
    with pytest.raises(SheetsConfigurationError, match="file is unavailable"):
        build_google_clients(settings(google_service_account_file=str(tmp_path / "absent.json")))


def test_read_only_connection_check_validates_metadata_and_never_writes(tmp_path):
    credential = tmp_path / "service-account.json"
    credential.write_text("mock-only", encoding="utf-8")
    sheets = FakeSheets([list(HEADERS), ["ORG-001"] + [""] * (len(HEADERS) - 1)])
    result = check_google_connection(
        settings(google_service_account_file=str(credential)),
        drive_service=FakeDrive(), sheets_service=sheets,
    )
    assert result.worksheet_title == "Responses"
    assert result.worksheet_id == 42
    assert result.worksheet_status == "valid"
    assert result.keyed_row_count == 1
    assert sheets.spreadsheet.value_api.writes == []


def test_read_only_connection_check_allows_empty_sheet_and_rejects_bad_headers(tmp_path):
    credential = tmp_path / "service-account.json"
    credential.write_text("mock-only", encoding="utf-8")
    empty = FakeSheets([])
    result = check_google_connection(
        settings(google_service_account_file=str(credential)),
        drive_service=FakeDrive(), sheets_service=empty,
    )
    assert result.worksheet_status == "empty"
    assert result.keyed_row_count == 0
    assert empty.spreadsheet.value_api.writes == []
    wrong = FakeSheets([["unexpected"]])
    with pytest.raises(SheetsDataError, match="headers"):
        check_google_connection(
            settings(google_service_account_file=str(credential)),
            drive_service=FakeDrive(), sheets_service=wrong,
        )
    assert wrong.spreadsheet.value_api.writes == []


def test_connection_check_requires_readable_local_credential_path(tmp_path):
    with pytest.raises(SheetsConfigurationError, match="file is unavailable"):
        check_google_connection(
            settings(google_service_account_file=str(tmp_path / "missing.json")),
            drive_service=FakeDrive(), sheets_service=FakeSheets([]),
        )


def test_sync_preview_reports_plan_without_writes(tmp_path):
    conn = make_database(tmp_path / "preview.db")
    add_response(conn, "ORG-001", "CONFIRMED")
    sheets = FakeSheets([])
    try:
        preview = preview_current_responses(
            conn, settings=settings(), drive_service=FakeDrive(), sheets_service=sheets,
        )
        assert preview.worksheet_title == "Responses"
        assert preview.initialize_header is True
        assert (preview.inserted, preview.updated) == (1, 0)
        assert sheets.spreadsheet.value_api.writes == []
    finally:
        conn.close()


def test_preflight_cli_needs_no_database_and_reports_read_only(monkeypatch, capsys):
    from app.sheets import ConnectionCheck
    monkeypatch.setattr(
        check_sheets, "check_google_connection",
        lambda settings: ConnectionCheck("Demo", "Responses", 42, "empty", 0),
    )
    assert check_sheets.main() == 0
    output = capsys.readouterr().out
    assert "read-only" in output
    assert "No spreadsheet data was written" in output


def test_sync_cli_defaults_to_preview_and_requires_write_flag(tmp_path, monkeypatch, capsys):
    from app.sheets import SyncPreview
    path = tmp_path / "cli.sqlite"
    conn = make_database(path)
    conn.close()
    monkeypatch.setattr(sync_sheets, "load_settings", lambda: Settings(database_path=str(path)))
    monkeypatch.setattr(
        sync_sheets, "preview_current_responses",
        lambda conn, *, settings: SyncPreview("Demo", "Responses", 42, True, 1, 0, (), "a" * 64),
    )
    def forbidden_write(*args, **kwargs):
        raise AssertionError("default CLI path must not write")
    monkeypatch.setattr(sync_sheets, "sync_current_responses", forbidden_write)
    assert sync_sheets.main() == 0
    output = capsys.readouterr().out
    assert "Target worksheet: Responses" in output
    assert "Preview only" in output
    assert "Plan fingerprint:" in output
    assert "--expected-fingerprint" in output


@pytest.mark.parametrize("args", [["--confirm-write"], ["--expected-fingerprint", "a" * 64],
                                   ["--confirm-write", "--expected-fingerprint", "invalid"]])
def test_sync_cli_rejects_unconfirmed_or_invalid_fingerprint_before_database_access(args):
    with pytest.raises(SystemExit) as caught:
        sync_sheets.main(args)
    assert caught.value.code == 2


def test_cli_does_not_create_or_mutate_a_database_when_missing(tmp_path, monkeypatch):
    path = tmp_path / "missing.sqlite"
    monkeypatch.setattr(sync_sheets, "load_settings", lambda: Settings(database_path=str(path)))
    assert sync_sheets.main() == 2
    assert not path.exists()


def test_cli_reports_missing_google_configuration_without_network(tmp_path, monkeypatch, capsys):
    path = tmp_path / "ready.sqlite"
    conn = make_database(path)
    conn.close()
    before = path.read_bytes()
    monkeypatch.setattr(sync_sheets, "load_settings", lambda: Settings(database_path=str(path)))
    assert sync_sheets.main() == 1
    output = capsys.readouterr().err
    assert "GOOGLE_DRIVE_FOLDER_ID" in output
    assert path.read_bytes() == before
