"""Demo email schemas — source fields only (never expected results)."""

from pydantic import BaseModel, ConfigDict, Field


class DemoEmail(BaseModel):
    """One synthetic source email from ``data/demo/emails.json``."""

    model_config = ConfigDict(extra="ignore")

    source: str = Field(examples=["demo"])
    provider_message_id: str = Field(examples=["demo-001"])
    rfc_message_id: str | None = None
    thread_id: str | None = None
    sender_email: str
    subject: str | None = None
    received_at: str = Field(description="ISO 8601, saat qurşağı ilə.")
    body: str


class DemoEmailList(BaseModel):
    total: int
    synthetic: bool = Field(True, description="Bütün məktublar sintetikdir (real deyil).")
    processed: bool = Field(
        description="Ən azı bir demo məktub üçün STATE_CHANGE olmayan emal jurnalı addımı bazada mövcuddur.",
        examples=[True],
    )
    items: list[DemoEmail]
