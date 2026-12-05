"""The API's per-request SQLite connection must work across worker threads.

FastAPI runs a sync generator dependency (``get_db``) and the sync route in
threadpool threads that can differ under load. Python's sqlite3 refuses a
connection used outside the thread that created it, which turned concurrent
requests into HTTP 500 (found in manual QA of PR #63, 11 of 40 parallel GETs).
"""

from concurrent.futures import ThreadPoolExecutor

import pytest

from app.api import dependencies
from tests.conftest import make_settings


@pytest.mark.parametrize("dependency", [dependencies.get_db, dependencies.get_optional_db])
def test_request_connection_is_usable_from_another_thread(api_db, dependency):
    generator = dependency(make_settings(api_db))
    conn = next(generator)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            count = pool.submit(
                lambda: conn.execute("SELECT COUNT(*) FROM organizations").fetchone()[0]).result()
        assert count == 7
    finally:
        generator.close()
