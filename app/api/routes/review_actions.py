"""Phase 7 (#40) manual review write endpoints under ``/api/v1/review/``.

Routes stay thin: every rule lives in ``app/agent/manual_review.py``.

Write protection (design §10.1, P7-5), in addition to the loopback binding and
``TrustedHostMiddleware``:
* an ``Origin`` header, if present, must be the local Streamlit app;
* the custom header ``X-Event-Agent-Request: 1`` is required (a cross-site page
  cannot add it without a CORS preflight, and CORS is never enabled);
* the body must be JSON.
"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request

from app import hosting
from app.agent import manual_review
from app.agent.manual_review import ManualReviewError
from app.api.dependencies import get_db
from app.api.schemas.common import ErrorResponse, error_body
from app.api.schemas.processing import ResponseCurrent, StoredEmail
from app.api.schemas.review import ApproveRequest, CorrectRequest, MatchRequest, ResolveRequest

REQUEST_HEADER = "X-Event-Agent-Request"
UI_PORT = 8501  # Streamlit default; the UI calls the API server-to-server without Origin
ALLOWED_ORIGINS = frozenset({f"http://127.0.0.1:{UI_PORT}", f"http://localhost:{UI_PORT}"})


def require_local_write(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is not None and origin not in ALLOWED_ORIGINS | hosting.public_origins():
        raise HTTPException(status_code=403, detail=error_body(
            "ORIGIN_NOT_ALLOWED", "Bu sorğu icazə verilməyən mənbədən gəlib."))
    if request.headers.get(REQUEST_HEADER) != "1":
        raise HTTPException(status_code=403, detail=error_body(
            "MISSING_REQUEST_HEADER", "Sorğu tətbiqin öz interfeysindən göndərilməlidir."))
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(status_code=415, detail=error_body(
            "UNSUPPORTED_MEDIA_TYPE", "Sorğunun məzmunu JSON formatında olmalıdır."))


_ERRORS = {
    403: {"model": ErrorResponse, "description": "Sorğu mənbəyi və ya başlığı yanlışdır."},
    404: {"model": ErrorResponse, "description": "Təşkilat, cavab, məktub və ya versiya tapılmadı."},
    409: {"model": ErrorResponse, "description": "Məlumat dəyişib və ya qərar artıq verilib."},
    415: {"model": ErrorResponse, "description": "Məzmun JSON deyil."},
    422: {"model": ErrorResponse, "description": "Qərar qaydalara uyğun deyil."},
    503: {"model": ErrorResponse, "description": "Verilənlər bazası hazırlanmayıb."},
}

router = APIRouter(prefix="/review", tags=["Əl ilə baxış"],
                   dependencies=[Depends(require_local_write)], responses=_ERRORS)


def _http(error: ManualReviewError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error_body(error.code, error.message))


def _email(row: dict) -> StoredEmail:
    return StoredEmail.model_validate({
        "email_id": row["id"], "source": row["source"],
        "provider_message_id": row["provider_message_id"], "rfc_message_id": row["rfc_message_id"],
        "thread_id": row["thread_id"], "sender_email": row["sender_email_normalized"],
        "subject": row["subject"], "received_at": row["received_at"],
        "duplicate_of_email_id": row["duplicate_of_email_id"],
        "matched_organization_id": row["matched_organization_id"],
        "match_method": row["match_method"], "processing_state": row["processing_state"],
    })


@router.post("/responses/{organization_id}/approve", response_model=ResponseCurrent,
             summary="Cavabı təsdiqlə",
             description="Cari məlumatı düzgün sayır: eyni məlumatla yeni əl ilə versiya yaradılır, "
                         "mühakimə səbəbləri silinir, məlumatdan gələn səbəblər yenidən hesablanır.")
def approve(organization_id: str, body: ApproveRequest,
            conn: sqlite3.Connection = Depends(get_db)) -> ResponseCurrent:
    try:
        result = manual_review.approve(conn, organization_id,
                                       expected_version_id=body.expected_version_id)
    except ManualReviewError as error:
        raise _http(error) from None
    return ResponseCurrent.model_validate(result)


@router.post("/responses/{organization_id}/correct", response_model=ResponseCurrent,
             summary="Cavaba düzəliş et",
             description="Yoxlanmış məlumatla yeni əl ilə versiya yaradır. Əvvəlki versiyalar dəyişmir.")
def correct(organization_id: str, body: CorrectRequest,
            conn: sqlite3.Connection = Depends(get_db)) -> ResponseCurrent:
    data = body.model_dump(exclude={"expected_version_id"})
    try:
        result = manual_review.correct(conn, organization_id,
                                       expected_version_id=body.expected_version_id, data=data)
    except ManualReviewError as error:
        raise _http(error) from None
    return ResponseCurrent.model_validate(result)


@router.post("/emails/{email_id}/match", response_model=StoredEmail,
             summary="Məktubu təşkilata bağla",
             description="Uyğunlaşmamış məktubu mövcud dəvət olunmuş təşkilata bir dəfəlik bağlayır.")
def match(email_id: int, body: MatchRequest,
          conn: sqlite3.Connection = Depends(get_db)) -> StoredEmail:
    try:
        row = manual_review.manual_match(conn, email_id, body.organization_id)
    except ManualReviewError as error:
        raise _http(error) from None
    return _email(row)


@router.post("/emails/{email_id}/resolve", response_model=StoredEmail,
             summary="Məktub üzrə qərar ver",
             description="«NO_CHANGE»: məktub cavabı dəyişmir. «APPLIED»: məktubun məzmunu "
                         "göstərilən əl ilə versiya ilə tətbiq edilib (əlaqə yoxlanılır və saxlanılır).")
def resolve(email_id: int, body: ResolveRequest,
            conn: sqlite3.Connection = Depends(get_db)) -> StoredEmail:
    try:
        row = manual_review.resolve_email(conn, email_id, body.outcome,
                                          manual_version_id=body.manual_version_id)
    except ManualReviewError as error:
        raise _http(error) from None
    return _email(row)
