"""GET /api/v1/health"""

import sqlite3

from fastapi import APIRouter, Depends

from app import db
from app.api.dependencies import database_path, database_ready, get_settings
from app.api.schemas.health import DatabaseHealth, HealthResponse
from app.config import Settings

SERVICE_NAME = "Tədbir İdarəetmə Agenti API"
API_VERSION = "0.1.0"

router = APIRouter(tags=["Sistem"])


def _database_health(settings: Settings) -> DatabaseHealth:
    path = database_path(settings)
    if not path.is_file():  # the health check never creates a database
        return DatabaseHealth(available=False, organizations=None)
    try:
        conn = db.connect(path)
        try:
            if not database_ready(conn):
                return DatabaseHealth(available=False, organizations=None)
            return DatabaseHealth(available=True, organizations=len(db.list_organizations(conn)))
        finally:
            conn.close()
    except (sqlite3.Error, db.DatabaseError):
        return DatabaseHealth(available=False, organizations=None)


@router.get("/health", response_model=HealthResponse,
            summary="API-nin vəziyyəti",
            description="API-nin işlədiyini, verilənlər bazasının hazır olub-olmadığını və "
                        "OpenAI-nin konfiqurasiya edildiyini (açarı göstərmədən) qaytarır.")
def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(
        status="ok", service=SERVICE_NAME, version=API_VERSION,
        database=_database_health(settings),
        openai_configured=bool(settings.openai_api_key and settings.openai_model),
    )
