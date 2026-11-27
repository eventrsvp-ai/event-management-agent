"""Shared API schemas."""

from pydantic import BaseModel, Field


class ErrorBody(BaseModel):
    code: str = Field(description="Sabit xəta kodu (ingiliscə identifikator).",
                      examples=["ORGANIZATION_NOT_FOUND"])
    message: str = Field(description="İstifadəçi üçün azərbaycan dilində mesaj.",
                         examples=["Təşkilat tapılmadı."])


class ErrorResponse(BaseModel):
    detail: ErrorBody


def error_body(code: str, message: str) -> dict:
    """``detail`` payload for ``HTTPException``."""
    return {"code": code, "message": message}
