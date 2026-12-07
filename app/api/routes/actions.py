"""MVP action endpoints under ``/api/v1/actions/`` (requirements 1 and 2).

* ``POST /actions/import-organizations``: load the invitation list from CSV text
  (the organizer's upload). All-or-nothing, idempotent, same rules as
  ``python -m app.bootstrap --csv``.
* ``POST /actions/process-demo-inbox``: read the demo inbox and run every new
  email through the Phase 5 pipeline (same as ``python -m app.process_demo``),
  then optionally retry emails that failed before (e.g. AI rate limit).

Both use the same write protection as the manual review endpoints: custom
``X-Event-Agent-Request: 1`` header, JSON body, no foreign ``Origin``.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException

from app import db
from app.agent import load_demo_emails, process_email
from app.agent.contracts import IncomingEmailError
from app.agent.reprocessing import retry_all_failed
from app.api.dependencies import AnalyzerFn, get_analyzer, get_db, get_settings
from app.api.routes.review_actions import require_local_write
from app.api.schemas.actions import (ImportOrganizationsRequest, ImportOrganizationsResult,
                                     ProcessInboxRequest, ProcessInboxResult)
from app.api.schemas.common import ErrorResponse, error_body
from app.config import Settings
from app.web.invitation_csv import prepare_csv

_ERRORS = {
    403: {"model": ErrorResponse, "description": "Sorğu mənbəyi və ya başlığı yanlışdır."},
    415: {"model": ErrorResponse, "description": "Məzmun JSON deyil."},
    503: {"model": ErrorResponse, "description": "Verilənlər bazası hazırlanmayıb."},
}

router = APIRouter(prefix="/actions", tags=["Əməliyyatlar"],
                   dependencies=[Depends(require_local_write)], responses=_ERRORS)


@router.post("/import-organizations", response_model=ImportOrganizationsResult,
             responses={422: {"model": ErrorResponse, "description": "CSV yanlışdır."}},
             summary="Dəvət siyahısını CSV-dən yüklə",
             description="Bütün sətirlər yoxlanılır; bir səhv sətir olsa heç nə yazılmır. "
                         "Eyni təşkilat yenidən yüklənəndə dəyişməz qalır.")
def import_organizations(body: ImportOrganizationsRequest,
                         conn: sqlite3.Connection = Depends(get_db)) -> ImportOrganizationsResult:
    try:
        counts = db.import_organizations_text(conn, prepare_csv(body.csv_text))
    except db.OrganizationImportError as exc:
        raise HTTPException(status_code=422, detail=error_body(
            "INVALID_ORGANIZATION_CSV", f"CSV qəbul edilmədi: {exc}")) from None
    return ImportOrganizationsResult(inserted=counts["inserted"], unchanged=counts["unchanged"],
                                     total=len(db.list_organizations(conn)))


@router.post("/process-demo-inbox", response_model=ProcessInboxResult,
             responses={409: {"model": ErrorResponse, "description": "Təşkilat siyahısı boşdur."}},
             summary="Demo qutusunu oxu və emal et",
             description="Yeni demo məktubları qəbul edir və AI ilə emal edir; artıq qəbul "
                         "edilmiş məktublar təkrar yazılmır. AI konfiqurasiya edilməyibsə yeni "
                         "məktublar «Alınmadı» vəziyyətində qalır və sonra yenidən yoxlanıla bilər.")
def process_demo_inbox(body: ProcessInboxRequest,
                       conn: sqlite3.Connection = Depends(get_db),
                       settings: Settings = Depends(get_settings),
                       analyzer_fn: AnalyzerFn = Depends(get_analyzer)) -> ProcessInboxResult:
    if not db.list_organizations(conn):
        raise HTTPException(status_code=409, detail=error_body(
            "NO_ORGANIZATIONS", "Əvvəlcə dəvət siyahısını yükləyin."))
    try:
        emails = sorted(load_demo_emails(), key=lambda e: datetime.fromisoformat(e.received_at))
    except IncomingEmailError:
        raise HTTPException(status_code=500, detail=error_body(
            "DEMO_INBOX_UNREADABLE", "Demo qutusu oxunmadı.")) from None

    def analyzer(email_input, *, settings):
        return analyzer_fn(email_input, settings)

    known = {row[0] for row in conn.execute(
        "SELECT provider_message_id FROM emails WHERE source = 'demo'")}
    results = []
    if body.retry_failed:
        results += retry_all_failed(conn, settings=settings, analyzer=analyzer, source="demo")
    retried = sum(r.action != "not_reprocessed" for r in results)
    results = [r for r in results if r.action != "not_reprocessed"]
    new = [e for e in emails if e.provider_message_id not in known]
    results += [process_email(e, conn=conn, settings=settings, analyzer=analyzer) for e in new]
    return ProcessInboxResult(
        emails_in_inbox=len(emails), new_emails=len(new), retried=retried,
        states=dict(Counter(r.final_state for r in results)),
        ai_configured=bool(settings.openai_api_key and settings.openai_model))
