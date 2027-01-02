"""Explicit single-message recovery using the existing Phase 5 retry policy."""
import argparse
from contextlib import closing
import sqlite3
import sys

from app import db
from app.agent.reprocessing import retry_failed
from app.backup import readonly, verify, BackupError
from app.config import load_settings


def preview_failed(path):
    """Read-only counts; never prints subjects, bodies, or private data."""
    with closing(readonly(path)) as conn:
        verify(conn)
        return conn.execute("SELECT COUNT(*) FROM emails WHERE processing_state='FAILED'").fetchone()[0]


def recover_one(conn, email_id, *, settings, client=None):
    if not settings.openai_api_key or not settings.openai_model:
        raise ValueError("OPENAI_CONFIGURATION_REQUIRED")
    return retry_failed(conn, email_id, settings=settings, client=client)


def main():
    parser = argparse.ArgumentParser(description="Uğursuz məktubların təhlükəsiz bərpası")
    parser.add_argument("--email-id", type=int)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--allow-openai", action="store_true")
    args = parser.parse_args()
    if args.apply != args.allow_openai or (args.apply and (args.email_id is None or args.email_id < 1)):
        parser.error("Bərpa üçün müsbət --email-id, --apply və --allow-openai birlikdə tələb olunur")
    if not args.apply and args.email_id is not None:
        parser.error("--email-id yalnız açıq bərpa əməliyyatı üçündür")
    settings = load_settings()
    path = db.resolve_db_path(settings.database_path)
    try:
        count = preview_failed(path)
        print(f"Uğursuz məktublar: {count}")
        if not args.apply:
            return 0
        if not settings.openai_api_key or not settings.openai_model:
            raise ValueError("OPENAI_CONFIGURATION_REQUIRED")
        with closing(db.connect(path)) as conn:
            result = recover_one(conn, args.email_id, settings=settings)
        print(f"Nəticə: {result.final_state}")
        return 1 if result.final_state == "FAILED" or result.action == "not_reprocessed" else 0
    except (BackupError, OSError, sqlite3.Error, ValueError, LookupError, db.DatabaseError):
        print("Bərpa dayandırıldı. Lokal konfiqurasiyanı və qeyd statusunu yoxlayın.", file=sys.stderr)
        return 2
    except Exception:
        print("Gözlənilməz bərpa xətası; lokal vəziyyəti yoxlayın.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
