"""Local workspace actions. Reuse the approved importer, AI and Sheets services."""
from dataclasses import asdict
from contextlib import closing
from pathlib import Path
import sqlite3
from datetime import datetime, timezone
from threading import Lock
from fastapi import APIRouter, Depends, HTTPException
from app import db, sheets
from app.web.invitation_csv import prepare_csv
from app.config import Settings
from app.analyzer import EmailInput
from app.gemini_native import is_gemini, user_message
from app.api.dependencies import get_db, get_settings, get_analyzer, AnalyzerFn
from app.api.routes.review_actions import require_local_write
from app.api.schemas.actions import ImportOrganizationsRequest
from app.api.schemas.common import error_body

router = APIRouter(prefix='/workspace', tags=['İş sahəsi'])
write = [Depends(require_local_write)]
_check_lock = Lock()

def fail(code, message, status=422):
    raise HTTPException(status, detail=error_body(code, message))

@router.post('/csv-preview', dependencies=write)
def csv_preview(body: ImportOrganizationsRequest, conn=Depends(get_db)):
    # A true dry run in a temporary, in-memory copy: same validation, same
    # conflict rules and no writes to the original database.
    with closing(sqlite3.connect(':memory:')) as scratch:
        scratch.row_factory = sqlite3.Row
        scratch.execute('PRAGMA foreign_keys=ON')
        conn.backup(scratch)
        try:
            counts = db.import_organizations_text(scratch, prepare_csv(body.csv_text))
        except db.OrganizationImportError as exc:
            fail('INVALID_ORGANIZATION_CSV', f'CSV qəbul edilmədi: {exc}')
        total = len(db.list_organizations(scratch))
    return {**counts, 'total': total, 'written': False}

@router.post('/csv-import', dependencies=write)
def csv_import(body: ImportOrganizationsRequest, conn=Depends(get_db)):
    try:
        counts = db.import_organizations_text(conn, prepare_csv(body.csv_text))
    except db.OrganizationImportError as exc:
        fail('INVALID_ORGANIZATION_CSV', f'CSV qəbul edilmədi: {exc}')
    return {**counts, 'total':len(db.list_organizations(conn))}

@router.get('/integrations')
def integrations(settings: Settings=Depends(get_settings)):
    import importlib.util
    google_file = sheets.credential_file(settings)
    google = bool(google_file and settings.google_drive_folder_id and settings.google_sheet_id)
    return {'ai': {'configured': bool(settings.openai_api_key and settings.openai_model),
                   'model': settings.openai_model or None,
                   'provider': 'Google Gemini' if is_gemini(settings) else 'OpenAI-compatible',
                   'sdk_available': is_gemini(settings) or importlib.util.find_spec('openai') is not None},
            'sheets': {'configured': google, 'file_available': bool(google_file and Path(google_file).expanduser().is_file()), 'auth_mode': 'service_account' if settings.google_service_account_file else 'oauth'},
            'gmail': {'available': True, 'configured': gmail_local.configured(settings), 'file_available': bool(settings.gmail_authorized_user_file and Path(settings.gmail_authorized_user_file).expanduser().is_file()), 'reason': 'Yalnız icazəli test hesabı və xüsusi tədbir label-i. Canlı bağlantı ayrıca yoxlanmalıdır.'}}

@router.post('/check-ai', dependencies=write)
def check_ai(settings: Settings=Depends(get_settings), analyzer: AnalyzerFn=Depends(get_analyzer)):
    # Only synthetic data; never sends a real participant email, never writes DB.
    if not _check_lock.acquire(blocking=False): fail('CHECK_BUSY','Yoxlama artıq icra olunur.',409)
    try:
        result = analyzer(EmailInput(subject='Synthetic connectivity test', body='Our organization cannot attend the event due to workload.'), settings)
        if not result.ok: fail(result.error_code or 'AI_ERROR',user_message(result) if is_gemini(settings) else (result.error_message or 'AI yoxlaması alınmadı.'),503)
        return {'ok':True,'model':result.model,'status':result.output.get('status'),'checked_at':datetime.now(timezone.utc).isoformat()}
    finally: _check_lock.release()

@router.post('/check-sheets', dependencies=write)
def check_sheets(settings: Settings=Depends(get_settings)):
    if not _check_lock.acquire(blocking=False): fail('CHECK_BUSY','Yoxlama artıq icra olunur.',409)
    try:
        try: result = sheets.check_google_connection(settings)
        except sheets.SheetsSyncError as exc: fail('SHEETS_CHECK_FAILED', str(exc),503)
        return {**asdict(result),'checked_at':datetime.now(timezone.utc).isoformat(),'written':False}
    finally: _check_lock.release()

@router.post('/sheets-preview', dependencies=write)
def sheets_preview(conn=Depends(get_db), settings: Settings=Depends(get_settings)):
    if not _check_lock.acquire(blocking=False): fail('CHECK_BUSY','Yoxlama artıq icra olunur.',409)
    try:
        try:
            drive, sheet = sheets.build_google_clients(settings, read_only=True)
            p = sheets.preview_current_responses(conn, settings=settings, drive_service=drive,sheets_service=sheet)
        except sheets.SheetsSyncError as exc: fail('SHEETS_PREVIEW_FAILED',str(exc),503)
        return {'spreadsheet_title':p.spreadsheet_title,'worksheet_title':p.worksheet_title,'inserted':p.inserted,'updated':p.updated,'fingerprint':p.fingerprint,'written':False,'actions':[{'organization_id':a.organization_id,'organization_name':a.organization_name,'action':a.action,'target_row':a.target_row,'changed_fields':a.changed_fields} for a in p.actions]}
    finally: _check_lock.release()

# Same process-level lock for UI batch and individual retries. Existing API and
# CLI remain available; do not run those concurrently against the same DB.
from app.api.routes.actions import process_demo_inbox
from app.api.schemas.actions import ProcessInboxRequest
from app.agent.reprocessing import retry_failed
from app.analyzer import openai
_processing_lock = Lock()

def require_ai(settings):
    if not settings.openai_api_key or not settings.openai_model or (openai is None and not is_gemini(settings)):
        fail('AI_NOT_CONFIGURED','AI açarı, model və SDK tələb olunur.',503)

@router.post('/process-demo', dependencies=write)
def process_demo(body: ProcessInboxRequest, conn=Depends(get_db), settings: Settings=Depends(get_settings), analyzer: AnalyzerFn=Depends(get_analyzer)):
    require_ai(settings)
    if not _processing_lock.acquire(blocking=False): fail('PROCESSING_BUSY','Məktublar artıq emal olunur.',409)
    try: return process_demo_inbox(body, conn, settings, analyzer)
    finally: _processing_lock.release()

@router.post('/retry-email/{email_id}', dependencies=write)
def retry_email(email_id:int, conn=Depends(get_db), settings: Settings=Depends(get_settings), analyzer: AnalyzerFn=Depends(get_analyzer)):
    require_ai(settings)
    if not _processing_lock.acquire(blocking=False): fail('PROCESSING_BUSY','Məktublar artıq emal olunur.',409)
    try:
        if not db.get_email(conn,email_id): fail('EMAIL_NOT_FOUND','Məktub tapılmadı.',404)
        result=retry_failed(conn,email_id,settings=settings,analyzer=lambda email, *, settings: analyzer(email,settings))
        if result.action=='not_reprocessed': fail('NOT_REPROCESSABLE','Bu məktubu təhlükəsiz şəkildə yenidən emal etmək mümkün deyil.',409)
        return asdict(result)
    finally: _processing_lock.release()

from app.web import gmail_local
from app.agent import process_email, load_demo_emails
from collections import Counter
from app.export import participants_csv
from tempfile import TemporaryDirectory
from fastapi.responses import Response

@router.post('/check-gmail', dependencies=write)
def check_gmail(settings: Settings=Depends(get_settings)):
    try: _,label=gmail_local.service(settings)
    except gmail_local.GmailLocalError as exc: fail('GMAIL_CHECK_FAILED',str(exc),503)
    return {'ok':True,'label':label['name'],'scope':'gmail.readonly','checked_at':datetime.now(timezone.utc).isoformat()}

@router.post('/process-gmail', dependencies=write)
def process_gmail(conn=Depends(get_db), settings: Settings=Depends(get_settings), analyzer: AnalyzerFn=Depends(get_analyzer)):
    require_ai(settings)
    if not db.list_organizations(conn): fail('NO_ORGANIZATIONS','Əvvəlcə dəvət siyahısını yükləyin.',409)
    if not _processing_lock.acquire(blocking=False): fail('PROCESSING_BUSY','Məktublar artıq emal olunur.',409)
    try:
        try: emails,skipped=gmail_local.read_event(settings)
        except gmail_local.GmailLocalError as exc: fail('GMAIL_READ_FAILED',str(exc),503)
        fresh=[e for e in emails if not db.get_email_by_provider_id(conn,'gmail',e.provider_message_id)]
        results=[process_email(e,conn=conn,settings=settings,analyzer=lambda email,*,settings:analyzer(email,settings)) for e in fresh]
        return {'read':len(emails),'new_emails':len(fresh),'skipped':skipped,'states':dict(Counter(r.final_state for r in results))}
    finally: _processing_lock.release()

@router.post('/demo-walkthrough', dependencies=write)
def demo_walkthrough():
    from app.web.walkthrough import run_walkthrough
    return run_walkthrough()

@router.post('/evaluate-ai', dependencies=write)
def evaluate_ai(settings: Settings=Depends(get_settings)):
    require_ai(settings)
    if not _processing_lock.acquire(blocking=False): fail('PROCESSING_BUSY','Başqa emal icra olunur.',409)
    try:
        from tests.phase8_evaluation import evaluate
        return evaluate(settings)
    finally: _processing_lock.release()
