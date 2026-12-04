"""Read-only Google Drive and Sheets connection preflight."""

from __future__ import annotations

import sys

from app.config import load_settings
from app.sheets import SheetsSyncError, check_google_connection


def main() -> int:
    try:
        result = check_google_connection(load_settings())
    except SheetsSyncError as exc:
        print(f"Google Sheets preflight failed: {exc}", file=sys.stderr)
        return 1
    print("Google connection verified (read-only).")
    print(f"Spreadsheet: {result.spreadsheet_title or '(title unavailable)'}")
    print(f"Worksheet: {result.worksheet_title} (ID: {result.worksheet_id})")
    print(f"Worksheet structure: {result.worksheet_status}; keyed rows: {result.keyed_row_count}")
    print("No spreadsheet data was written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
