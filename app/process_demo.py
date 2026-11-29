"""P5.13: process bootstrapped demo emails in provider timestamp order.

No fixture answers are read and no fake analyzer is exposed via the CLI.
"""
from collections import Counter
from datetime import datetime
import sqlite3
import sys

from app import db
from app.agent.contracts import IncomingEmailError, ProcessingResult
from app.agent.ingest import load_demo_emails
from app.agent.pipeline import IntegrationNotReadyError, create_dependencies, process_email
from app.config import load_settings


def run_demo(conn, *, dependencies=None, settings=None, client=None,
             emit=print) -> list[ProcessingResult]:
    """Process demo inputs once; client/dependency injection is for tests only."""
    if not db.list_organizations(conn):
        raise ValueError("Əvvəlcə python -m app.bootstrap icra edin.")
    settings = settings if settings is not None else load_settings()
    deps = dependencies if dependencies is not None else create_dependencies()
    emails = sorted(load_demo_emails(), key=lambda e: datetime.fromisoformat(e.received_at))
    if not settings.openai_api_key or not settings.openai_model:
        emit("OpenAI konfiqurasiya edilməyib. Analiz tələb edən yeni məktublar FAILED kimi qeydə alınacaq; əvvəlki nəticələr qorunacaq.")
    results = [process_email(e, conn=conn, dependencies=deps, settings=settings,
                             client=client) for e in emails]
    counts = Counter(r.final_state for r in results)
    emit(f"Demo məktublar: {len(results)}")
    for state in db.PROCESSING_STATES:
        emit(f"{state}: {counts[state]}")
    emit(f"Təkrar mesaj ID: {sum(r.action == 'DUPLICATE_MESSAGE_ID' for r in results)}")
    emit(f"Məzmun dublikatı: {counts['DUPLICATE_CONTENT']}")
    # Count actual persisted review state, including incomplete applied versions
    # that are still current; repeated CLI runs give the same review count.
    ids = {r.email_id for r in results}
    review_ids = {r.email_id for r in results if r.final_state == "NEEDS_REVIEW"}
    for row in conn.execute(
        "SELECT v.source_email_id FROM responses r JOIN response_versions v "
        "ON v.id = r.current_version_id WHERE v.needs_manual_review = 1"
    ):
        if row[0] in ids:
            review_ids.add(row[0])
    emit(f"Əl ilə yoxlanılacaq: {len(review_ids)}")
    return results


def main() -> int:
    settings = load_settings()
    path = db.resolve_db_path(settings.database_path)
    if not path.is_file():
        print("Əvvəlcə python -m app.bootstrap icra edin.", file=sys.stderr)
        return 2
    try:
        conn = db.connect(path)
        try:
            results = run_demo(conn, settings=settings)
        finally:
            conn.close()
    except IntegrationNotReadyError:
        print("Phase 5 inteqrasiyası hələ tamamlanmayıb.", file=sys.stderr)
        return 2
    except (sqlite3.Error, db.DatabaseError, IncomingEmailError, ValueError):
        print("Demo məktublar emal edilmədi. Baza və giriş məlumatlarını yoxlayın.", file=sys.stderr)
        return 2
    return 1 if any(r.final_state == "FAILED" for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
