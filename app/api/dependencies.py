"""FastAPI dependencies. Tests override these with ``app.dependency_overrides``."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException

from app import db
from app.analyzer import AnalysisResult, EmailInput, analyze_email
from app.api.schemas.common import error_body
from app.config import Settings, load_settings

DEMO_EMAILS_PATH = db.PROJECT_ROOT / "data" / "demo" / "emails.json"

DATABASE_NOT_READY = error_body(
    "DATABASE_NOT_INITIALIZED",
    "Verilənlər bazası hazırlanmayıb. Əvvəlcə bu əmri işə salın: "
    "python -m app.bootstrap",
)

AnalyzerFn = Callable[[EmailInput, Settings], AnalysisResult]


def get_settings() -> Settings:
    return load_settings()


def database_path(settings: Settings) -> Path:
    return db.resolve_db_path(settings.database_path)


def database_ready(conn: sqlite3.Connection) -> bool:
    return conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION


def get_db(settings: Settings = Depends(get_settings)) -> Iterator[sqlite3.Connection]:
    """Read connection to an already bootstrapped database (never creates one)."""
    path = database_path(settings)
    if not path.is_file():
        raise HTTPException(status_code=503, detail=DATABASE_NOT_READY)
    conn = db.connect(path, any_thread=True)   # one request at a time; see db.connect
    try:
        if not database_ready(conn):
            raise HTTPException(status_code=503, detail=DATABASE_NOT_READY)
        yield conn
    finally:
        conn.close()


def get_optional_db(
    settings: Settings = Depends(get_settings),
) -> Iterator[sqlite3.Connection | None]:
    """Read an initialized database if present, without creating one."""
    path = database_path(settings)
    if not path.is_file():
        yield None
        return
    conn = db.connect(path, any_thread=True)   # one request at a time; see db.connect
    try:
        if not database_ready(conn):
            raise HTTPException(status_code=503, detail=DATABASE_NOT_READY)
        yield conn
    finally:
        conn.close()


def load_demo_emails(path: Path = DEMO_EMAILS_PATH) -> list[dict[str, Any]]:
    """Synthetic source emails only. ``expected_results.json`` is never read here."""
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def get_demo_emails() -> list[dict[str, Any]]:
    return load_demo_emails()


def _default_analyzer(email: EmailInput, settings: Settings) -> AnalysisResult:
    return analyze_email(email, settings=settings)


def get_analyzer() -> AnalyzerFn:
    return _default_analyzer
