"""Idempotent demo database bootstrap.

Usage (from the project root):
    .venv\\Scripts\\python.exe -m app.bootstrap
    .venv\\Scripts\\python.exe -m app.bootstrap --csv data/demo/invitations_200.csv

Initializes the existing SQLite schema (``db.init_db``) and imports the seven
demo organizations (``db.import_organizations``). Safe to run repeatedly.

It never ingests or processes the ten demo emails and never creates responses,
response versions or processing results. The separate Phase 5 processing CLI
is ``python -m app.process_demo``.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from app import db


@dataclass(frozen=True)
class BootstrapResult:
    database_path: Path
    inserted: int
    unchanged: int
    organizations_total: int


def run(db_path: str | Path | None = None, csv_path: str | Path | None = None) -> BootstrapResult:
    """Create the schema if needed and import the demo organizations."""
    path = db.resolve_db_path(db_path)
    conn = db.connect(path)
    try:
        db.init_db(conn)
        counts = db.import_organizations(conn, csv_path)
        total = len(db.list_organizations(conn))
    finally:
        conn.close()
    return BootstrapResult(database_path=path, inserted=counts["inserted"],
                           unchanged=counts["unchanged"], organizations_total=total)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.bootstrap",
                                     description="Bazanı hazırla və dəvət siyahısını yüklə.")
    parser.add_argument("--csv", dest="csv_path", default=None,
                        help="Dəvət siyahısı CSV faylı (standart: data/demo/organizations.csv)")
    args = parser.parse_args([] if argv is None else argv)
    try:
        result = run(csv_path=args.csv_path)
    except OSError as exc:
        print(f"Xəta: CSV faylı oxunmadı ({exc.filename}).", file=sys.stderr)
        return 1
    except db.DatabaseError as exc:
        print(f"Xəta: verilənlər bazası hazırlanmadı. {exc}", file=sys.stderr)
        return 1
    print(f"Verilənlər bazası: {result.database_path}")
    print(f"Təşkilatlar: {result.inserted} əlavə edildi, {result.unchanged} dəyişməz qaldı "
          f"(cəmi {result.organizations_total}).")
    print("Demo məktublar bazaya yazılmayıb və emal edilməyib; ayrıca Phase 5 CLI mövcuddur.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
