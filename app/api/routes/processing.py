"""Read-only processing results and review queue endpoints."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from app import db, export
from app.agent import review
from app.api.dependencies import get_db
from app.api.schemas.common import ErrorResponse, error_body
from app.api.schemas.processing import (
    EmailReviewQueueItem,
    FailedEmailQueueItem,
    OrganizationReviewQueueItem,
    ProcessingLogEntry,
    ResponseCurrent,
    ResponseDetail,
    ResponseList,
    ResponseVersion,
    ReviewQueue,
    StoredEmailDetail,
    StoredEmailList,
    StoredEmailListItem,
)

router = APIRouter(tags=["Emal nəticələri"])

_DB_ERRORS = {
    503: {
        "model": ErrorResponse,
        "description": "Verilənlər bazası hazırlanmayıb.",
    }
}
_FILTER_ERRORS = {
    422: {"model": ErrorResponse, "description": "Filtr dəyəri yanlışdır."},
    **_DB_ERRORS,
}

MAX_QUERY_LENGTH = 200
_TRUE, _FALSE = {"true", "1"}, {"false", "0"}


def _invalid_filter(message: str) -> HTTPException:
    return HTTPException(status_code=422, detail=error_body("INVALID_FILTER", message))


def _search_text(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    if len(value) > MAX_QUERY_LENGTH:
        raise _invalid_filter(f"Axtarış mətni {MAX_QUERY_LENGTH} simvoldan uzun ola bilməz.")
    return value


def _choice(value: str | None, allowed: tuple[str, ...], name: str) -> str | None:
    if value is None or value == "":
        return None
    if value not in allowed:
        raise _invalid_filter(f"«{name}» filtri üçün dəyər yanlışdır.")
    return value


def _single_filters(request: Request) -> None:
    """A repeated filter (``?state=A&state=B``) is a client error, not "the last one wins"."""
    repeated = sorted({key for key, _ in request.query_params.multi_items()
                       if len(request.query_params.getlist(key)) > 1})
    if repeated:
        raise _invalid_filter(f"«{repeated[0]}» filtri yalnız bir dəfə göstərilə bilər.")


def _flag(value: str | None, name: str) -> bool | None:
    if value is None or value == "":
        return None
    folded = value.strip().lower()
    if folded in _TRUE:
        return True
    if folded in _FALSE:
        return False
    raise _invalid_filter(f"«{name}» filtri yalnız true və ya false ola bilər.")


@router.get(
    "/responses",
    response_model=ResponseList,
    responses=_FILTER_ERRORS,
    dependencies=[Depends(_single_filters)],
    summary="Cari cavablar",
    description="Cavabı olan təşkilatlar üçün cari cavab versiyasını və emal bayraqlarını qaytarır. "
                "Filtrlər: `q` (təşkilat ID-si və ya adı), `status`, `needs_review` "
                "(təşkilat səviyyəsində bayraq), `version_review` (cari versiyanın öz səbəbləri).",
)
def list_responses(
    q: str | None = Query(None, description="Təşkilat ID-si və ya adında axtarış."),
    status: str | None = Query(None, description="CONFIRMED, REJECTED, PARTIAL, NEEDS_REVIEW"),
    needs_review: str | None = Query(None, description="true / false"),
    version_review: str | None = Query(None, description="true / false"),
    conn: sqlite3.Connection = Depends(get_db),
) -> ResponseList:
    rows = db.search_current_responses(
        conn,
        query=_search_text(q),
        status=_choice(status, db.RESPONSE_STATUSES, "status"),
        needs_review=_flag(needs_review, "needs_review"),
        version_review=_flag(version_review, "version_review"),
    )
    items = [ResponseCurrent.model_validate(row) for row in rows]
    return ResponseList(total=len(items), items=items)


EXPORT_FILENAME = "tedbir-istirakcilar.csv"


# Registered before /responses/{organization_id} so "export.csv" is never read as an ID.
@router.get(
    "/responses/export.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}, "description": "UTF-8 (BOM) CSV faylı."},
               **_DB_ERRORS},
    summary="İştirakçılar cədvəli (CSV)",
    description="Hər dəvət olunmuş təşkilat üçün bir sətir; cavabı olmayan təşkilat "
                "«Cavab gözlənilir» kimi göstərilir. Formula kimi oxuna biləcək xanalar "
                "qabağına `'` əlavə edilməklə qorunur. Məktub mətni daxil edilmir.",
)
def export_responses(conn: sqlite3.Connection = Depends(get_db)) -> Response:
    return Response(
        content=export.participants_csv(conn).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{EXPORT_FILENAME}"',
                 "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get(
    "/responses/{organization_id}",
    response_model=ResponseDetail,
    responses={
        404: {"model": ErrorResponse, "description": "Təşkilatın cari cavabı tapılmadı."},
        **_DB_ERRORS,
    },
    summary="Təşkilatın cavabı və tarixçəsi",
    description="Təşkilatın cari cavabını və bütün dəyişməz cavab versiyalarını qaytarır.",
)
def get_response(
    organization_id: str,
    conn: sqlite3.Connection = Depends(get_db),
) -> ResponseDetail:
    current = db.get_current_response(conn, organization_id)
    if current is None:
        if db.get_organization(conn, organization_id) is None:
            raise HTTPException(
                status_code=404,
                detail=error_body("ORGANIZATION_NOT_FOUND", "Təşkilat tapılmadı."),
            )
        raise HTTPException(
            status_code=404,
            detail=error_body("RESPONSE_NOT_FOUND", "Təşkilatın qeydə alınmış cavabı tapılmadı."),
        )
    history = db.get_response_history(conn, organization_id)
    return ResponseDetail(
        current=ResponseCurrent.model_validate(current),
        history=[ResponseVersion.model_validate(version) for version in history],
    )


@router.get(
    "/emails",
    response_model=StoredEmailList,
    responses=_FILTER_ERRORS,
    dependencies=[Depends(_single_filters)],
    summary="Emal edilmiş məktublar",
    description="Bazadakı məktubları emal vəziyyəti ilə qaytarır; siyahıda məktubun mətni yoxdur. "
                "Filtrlər: `q` (göndərən, mövzu, məktub ID-si), `state`, `matched`, "
                "`reason` (yoxlama gözləyən məktubun cari səbəbi).",
)
def list_emails(
    q: str | None = Query(None, description="Göndərən, mövzu və ya məktub ID-sində axtarış."),
    state: str | None = Query(None, description="Emal vəziyyəti, məsələn NEEDS_REVIEW."),
    matched: str | None = Query(None, description="true / false"),
    reason: str | None = Query(None, description="Yoxlama səbəbi, məsələn ORGANIZATION_NOT_MATCHED."),
    conn: sqlite3.Connection = Depends(get_db),
) -> StoredEmailList:
    rows = db.search_emails(
        conn,
        query=_search_text(q),
        processing_state=_choice(state, db.PROCESSING_STATES, "state"),
        matched=_flag(matched, "matched"),
        review_reason=_choice(reason, db.REVIEW_REASONS, "reason"),
    )
    items = [StoredEmailListItem.model_validate(row) for row in rows]
    return StoredEmailList(total=len(items), items=items)


@router.get(
    "/emails/{email_id}",
    response_model=StoredEmailDetail,
    responses={
        404: {"model": ErrorResponse, "description": "Məktub tapılmadı."},
        **_DB_ERRORS,
    },
    summary="Məktub və emal jurnalı",
    description="Saxlanmış məktubu və təhlükəsiz emal jurnalı metadatasını qaytarır. "
                "AI çıxışı və texniki xəta detalları daxil edilmir.",
)
def get_email(
    email_id: int,
    conn: sqlite3.Connection = Depends(get_db),
) -> StoredEmailDetail:
    row = db.get_email(conn, email_id)
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=error_body("EMAIL_NOT_FOUND", "Məktub tapılmadı."),
        )
    email = {
        "email_id": row["id"],
        "source": row["source"],
        "provider_message_id": row["provider_message_id"],
        "rfc_message_id": row["rfc_message_id"],
        "thread_id": row["thread_id"],
        "sender_email": row["sender_email_normalized"],
        "subject": row["subject"],
        "received_at": row["received_at"],
        "duplicate_of_email_id": row["duplicate_of_email_id"],
        "matched_organization_id": row["matched_organization_id"],
        "match_method": row["match_method"],
        "processing_state": row["processing_state"],
        "body": row["body"],
        "processing_logs": [
            ProcessingLogEntry(
                log_id=log["id"],
                step=log["step"],
                result=log["result"],
                created_at=log["created_at"],
            )
            for log in db.get_processing_logs(conn, email_id)
        ],
    }
    return StoredEmailDetail.model_validate(email)


@router.get(
    "/review-queue",
    response_model=ReviewQueue,
    responses=_DB_ERRORS,
    summary="Əl ilə baxış növbəsi",
    description="Baxış tələb edən məktubları, cavabları və uğursuz emalları yalnız oxuma rejimində qaytarır.",
)
def get_review_queue(conn: sqlite3.Connection = Depends(get_db)) -> ReviewQueue:
    email_items = [
        EmailReviewQueueItem.model_validate(item)
        for item in review.get_email_review_queue(conn)
    ]
    organization_items = [
        OrganizationReviewQueueItem.model_validate(item)
        for item in review.get_organization_review_queue(conn)
    ]
    failed_items = [
        FailedEmailQueueItem.model_validate(item)
        for item in review.get_failed_email_queue(conn)
    ]
    return ReviewQueue(
        total=len(email_items) + len(organization_items) + len(failed_items),
        emails=email_items,
        organizations=organization_items,
        failed=failed_items,
    )
