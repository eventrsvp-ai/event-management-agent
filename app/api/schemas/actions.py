"""Schemas for the MVP action endpoints (invitation import, demo inbox processing)."""

from pydantic import BaseModel, Field

MAX_CSV_CHARS = 2_000_000  # ~2 MB: far above 200 invitations, small enough to stay safe


class ImportOrganizationsRequest(BaseModel):
    csv_text: str = Field(max_length=MAX_CSV_CHARS,
                          description="CSV mətni: organization_id, organization_name, "
                                      "invited_contact_email, email_domain, invitation_thread_id.")


class ImportOrganizationsResult(BaseModel):
    inserted: int = Field(description="Yeni əlavə edilən təşkilatlar.")
    unchanged: int = Field(description="Bazada eyni ilə olan təşkilatlar.")
    total: int = Field(description="Yükləmədən sonra bazadakı təşkilatların sayı.")


class ProcessInboxRequest(BaseModel):
    retry_failed: bool = Field(default=True,
                               description="Əvvəl alınmayan (FAILED) məktubları bir dəfə yenidən yoxla.")


class ProcessInboxResult(BaseModel):
    emails_in_inbox: int = Field(description="Demo qutusundakı məktubların sayı.")
    new_emails: int = Field(description="Bu dəfə ilk dəfə qəbul edilən məktublar.")
    retried: int = Field(description="Yenidən yoxlanılan alınmamış məktublar.")
    states: dict[str, int] = Field(description="Bu çağırışda emal olunan məktubların son vəziyyəti.")
    ai_configured: bool = Field(description="AI açarı və modeli konfiqurasiya edilibmi.")
