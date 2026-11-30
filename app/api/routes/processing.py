"""Read-only processing results and review queue endpoints."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app import db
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


@router.get(
    "/responses",
    response_model=ResponseList,
    responses=_DB_ERRORS,
    summary="Cari cavablar",
    description="Cavabı olan təşkilatlar üçün cari cavab versiyasını və emal bayraqlarını qaytarır.",
)
def list_responses(conn: sqlite3.Connection = Depends(get_db)) -> ResponseList:
    items = [ResponseCurrent.model_validate(row) for row in db.list_current_responses(conn)]
    return ResponseList(total=len(items), items=items)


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
    responses=_DB_ERRORS,
    summary="Emal edilmiş məktublar",
    description="Bazadakı məktubları emal vəziyyəti ilə qaytarır; siyahıda məktubun mətni yoxdur.",
)
def list_emails(conn: sqlite3.Connection = Depends(get_db)) -> StoredEmailList:
    items = [StoredEmailListItem.model_validate(row) for row in db.list_emails(conn)]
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
