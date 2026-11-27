"""Health endpoint schemas."""

from typing import Literal

from pydantic import BaseModel, Field


class DatabaseHealth(BaseModel):
    available: bool = Field(description="Verilənlər bazası hazırlanıb və oxuna bilir.")
    organizations: int | None = Field(description="Bazadakı təşkilatların sayı (baza yoxdursa null).")


class HealthResponse(BaseModel):
    status: Literal["ok"] = Field(description="API işləyir.")
    service: str
    version: str
    database: DatabaseHealth
    openai_configured: bool = Field(
        description="OPENAI_API_KEY və OPENAI_MODEL təyin edilib (dəyərlər göstərilmir).")
