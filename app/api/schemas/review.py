"""Request schemas for the Phase 7 manual review write endpoints (#40).

Unknown fields are refused and values are not coerced (``"2"`` is not a number),
so a request means exactly what it says.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

_STRICT = ConfigDict(extra="forbid", strict=True)


class ApproveRequest(BaseModel):
    model_config = _STRICT
    expected_version_id: int = Field(description="Səhifədə göstərilən cari versiyanın ID-si.")


class RepresentativeInput(BaseModel):
    model_config = _STRICT
    first_name: str | None = None
    last_name: str | None = None
    position: str | None = None
    email: str | None = None


class ContactDetailsInput(BaseModel):
    model_config = _STRICT
    name: str | None = None
    position: str | None = None
    phone: str | None = None
    email: str | None = None


class CorrectRequest(BaseModel):
    model_config = _STRICT
    expected_version_id: int | None = Field(
        description="Cari versiyanın ID-si; təşkilatın hələ cavabı yoxdursa null.")
    status: Literal["CONFIRMED", "REJECTED", "PARTIAL"]
    attending_count_stated: int | None = None
    rejection_reason: str | None = None
    contact_details: ContactDetailsInput = Field(default_factory=ContactDetailsInput)
    representatives: list[RepresentativeInput] = Field(default_factory=list)


class MatchRequest(BaseModel):
    model_config = _STRICT
    organization_id: str = Field(examples=["ORG-003"])


class ResolveRequest(BaseModel):
    model_config = _STRICT
    outcome: Literal["NO_CHANGE", "APPLIED"]
    manual_version_id: int | None = Field(
        default=None, description="«APPLIED» üçün məcburidir: bu məktubu tətbiq edən əl ilə versiya.")
