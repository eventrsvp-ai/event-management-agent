"""Schemas for read-only Phase 5 processing endpoints."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class Representative(BaseModel):
    first_name: str | None
    last_name: str | None
    position: str | None
    email: str | None
    missing_fields: list[str]


class PreviousResponseVersion(BaseModel):
    version_number: int
    status: str
    source_provider_message_id: str | None
    needs_manual_review: bool
    review_reasons: list[str]


class ResponseCurrent(BaseModel):
    organization_id: str = Field(examples=["ORG-001"])
    response_id: int
    version_id: int
    version_number: int
    source: str
    source_provider_message_id: str | None
    response_type: str | None
    status: str = Field(examples=["CONFIRMED"])
    contact_email: str = Field(
        description="Dəvətin göndərildiyi kanonik əlaqə ünvanı.",
        examples=["info@xezer-reqemsal.example.test"],
    )
    response_sender_email: str | None = Field(
        description="Cari cavab versiyasının mənbə məktubunu göndərən ünvan.",
        examples=["director@xezer-reqemsal.example.test"],
    )
    attending_count_stated: int | None
    rejection_reason: str | None
    contact_details: dict[str, Any]
    evidence: list[Any]
    representatives: list[Representative]
    missing_fields: list[str]
    needs_manual_review: bool
    review_reasons: list[str]
    version_needs_manual_review: bool
    version_review_reasons: list[str]
    previous_versions: list[PreviousResponseVersion]
    updated_at: str


class ResponseList(BaseModel):
    total: int
    items: list[ResponseCurrent]


class ResponseVersion(BaseModel):
    version_id: int
    version_number: int
    source: str
    source_email_id: int | None
    source_provider_message_id: str | None
    response_type: str | None
    status: str
    attending_count_stated: int | None
    rejection_reason: str | None
    contact_details: dict[str, Any]
    evidence: list[Any]
    missing_fields: list[str]
    needs_manual_review: bool
    review_reasons: list[str]
    created_at: str
    representatives: list[Representative]


class ResponseDetail(BaseModel):
    current: ResponseCurrent
    history: list[ResponseVersion]


class StoredEmail(BaseModel):
    email_id: int
    source: str
    provider_message_id: str
    rfc_message_id: str | None
    thread_id: str | None
    sender_email: str
    subject: str | None
    received_at: str
    duplicate_of_email_id: int | None
    matched_organization_id: str | None
    match_method: str | None
    processing_state: str = Field(examples=["APPLIED"])


class StoredEmailListItem(StoredEmail):
    pass


class ProcessingLogEntry(BaseModel):
    log_id: int
    step: str = Field(examples=["ANALYZE"])
    result: str = Field(examples=["OK"])
    created_at: str


class StoredEmailDetail(StoredEmail):
    body: str
    processing_logs: list[ProcessingLogEntry]


class StoredEmailList(BaseModel):
    total: int
    items: list[StoredEmailListItem]


class EmailReviewQueueItem(BaseModel):
    email_id: int
    source: str
    provider_message_id: str
    received_at: str
    matched_organization_id: str | None
    match_method: str | None
    match_status: Literal["matched", "unmatched"]
    review_reasons: list[str]


class OrganizationReviewQueueItem(BaseModel):
    organization_id: str
    organization_name: str
    organization_review_reasons: list[str]
    current_version_number: int | None
    version_review_reasons: list[str]


class FailedEmailQueueItem(BaseModel):
    email_id: int
    source: str
    provider_message_id: str
    received_at: str
    matched_organization_id: str | None
    match_method: str | None


class ReviewQueue(BaseModel):
    total: int = Field(description="Hər üç növbədəki elementlərin ümumi sayı.")
    emails: list[EmailReviewQueueItem]
    organizations: list[OrganizationReviewQueueItem]
    failed: list[FailedEmailQueueItem] = Field(
        description="Yenidən emal üçün baxıla bilən FAILED vəziyyətli məktublar."
    )
