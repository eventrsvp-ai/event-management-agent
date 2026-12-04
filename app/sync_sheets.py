"""Sync current SQLite organization responses to the configured Google Sheet."""

from __future__ import annotations

import sys
import sqlite3
import argparse

from app import db
from app.config import load_settings
from app.sheets import SheetsSyncError, preview_current_responses, sync_current_responses


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--confirm-write",
        action="store_true",
        help="authorize applying a previously reviewed plan (requires --expected-fingerprint)",
    )
    parser.add_argument("--expected-fingerprint", help="SHA-256 fingerprint from a prior preview")
    args = parser.parse_args(argv or [])
    if args.confirm_write and not args.expected_fingerprint:
        parser.error("--confirm-write requires --expected-fingerprint from a prior preview")
    if args.expected_fingerprint and not args.confirm_write:
        parser.error("--expected-fingerprint requires --confirm-write")
    if args.expected_fingerprint and (
        len(args.expected_fingerprint) != 64
        or any(char not in "0123456789abcdef" for char in args.expected_fingerprint)
    ):
        parser.error("--expected-fingerprint must be a 64-character lowercase SHA-256 hex value")
    settings = load_settings()
    path = db.resolve_db_path(settings.database_path)
    if not path.is_file():
        print("SQLite bazası tapılmadı; əvvəlcə konfiqurasiya edilmiş bazanı hazırlayın.", file=sys.stderr)
        return 2
    try:
        conn = db.connect(path)
        try:
            preview = preview_current_responses(conn, settings=settings)
            print(f"Target spreadsheet: {preview.spreadsheet_title}")
            print(f"Target worksheet: {preview.worksheet_title}")
            print(f"Worksheet ID: {preview.worksheet_id}")
            print(f"Header initialization required: {'yes' if preview.initialize_header else 'no'}")
            print(f"Planned rows: {preview.inserted} new, {preview.updated} updated")
            for action in preview.actions:
                fields = ", ".join(action.changed_fields) if action.changed_fields else "—"
                print(f"{action.action} row {action.target_row}: {action.organization_id} | {action.organization_name} | changed: {fields}")
            print(f"Plan fingerprint: {preview.fingerprint}")
            if not args.confirm_write:
                print("Preview only; no spreadsheet data was written. Re-run with --confirm-write --expected-fingerprint <fingerprint> after reviewing the plan.")
                return 0
            if preview.fingerprint != args.expected_fingerprint:
                print("The current plan differs from the approved fingerprint; no spreadsheet data was written.", file=sys.stderr)
                return 3
            result = sync_current_responses(
                conn, settings=settings, expected_fingerprint=args.expected_fingerprint,
            )
        finally:
            conn.close()
    except SheetsSyncError as exc:
        print(f"Google Sheets sinxronizasiyası alınmadı: {exc}", file=sys.stderr)
        return 1
    except (sqlite3.Error, db.DatabaseError):
        print("Google Sheets sinxronizasiyası alınmadı: SQLite bazası hazır deyil.", file=sys.stderr)
        return 1
    print(f"Sinxronizasiya tamamlandı: {result.inserted} yeni, {result.updated} yenilənmiş sətir.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
