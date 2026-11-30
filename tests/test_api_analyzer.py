"""POST /api/v1/analyze — wrapper around the Phase 4 analyzer (fake OpenAI client only)."""

import json
import sqlite3
from pathlib import Path

import openai
import pytest
from fastapi.testclient import TestClient

from app import analyzer as analyzer_module
from app.analyzer import AnalysisResult, analyze_email
from app.api.dependencies import get_analyzer, get_settings
from app.api.main import app
from app.api.routes.analyzer import HTTP_STATUS_BY_ERROR
from tests.conftest import make_settings
from tests.test_analyzer import FakeClient, fake_response

DEMO_DIR = Path(__file__).resolve().parents[1] / "data" / "demo"
EMAILS = {e["provider_message_id"]: e for e in
          json.loads((DEMO_DIR / "emails.json").read_text(encoding="utf-8"))}
EXPECTED = {r["provider_message_id"]: r for r in
            json.loads((DEMO_DIR / "expected_results.json").read_text(encoding="utf-8"))}
FAKE_KEY = "sk-" + "apitest" + "0123456789abcdef"


@pytest.fixture
def analyze_client(api_db):
    """API client whose analyzer uses a fake OpenAI client (no network)."""
    state = {"fake": None}

    def fake_analyzer(email, settings):
        return analyze_email(email, settings=make_settings(api_db, key=FAKE_KEY, model="test-model"),
                             client=state["fake"])

    app.dependency_overrides[get_settings] = lambda: make_settings(api_db)
    app.dependency_overrides[get_analyzer] = lambda: fake_analyzer
    with TestClient(app, base_url="http://127.0.0.1") as test_client:
        yield test_client, state
    app.dependency_overrides.clear()


def _payload(pid, context=None):
    email = EMAILS[pid]
    return {"subject": email["subject"], "body": email["body"], "current_response_context": context}


def test_analyze_success_returns_proposal(analyze_client):
    client, state = analyze_client
    state["fake"] = FakeClient(fake_response(EXPECTED["demo-002"]["expected_ai_output"]))
    response = client.post("/api/v1/analyze", json=_payload("demo-002"))
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True and body["error"] is None
    assert body["output"] == EXPECTED["demo-002"]["expected_ai_output"]
    assert len(state["fake"].responses.calls) == 1


def test_context_is_passed_to_the_analyzer(analyze_client):
    client, state = analyze_client
    state["fake"] = FakeClient(fake_response(EXPECTED["demo-007"]["expected_ai_output"]))
    context = {"representatives": [{"first_name": "Daniel", "last_name": "Reed",
                                    "position": "Head of Partnerships", "email": None}]}
    response = client.post("/api/v1/analyze", json=_payload("demo-007", context))
    assert response.status_code == 200
    sent = state["fake"].responses.calls[0]["input"][0]["content"]
    assert "<current_response_context>" in sent and "Head of Partnerships" in sent
    assert response.json()["output"]["representatives"][0]["position"] is None


def test_missing_configuration_returns_503_without_any_client(api_db, monkeypatch):
    def no_client(*args, **kwargs):
        raise AssertionError("OpenAI client must not be created without configuration")
    monkeypatch.setattr(openai, "OpenAI", no_client)
    app.dependency_overrides[get_settings] = lambda: make_settings(api_db)  # default analyzer
    try:
        response = TestClient(app, base_url="http://127.0.0.1").post(
            "/api/v1/analyze", json=_payload("demo-001")
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 503
    body = response.json()
    assert body["ok"] is False and body["output"] is None
    assert body["error"] == {"code": "CONFIGURATION_MISSING",
                             "message": analyzer_module.ERROR_MESSAGES_AZ["CONFIGURATION_MISSING"]}


@pytest.mark.parametrize("payload", [
    {},
    {"subject": "s"},
    {"body": 123},
    {"body": "x", "unexpected": 1},
    {"body": "x", "current_response_context": {"representatives": [{"name": "x"}]}},
    {"body": "x", "current_response_context": {"representatives": "Daniel"}},
    {"body": "x" * 100_001},
])
def test_invalid_payloads_are_rejected_by_validation(analyze_client, payload):
    client, state = analyze_client
    state["fake"] = FakeClient(fake_response({}))
    response = client.post("/api/v1/analyze", json=payload)
    assert response.status_code == 422
    assert state["fake"].responses.calls == []


def test_empty_body_is_analyzer_input_error(analyze_client):
    client, state = analyze_client
    state["fake"] = FakeClient(fake_response({}))
    response = client.post("/api/v1/analyze", json={"subject": "s", "body": "   "})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "EMPTY_INPUT"
    assert state["fake"].responses.calls == []


@pytest.mark.parametrize("payload, code", [
    ({"subject": "s", "body": ""}, "EMPTY_INPUT"),
    ({"subject": "s", "body": "   "}, "EMPTY_INPUT"),
    ({"subject": "s", "body": "x" * 20_001}, "INPUT_TOO_LONG"),
    ({"subject": "s", "body": "b", "current_response_context": {"representatives": [
        {"first_name": "A" * 60, "last_name": "B" * 60, "position": "C" * 60, "email": None}] * 40}},
     "CONTEXT_TOO_LARGE"),
])
def test_input_errors_without_openai_configuration(api_db, monkeypatch, payload, code):
    """Default analyzer, no API key: input errors return 400, never 503, and no client is created."""
    def no_client(*args, **kwargs):
        raise AssertionError("OpenAI client must not be created for invalid input")
    monkeypatch.setattr(openai, "OpenAI", no_client)
    app.dependency_overrides[get_settings] = lambda: make_settings(api_db)
    try:
        response = TestClient(app, base_url="http://127.0.0.1").post(
            "/api/v1/analyze", json=payload
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 400
    body = response.json()
    assert body["ok"] is False and body["output"] is None
    assert body["error"] == {"code": code, "message": analyzer_module.ERROR_MESSAGES_AZ[code]}


@pytest.mark.parametrize("code, status", sorted(HTTP_STATUS_BY_ERROR.items()))
def test_analyzer_errors_map_to_http_status_and_hide_details(api_db, code, status):
    secret_detail = f"internal detail with {FAKE_KEY}"

    def failing(email, settings):
        return AnalysisResult(ok=False, output=None, error_code=code,
                              error_message=analyzer_module.ERROR_MESSAGES_AZ[code],
                              error_detail=secret_detail, model="m", request_id="req_1")

    app.dependency_overrides[get_settings] = lambda: make_settings(api_db)
    app.dependency_overrides[get_analyzer] = lambda: failing
    try:
        response = TestClient(app, base_url="http://127.0.0.1").post(
            "/api/v1/analyze", json=_payload("demo-001")
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert "internal detail" not in response.text and FAKE_KEY not in response.text


def test_every_analyzer_error_code_has_an_http_status():
    assert set(HTTP_STATUS_BY_ERROR) == set(analyzer_module.ERROR_CODES)


def test_analyze_never_touches_the_database(analyze_client, monkeypatch, api_db):
    client, state = analyze_client
    state["fake"] = FakeClient(fake_response(EXPECTED["demo-001"]["expected_ai_output"]))

    def forbidden(*args, **kwargs):
        raise AssertionError("the analyze endpoint must not open a database")
    monkeypatch.setattr(sqlite3, "connect", forbidden)
    response = client.post("/api/v1/analyze", json=_payload("demo-001"))
    assert response.status_code == 200
    monkeypatch.undo()
    conn = sqlite3.connect(api_db)
    counts = [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("emails", "responses", "response_versions", "processing_logs")]
    conn.close()
    assert counts == [0, 0, 0, 0]
