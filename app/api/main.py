"""FastAPI application (D12).

Local start (from the project root, bound to localhost only):
    .venv\\Scripts\\python.exe -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000

Swagger UI: /docs · ReDoc: /redoc · OpenAPI JSON: /openapi.json
No authentication: local MVP only (D12). Do not expose publicly.
"""

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import hosting

from app.api.routes import (actions, analyzer, demo, health, organizations, processing,
                            review_actions)
from app.api.schemas.common import error_body

API_PREFIX = "/api/v1"

DESCRIPTION = """
**Tədbir İdarəetmə Agenti** üçün lokal HTTP API.

- Təşkilatlar SQLite bazasından oxunur (əvvəlcə `python -m app.bootstrap`).
- Demo məktublar sintetikdir; emal CLI ilə və ya `/api/v1/actions/process-demo-inbox` ilə başladılır.
- Dəvət siyahısı CSV-dən `/api/v1/actions/import-organizations` ilə yüklənə bilər.
- Emal nəticələri, məktublar və baxış növbəsi oxuma API-si ilə göstərilir (axtarış və filtrlərlə).
- Əl ilə baxış qərarları (`/api/v1/review/...`) yalnız lokal interfeysdən qəbul edilir:
  `X-Event-Agent-Request: 1` başlığı, JSON məzmun, başqa saytdan gələn `Origin` rədd edilir.
  Hər qərar yeni dəyişməz qeyd yaradır; köhnə versiyalar dəyişmir.
- `/analyze` yalnız AI analiz **təklifi** qaytarır; biznes qaydaları (Phase 5) tətbiq olunmur.
- Google Sheets inteqrasiyası hazırdır (Phase 6): sinxronizasiya yalnız ayrıca
  `python -m app.sync_sheets` əmri ilə, API-dən deyil.
- Gmail inteqrasiyası hələ yoxdur (Phase 9); indi yalnız sintetik demo məktublar emal olunur.
- Autentifikasiya yoxdur: yalnız lokal inkişaf üçün (`127.0.0.1`).
"""


def create_app(*, include_root: bool = True) -> FastAPI:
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
            {"name": "Əl ilə baxış", "description": "Təsdiq, düzəliş, təşkilata bağlama, qərar (Phase 7)."},
            {"name": "Əməliyyatlar", "description": "Dəvət siyahısının yüklənməsi və demo qutusunun emalı."},
        ],
    )
    application.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=hosting.allowed_hosts(),
    )
    for module in (health, organizations, demo, analyzer, processing, review_actions, actions):
        application.include_router(module.router, prefix=API_PREFIX)

    def is_review(request: Request) -> bool:
        return request.url.path.startswith(f"{API_PREFIX}/review/")

    def invalid_decision() -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": error_body(
            "INVALID_DECISION", "Sorğunun məlumatı yanlışdır və ya natamamdır.")})

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        """Review decisions answer in the shared Azerbaijani error format (design §10.2)."""
        if is_review(request):
            return invalid_decision()
        return await request_validation_exception_handler(request, exc)

    @application.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        """A body FastAPI cannot read (e.g. not UTF-8) is a 400 with English text; give review
        callers the same Azerbaijani INVALID_DECISION as for any other malformed body."""
        if is_review(request) and exc.status_code == 400 and isinstance(exc.detail, str):
            return invalid_decision()
        return await http_exception_handler(request, exc)

    if include_root:
        @application.get("/", include_in_schema=False)
        def root() -> dict:
            return {"service": health.SERVICE_NAME, "docs": "/docs", "redoc": "/redoc",
                    "openapi": "/openapi.json", "health": f"{API_PREFIX}/health"}

    return application


app = create_app()
