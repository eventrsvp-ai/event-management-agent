"""GET /api/v1/demo/emails[/{provider_message_id}] — synthetic source emails only.

Reads ``data/demo/emails.json``. Expected results (the test oracle) are never
exposed. Nothing is inserted into SQLite and nothing is processed.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import get_demo_emails
from app.api.schemas.common import ErrorResponse, error_body
from app.api.schemas.demo import DemoEmail, DemoEmailList

router = APIRouter(prefix="/demo/emails", tags=["Demo e-poçtlar"])


@router.get("", response_model=DemoEmailList,
            summary="Sintetik demo məktublar",
            description="10 sintetik demo məktubun mənbə məlumatlarını qaytarır. Məktublar "
                        "emal edilmir və bazaya yazılmır; gözlənilən nəticələr göstərilmir.")
def list_demo_emails(emails: list[dict[str, Any]] = Depends(get_demo_emails)) -> DemoEmailList:
    items = [DemoEmail.model_validate(email) for email in emails]
    return DemoEmailList(total=len(items), items=items)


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
