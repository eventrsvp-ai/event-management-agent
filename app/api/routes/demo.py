"""GET /api/v1/demo/emails[/{provider_message_id}] — synthetic source emails only.

Reads ``data/demo/emails.json``. Expected results (the test oracle) are never
exposed. The processed flag reflects whether any source email is stored in
SQLite; these GET endpoints do not insert or process emails.
"""

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import get_demo_emails, get_optional_db
from app.api.schemas.common import ErrorResponse, error_body
from app.api.schemas.demo import DemoEmail, DemoEmailList

router = APIRouter(prefix="/demo/emails", tags=["Demo e-poçtlar"])


@router.get("", response_model=DemoEmailList,
            summary="Sintetik demo məktublar",
            description="10 sintetik demo məktubun mənbə məlumatlarını qaytarır. "
                        "`processed` ən azı bir demo məktub üçün faktiki emal addımının "
                        "bazada qeydə alındığını "
                        "göstərir; gözlənilən nəticələr göstərilmir.")
def list_demo_emails(
    emails: list[dict[str, Any]] = Depends(get_demo_emails),
    conn: sqlite3.Connection | None = Depends(get_optional_db),
) -> DemoEmailList:
    items = [DemoEmail.model_validate(email) for email in emails]
    processed = False
    if conn is not None and emails:
        provider_ids = [email["provider_message_id"] for email in emails]
        placeholders = ", ".join("?" for _ in provider_ids)
        row = conn.execute(
            f"SELECT EXISTS (SELECT 1 FROM emails e "
            f"JOIN processing_logs l ON l.email_id = e.id "
            f"WHERE e.source = 'demo' AND e.provider_message_id IN ({placeholders}) "
            f"AND l.step <> 'STATE_CHANGE')",
            provider_ids,
        ).fetchone()
        processed = bool(row[0])
    return DemoEmailList(total=len(items), processed=processed, items=items)


@router.get("/{provider_message_id}", response_model=DemoEmail,
            responses={404: {"model": ErrorResponse, "description": "Demo məktub tapılmadı."}},
            summary="Bir demo məktub",
            description="Demo məktubu ID-yə görə qaytarır (məsələn, demo-001).")
def get_demo_email(provider_message_id: str,
                   emails: list[dict[str, Any]] = Depends(get_demo_emails)) -> DemoEmail:
    for email in emails:
        if email.get("provider_message_id") == provider_message_id:
            return DemoEmail.model_validate(email)
    raise HTTPException(status_code=404,
                        detail=error_body("DEMO_EMAIL_NOT_FOUND", "Demo məktub tapılmadı."))
