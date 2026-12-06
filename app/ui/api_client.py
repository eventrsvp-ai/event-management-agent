"""Small HTTP client used by Streamlit pages to call the FastAPI service.

UI pages never import the database layer or the analyzer directly. The API base
URL comes from the non-secret ``API_BASE_URL`` setting; no secret is sent.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlencode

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


def _with_query(path: str, params: dict[str, Any]) -> str:
    """Append only the filters that are set (P7.2 query parameters)."""
    clean = {key: ("true" if value is True else "false" if value is False else value)
             for key, value in params.items() if value not in (None, "")}
    return f"{path}?{urlencode(clean)}" if clean else path


def list_emails(*, q: str | None = None, state: str | None = None, matched: bool | None = None,
                reason: str | None = None) -> ApiResult:
    """Stored emails with their processing state (no bodies), optionally filtered."""
    return get_json(_with_query("/api/v1/emails",
                                {"q": q, "state": state, "matched": matched, "reason": reason}))


def get_email(email_id: int) -> ApiResult:
    """One stored email with its body and safe processing log metadata."""
    return get_json(f"/api/v1/emails/{int(email_id)}")


def get_review_queue() -> ApiResult:
    """Emails, responses and failed emails that need a person to look at them."""
    return get_json("/api/v1/review-queue")


# ---------------------------------------------------------------- export (P7.3)

def get_bytes(path: str, *, client: httpx.Client | None = None) -> ApiResult:
    """GET a file (e.g. the CSV export); ``data`` is the raw bytes."""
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
    if response.is_success:
        return ApiResult(ok=True, data=response.content, status_code=response.status_code)
    return ApiResult(ok=False, error=f"Fayl yüklənmədi (HTTP {response.status_code}).",
                     status_code=response.status_code)


def export_responses_csv() -> ApiResult:
    """Participant table as CSV bytes (UTF-8 with BOM, formula-safe cells)."""
    return get_bytes("/api/v1/responses/export.csv")


class ExportError(RuntimeError):
    """The CSV could not be fetched when the download button was clicked."""


def export_responses_csv_bytes() -> bytes:
    """CSV bytes for ``st.download_button(data=<callable>)``: runs only on click.

    A callable cannot show Streamlit messages, so a failure raises with the
    Azerbaijani API message instead of returning a misleading file.
    """
    result = export_responses_csv()
    if not result.ok:
        raise ExportError("CSV faylı hazırlanmadı: " + (result.error or ""))
    return result.data


# ---------------------------------------------------------------- manual review (P7.6/P7.7)

WRITE_HEADERS = {"X-Event-Agent-Request": "1"}  # required by the API's write protection


def post_json(path: str, body: dict[str, Any], *, client: httpx.Client | None = None,
              timeout: float = TIMEOUT_SECONDS) -> ApiResult:
    """POST a write request. Server-to-server: no Origin header, the custom header is set."""
    url = base_url()
    owns_client = client is None
    http = client or httpx.Client(base_url=url, timeout=timeout)
    try:
        response = http.post(path, json=body, headers=WRITE_HEADERS)
    except httpx.TimeoutException:
        return ApiResult(ok=False, error="API vaxtında cavab vermədi. Nəticəni yoxlamaq üçün "
                                         "səhifəni yeniləyin.")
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


def _org(organization_id: str) -> str:
    return quote(organization_id, safe="")


def approve_response(organization_id: str, expected_version_id: int) -> ApiResult:
    return post_json(f"/api/v1/review/responses/{_org(organization_id)}/approve",
                     {"expected_version_id": expected_version_id})


def correct_response(organization_id: str, expected_version_id: int | None,
                     data: dict[str, Any]) -> ApiResult:
    return post_json(f"/api/v1/review/responses/{_org(organization_id)}/correct",
                     {"expected_version_id": expected_version_id, **data})


def match_email(email_id: int, organization_id: str) -> ApiResult:
    return post_json(f"/api/v1/review/emails/{int(email_id)}/match",
                     {"organization_id": organization_id})


def resolve_email(email_id: int, outcome: str, manual_version_id: int | None = None) -> ApiResult:
    body: dict[str, Any] = {"outcome": outcome}
    if manual_version_id is not None:
        body["manual_version_id"] = manual_version_id
    return post_json(f"/api/v1/review/emails/{int(email_id)}/resolve", body)


# ---------------------------------------------------------------- MVP actions (requirements 1–2)

PROCESS_TIMEOUT_SECONDS = 600.0  # AI analysis of a whole inbox can take minutes


def import_organizations_csv(csv_text: str) -> ApiResult:
    """Upload the invitation list (CSV text); all-or-nothing on the server."""
    return post_json("/api/v1/actions/import-organizations", {"csv_text": csv_text},
                     timeout=60.0)


def process_demo_inbox(retry_failed: bool = True) -> ApiResult:
    """Read the demo inbox and process new (and previously failed) emails."""
    return post_json("/api/v1/actions/process-demo-inbox", {"retry_failed": retry_failed},
                     timeout=PROCESS_TIMEOUT_SECONDS)
