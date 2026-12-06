"""Single-process hosting: start the FastAPI service inside the Streamlit process.

Free hosts such as Streamlit Community Cloud run one process (``streamlit run
app/main.py``). With ``EMBEDDED_API=1`` the Streamlit entry point calls
:func:`ensure_started`, which

1. creates the SQLite schema and loads the invitation list once
   (``EMBEDDED_INVITATIONS_CSV``, default ``data/demo/invitations_200.csv``), and
2. serves the unchanged FastAPI app on ``127.0.0.1`` in a daemon thread.

The UI still talks to the API over HTTP on loopback, so the architecture,
write protection and trusted-host rules stay exactly as in local use. Without
``EMBEDDED_API=1`` nothing happens and the two services run separately as before.
"""

from __future__ import annotations

import os
import threading
import time
from urllib.parse import urlparse

import httpx

from app import bootstrap, db
from app.config import load_settings

ENV_FLAG = "EMBEDDED_API"
ENV_CSV = "EMBEDDED_INVITATIONS_CSV"
DEFAULT_CSV = db.PROJECT_ROOT / "data" / "demo" / "invitations_200.csv"
START_TIMEOUT_SECONDS = 30.0

_lock = threading.Lock()
_thread: threading.Thread | None = None


def enabled() -> bool:
    return os.getenv(ENV_FLAG, "").strip() == "1"


def _healthy(base_url: str) -> bool:
    try:
        return httpx.get(f"{base_url}/api/v1/health", timeout=1.0).is_success
    except httpx.HTTPError:
        return False


def _host_port(base_url: str) -> tuple[str, int]:
    parsed = urlparse(base_url)
    host, port = parsed.hostname or "127.0.0.1", parsed.port or 8000
    if host not in {"127.0.0.1", "localhost"}:
        raise RuntimeError("embedded API must listen on loopback (API_BASE_URL)")
    return host, port


def ensure_started() -> bool:
    """Start the embedded API once per process. Returns True if it is (now) serving."""
    global _thread
    if not enabled():
        return False
    settings = load_settings()
    base_url = settings.api_base_url
    with _lock:
        if _healthy(base_url):
            return True
        if _thread is None or not _thread.is_alive():
            csv_path = os.getenv(ENV_CSV) or str(DEFAULT_CSV)
            bootstrap.run(settings.database_path, csv_path)   # idempotent

            import uvicorn  # local import: only needed in embedded mode

            from app.api.main import app

            host, port = _host_port(base_url)
            server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="warning"))
            _thread = threading.Thread(target=server.run, name="embedded-api", daemon=True)
            _thread.start()
        deadline = time.monotonic() + START_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if _healthy(base_url):
                return True
            time.sleep(0.2)
    return False
