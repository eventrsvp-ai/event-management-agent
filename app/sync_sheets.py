"""Sync current SQLite organization responses to the configured Google Sheet."""

from __future__ import annotations

import sys
import sqlite3

from app import db
from app.config import load_settings
from app.sheets import SheetsSyncError, sync_current_responses


def main() -> int:
    settings = load_settings()
    path = db.resolve_db_path(settings.database_path)
    if not path.is_file():
        print("SQLite bazası tapılmadı; əvvəlcə konfiqurasiya edilmiş bazanı hazırlayın.", file=sys.stderr)
        return 2
    try:
        conn = db.connect(path)
        try:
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
    raise SystemExit(main())
