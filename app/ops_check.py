"""Offline, secret-safe preflight. Reports presence only, never credentials."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from app import db
from app.backup import BackupError, readonly, verify
from app.config import load_settings


def inspect(settings):
    ready = False
    state_counts = None
    try:
        with closing(readonly(db.resolve_db_path(settings.database_path))) as conn:
            verify(conn)
            state_counts = {state: 0 for state in db.PROCESSING_STATES}
            for state, count in conn.execute('SELECT processing_state, COUNT(*) FROM emails GROUP BY processing_state'):
                if state in state_counts:
                    state_counts[state] = count
            ready = True
    except (OSError, ValueError, sqlite3.Error, BackupError):
        pass
    def configured(*names):
        return all(bool(getattr(settings, name, "")) for name in names)
    def local_file(name):
        value = getattr(settings, name, "")
        return bool(value and Path(value).is_file())
    return {
        "database_verified": ready,
        "processing_state_counts": state_counts,
        "openai_configured": configured("openai_api_key", "openai_model"),
        "sheets_configured": configured("google_drive_folder_id", "google_sheet_id") and local_file("google_service_account_file"),
        "gmail_configured": configured("gmail_mailbox", "gmail_label_id") and local_file("gmail_token_file"),
        "live_verification": False,
    }


def main():
    parser = argparse.ArgumentParser(description="Lokal sistem hazırlığının yoxlanması")
    parser.parse_args()
    result = inspect(load_settings())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["database_verified"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
