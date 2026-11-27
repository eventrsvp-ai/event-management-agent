"""Analyzer endpoint schemas (wrapper around Phase 4 ``analyze_email``)."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

MAX_FIELD_CHARS = 500


class KnownRepresentativeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str | None = Field(None, max_length=MAX_FIELD_CHARS)
    last_name: str | None = Field(None, max_length=MAX_FIELD_CHARS)
    position: str | None = Field(None, max_length=MAX_FIELD_CHARS)
    email: str | None = Field(None, max_length=MAX_FIELD_CHARS)


class CurrentResponseContextIn(BaseModel):
    """Artıq qeydə alınmış nümayəndələr — yalnız BİR təşkilat üçün."""

    model_config = ConfigDict(extra="forbid")

    representatives: list[KnownRepresentativeIn] = Field(default_factory=list, max_length=100)


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{
            "subject": "Re: Invitation to the event",
            "body": ("Dear organizers,\n\nWe are pleased to confirm that Northwind Learning Labs "
                     "will participate in the event.\n\nOne of our representatives will be "
                     "Daniel Reed, Head of Partnerships."),
            "current_response_context": None,
        }]},
    )

    subject: str | None = Field(None, max_length=2_000, description="Məktubun mövzusu.")
    body: str = Field(max_length=100_000,
                      description="Məktubun mətni. Analizator 20 000 simvoldan uzun mətni qəbul etmir.")
    current_response_context: CurrentResponseContextIn | None = Field(
        None, description="İstəyə bağlı: təşkilatın artıq qeydə alınmış nümayəndələri.")


class AnalyzeError(BaseModel):
    code: str = Field(description="Analizatorun sabit xəta kodu.", examples=["CONFIGURATION_MISSING"])
    message: str = Field(description="Azərbaycan dilində təhlükəsiz mesaj.")


class AnalyzeResponse(BaseModel):
    ok: bool
    output: dict[str, Any] | None = Field(
        None, description="ARCHITECTURE §5.1 sxeminə uyğun 12 açarlı analiz təklifi. "
                          "Bu, yalnız təklifdir: heç nə bazaya yazılmır.")
    error: AnalyzeError | None = None
    model: str | None = None
    request_id: str | None = None
