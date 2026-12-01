"""FastAPI application (D12).

Local start (from the project root, bound to localhost only):
    .venv\\Scripts\\python.exe -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000

Swagger UI: /docs · ReDoc: /redoc · OpenAPI JSON: /openapi.json
No authentication: local MVP only (D12). Do not expose publicly.
"""

from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.routes import analyzer, demo, health, organizations, processing

API_PREFIX = "/api/v1"

DESCRIPTION = """
**Tədbir İdarəetmə Agenti** üçün lokal HTTP API.

- Təşkilatlar SQLite bazasından oxunur (əvvəlcə `python -m app.bootstrap`).
- Demo məktublar sintetikdir; emal CLI vasitəsilə başladılır.
- Emal nəticələri, məktublar və baxış növbəsi yalnız oxuma API-si ilə göstərilir.
- `/analyze` yalnız AI analiz **təklifi** qaytarır; biznes qaydaları (Phase 5) tətbiq olunmur.
- Autentifikasiya yoxdur: yalnız lokal inkişaf üçün (`127.0.0.1`). Gmail və Google Sheets
  inteqrasiyası hələ hazır deyil.
"""


def create_app() -> FastAPI:
    application = FastAPI(
        title="Tədbir İdarəetmə Agenti API",
        version=health.API_VERSION,
        description=DESCRIPTION,
        docs_url="/docs", redoc_url="/redoc", openapi_url="/openapi.json",
        openapi_tags=[
            {"name": "Sistem", "description": "API-nin vəziyyəti."},
            {"name": "Təşkilatlar", "description": "Dəvət olunmuş təşkilatlar (SQLite)."},
            {"name": "Demo e-poçtlar", "description": "Sintetik demo məktublar (yalnız oxuma)."},
            {"name": "Analiz", "description": "AI Email Analyzer (yalnız təklif)."},
            {"name": "Emal nəticələri", "description": "Saxlanmış emal nəticələri (yalnız oxuma)."},
        ],
    )
    application.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost"],
    )
    for module in (health, organizations, demo, analyzer, processing):
        application.include_router(module.router, prefix=API_PREFIX)

    @application.get("/", include_in_schema=False)
    def root() -> dict:
        return {"service": health.SERVICE_NAME, "docs": "/docs", "redoc": "/redoc",
                "openapi": "/openapi.json", "health": f"{API_PREFIX}/health"}

    return application


app = create_app()
