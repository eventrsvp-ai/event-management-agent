"""Organization schemas."""

from pydantic import BaseModel, Field


class Organization(BaseModel):
    organization_id: str = Field(examples=["ORG-001"])
    organization_name: str = Field(examples=["Xəzər Rəqəmsal Həllər MMC"])
    invited_contact_email: str = Field(description="Dəvətin göndərildiyi əlaqə ünvanı.",
                                       examples=["info@xezer-reqemsal.example.test"])
    email_domain: str = Field(examples=["xezer-reqemsal.example.test"])
    initial_status: str = Field(default="WAITING", description="Persisted invitation baseline; current response remains versioned.")
    invitation_thread_id: str = Field(examples=["demo-thread-org-001"])


class OrganizationList(BaseModel):
    total: int
    items: list[Organization]
