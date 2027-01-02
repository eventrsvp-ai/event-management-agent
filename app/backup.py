"""Local SQLite backup and non-destructive restore preparation (Phase 10).

No external requests, schema changes, overwrite of a database, or logging
of private data. Keep backup files in a protected local directory.
"""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import mkstemp

from app import db
from app.config import load_settings


class BackupError(RuntimeError):
    """Safe-to-display backup failure."""


def readonly(path):
    return sqlite3.connect(Path(path).resolve(strict=True).as_uri() + "?mode=ro",
                           uri=True, timeout=5)


def verify(conn):
    if conn.execute("PRAGMA user_version").fetchone()[0] != db.SCHEMA_VERSION:
        raise BackupError("BACKUP_SCHEMA_INVALID")
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not set(db.EXPECTED_TABLES) <= tables:
        raise BackupError("BACKUP_TABLES_MISSING")
    if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise BackupError("BACKUP_INTEGRITY_FAILED")
    if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise BackupError("BACKUP_FOREIGN_KEY_FAILED")


def copy_verified(source, destination):
    """Copy a consistent snapshot, verify, and publish without overwriting.

    SQLite online backup includes committed WAL contents. Publish a hard link
    to a verified temporary file in the destination directory; existing
    destinations (including symlinks) are never overwritten. Filesystems
    without hard links fail safely.
    """
    temporary = None
    try:
        source = Path(source).resolve(strict=True)
        destination = Path(destination).absolute()
        if not source.is_file() or destination.exists() or destination.is_symlink():
            raise BackupError("BACKUP_PATH_INVALID")
        if not destination.parent.is_dir():
            raise BackupError("BACKUP_DIRECTORY_REQUIRED")
        fd, temporary = mkstemp(prefix=".snapshot-", suffix=".sqlite", dir=destination.parent)
        os.close(fd)
        with closing(readonly(source)) as src, closing(sqlite3.connect(temporary)) as dst:
            verify(src)
            src.backup(dst, pages=128, sleep=0.05)
            dst.commit()
            verify(dst)
        os.chmod(temporary, 0o600)
        with open(temporary, "rb") as handle:
            os.fsync(handle.fileno())
        os.link(temporary, destination)
    except (OSError, sqlite3.Error, ValueError):
        raise BackupError("BACKUP_OPERATION_FAILED") from None
    finally:
        if temporary is not None:
            Path(temporary).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="SQLite ehtiyat nüsxəsi və yoxlanılmış bərpa")
    commands = parser.add_subparsers(dest="command", required=True)
    save = commands.add_parser("create")
    save.add_argument("--output", required=True)
    restore = commands.add_parser("restore-copy")
    restore.add_argument("--input", required=True)
    restore.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        source = db.resolve_db_path(load_settings().database_path) if args.command == "create" else args.input
        copy_verified(source, args.output)
    except BackupError as exc:
        print(f"Əməliyyat dayandırıldı: {exc}", file=sys.stderr)
        return 2
    print("Yoxlanılmış SQLite nüsxəsi yaradıldı. Mövcud baza dəyişdirilmədi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
