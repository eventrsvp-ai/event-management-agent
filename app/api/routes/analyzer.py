"""POST /api/v1/analyze — thin wrapper around the Phase 4 ``analyze_email``.

Returns the analyzer's proposal only. It does not match organizations, detect
duplicates, write to SQLite, change processing states, create response versions
or apply correction / additional-information rules (all Phase 5).
"""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.analyzer import CurrentResponseContext, EmailInput, KnownRepresentative
from app.api.dependencies import AnalyzerFn, get_analyzer, get_settings
from app.api.schemas.analyzer import AnalyzeError, AnalyzeRequest, AnalyzeResponse
from app.config import Settings

router = APIRouter(tags=["Analiz"])

# HTTP status for each analyzer error code (body is always AnalyzeResponse)
HTTP_STATUS_BY_ERROR = {
    "CONFIGURATION_MISSING": 503,
    "EMPTY_INPUT": 400,
    "INPUT_TOO_LONG": 400,
    "CONTEXT_TOO_LARGE": 400,
    "AUTHENTICATION_FAILED": 502,
    "RATE_LIMITED": 429,
    "TIMEOUT": 504,
    "CONNECTION_ERROR": 502,
    "BAD_REQUEST": 502,
    "API_ERROR": 502,
    "REFUSED": 422,
    "INCOMPLETE": 502,
    "INVALID_OUTPUT": 502,
}

_ERROR_DOC = {"model": AnalyzeResponse}


def _to_email_input(request: AnalyzeRequest) -> EmailInput:
    context = None
    if request.current_response_context is not None:
        context = CurrentResponseContext(representatives=tuple(
            KnownRepresentative(**rep.model_dump())
            for rep in request.current_response_context.representatives))
    return EmailInput(subject=request.subject, body=request.body, current_response_context=context)


@router.post(
    "/analyze", response_model=AnalyzeResponse,
    responses={400: {**_ERROR_DOC, "description": "Giriş məlumatı analiz üçün yararsızdır."},
               422: {"description": "Sorğunun formatı səhvdir və ya model imtina etdi (REFUSED)."},
               429: {**_ERROR_DOC, "description": "OpenAI sorğu limiti aşıldı."},
               502: {**_ERROR_DOC, "description": "OpenAI xətası və ya yararsız cavab."},
               503: {**_ERROR_DOC, "description": "OpenAI konfiqurasiya edilməyib."},
               504: {**_ERROR_DOC, "description": "OpenAI vaxtında cavab vermədi."}},
    summary="Bir məktubun AI analizi (yalnız təklif)",
    description="Göndərilən məktubu mövcud AI Email Analyzer ilə analiz edir və ARCHITECTURE "
                "§5.1 sxeminə uyğun təklifi qaytarır. Heç nə bazaya yazılmır, təşkilat "
                "uyğunlaşdırılmır, dublikat yoxlanılmır. OpenAI açarı olmadan "
                "CONFIGURATION_MISSING (503) qaytarılır.",
)
def analyze(request: AnalyzeRequest, settings: Settings = Depends(get_settings),
            analyzer: AnalyzerFn = Depends(get_analyzer)):
    result = analyzer(_to_email_input(request), settings)
    if result.ok:
        return AnalyzeResponse(ok=True, output=result.output, model=result.model,
                               request_id=result.request_id)
    # error_detail (technical) is intentionally not returned to API clients
    body = AnalyzeResponse(ok=False, error=AnalyzeError(code=result.error_code,
                                                        message=result.error_message),
                           model=result.model, request_id=result.request_id)
    return JSONResponse(status_code=HTTP_STATUS_BY_ERROR.get(result.error_code, 502),
                        content=body.model_dump())
