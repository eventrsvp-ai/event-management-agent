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
        help="apply the displayed synchronization plan to the configured worksheet",
    )
    args = parser.parse_args(argv or [])
    settings = load_settings()
    path = db.resolve_db_path(settings.database_path)
    if not path.is_file():
        print("SQLite bazası tapılmadı; əvvəlcə konfiqurasiya edilmiş bazanı hazırlayın.", file=sys.stderr)
        return 2
    try:
        conn = db.connect(path)
        try:
            preview = preview_current_responses(conn, settings=settings)
            print(f"Target worksheet: {preview.worksheet_title}")
            print(f"Header initialization required: {'yes' if preview.initialize_header else 'no'}")
            print(f"Planned rows: {preview.inserted} new, {preview.updated} updated")
            if not args.confirm_write:
                print("Preview only; no spreadsheet data was written. Re-run with --confirm-write after reviewing this target and plan.")
                return 0
            result = sync_current_responses(conn, settings=settings)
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
