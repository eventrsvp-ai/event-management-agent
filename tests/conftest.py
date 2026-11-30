"""Shared fixtures for the API and UI tests (all offline, temporary databases)."""

import pytest
from fastapi.testclient import TestClient

from app import bootstrap
from app.api.dependencies import get_settings
from app.api.main import app
from app.config import Settings


@pytest.fixture
def api_db(tmp_path):
    """A bootstrapped temporary database (schema + 7 demo organizations)."""
    path = tmp_path / "api.db"
    bootstrap.run(path)
    return path


def make_settings(db_path, *, key="", model="") -> Settings:
    return Settings(openai_api_key=key, openai_model=model, database_path=str(db_path))


@pytest.fixture
def client(api_db):
    app.dependency_overrides[get_settings] = lambda: make_settings(api_db)
    with TestClient(app, base_url="http://127.0.0.1") as test_client:
        yield test_client
    app.dependency_overrides.clear()
