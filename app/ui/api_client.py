"""Small HTTP client used by Streamlit pages to call the FastAPI service.

UI pages never import the database layer or the analyzer directly. The API base
URL comes from the non-secret ``API_BASE_URL`` setting; no secret is sent.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

from app.config import load_settings

TIMEOUT_SECONDS = 5.0
START_API_HINT = "python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000"


@dataclass(frozen=True)
class ApiResult:
    ok: bool
    data: Any = None
    error: str | None = None          # Azerbaijani, safe to show
    status_code: int | None = None


def base_url() -> str:
    return load_settings().api_base_url


def get_json(path: str, *, client: httpx.Client | None = None) -> ApiResult:
    """GET ``path`` from the API and return parsed JSON or an Azerbaijani error."""
    url = base_url()
    owns_client = client is None
    http = client or httpx.Client(base_url=url, timeout=TIMEOUT_SECONDS)
    try:
        response = http.get(path)
    except httpx.TimeoutException:
        return ApiResult(ok=False, error="API vaxtında cavab vermədi.")
    except httpx.HTTPError:
        return ApiResult(ok=False, error=(f"API serverinə qoşulmaq mümkün olmadı ({url}). "
                                          f"API-ni işə salın: {START_API_HINT}"))
    finally:
        if owns_client:
            http.close()

    try:
        payload = response.json()
    except ValueError:
        return ApiResult(ok=False, error="API-dən gələn cavab oxuna bilmədi.",
                         status_code=response.status_code)
    if response.is_success:
        return ApiResult(ok=True, data=payload, status_code=response.status_code)
    detail = payload.get("detail") if isinstance(payload, dict) else None
    message = detail.get("message") if isinstance(detail, dict) else None
    return ApiResult(ok=False, error=message or f"API xətası (HTTP {response.status_code}).",
                     status_code=response.status_code)


def get_health() -> ApiResult:
    return get_json("/api/v1/health")


def list_organizations() -> ApiResult:
    return get_json("/api/v1/organizations")


def list_demo_emails() -> ApiResult:
    return get_json("/api/v1/demo/emails")


# ---------------------------------------------------------------- processing results (read-only)

def list_responses() -> ApiResult:
    """Current response of every organization that has one (status, flags, representatives)."""
    return get_json("/api/v1/responses")


def get_response(organization_id: str) -> ApiResult:
    """Current response of one organization plus its full version history."""
    return get_json(f"/api/v1/responses/{quote(organization_id, safe='')}")


def list_emails() -> ApiResult:
    """Stored emails with their processing state (no bodies)."""
    return get_json("/api/v1/emails")


def get_email(email_id: int) -> ApiResult:
    """One stored email with its body and safe processing log metadata."""
    return get_json(f"/api/v1/emails/{int(email_id)}")


def get_review_queue() -> ApiResult:
    """Emails, responses and failed emails that need a person to look at them."""
    return get_json("/api/v1/review-queue")
