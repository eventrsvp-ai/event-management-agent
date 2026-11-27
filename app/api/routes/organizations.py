"""GET /api/v1/organizations[/{organization_id}] — read-only, via app.db helpers."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app import db
from app.api.dependencies import get_db
from app.api.schemas.common import ErrorResponse, error_body
from app.api.schemas.organizations import Organization, OrganizationList

router = APIRouter(prefix="/organizations", tags=["Təşkilatlar"])

_DB_ERRORS = {503: {"model": ErrorResponse, "description": "Verilənlər bazası hazırlanmayıb."}}


def _to_schema(row: dict) -> Organization:
    return Organization(**{key: row[key] for key in Organization.model_fields})


@router.get("", response_model=OrganizationList, responses=_DB_ERRORS,
            summary="Dəvət olunmuş təşkilatlar",
            description="SQLite bazasındakı bütün dəvət olunmuş təşkilatları qaytarır "
                        "(demo: 7 uydurma təşkilat).")
def list_organizations(conn: sqlite3.Connection = Depends(get_db)) -> OrganizationList:
    items = [_to_schema(row) for row in db.list_organizations(conn)]
    return OrganizationList(total=len(items), items=items)


@router.get("/{organization_id}", response_model=Organization,
            responses={404: {"model": ErrorResponse, "description": "Təşkilat tapılmadı."},
                       **_DB_ERRORS},
            summary="Bir təşkilat",
            description="Təşkilatı ID-yə görə qaytarır (məsələn, ORG-001).")
def get_organization(organization_id: str,
                     conn: sqlite3.Connection = Depends(get_db)) -> Organization:
    row = db.get_organization(conn, organization_id)
    if row is None:
        raise HTTPException(status_code=404,
                            detail=error_body("ORGANIZATION_NOT_FOUND", "Təşkilat tapılmadı."))
    return _to_schema(row)
