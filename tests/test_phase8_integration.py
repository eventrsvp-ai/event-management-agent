"""Phase 8: integrated synthetic regression, API errors and Google sync.

No real external request or persistent database is used.
"""
from copy import deepcopy
from ipaddress import ip_address

import openai
import pytest

from app import db
from app.agent import process_email
from app.config import Settings
from app.sheets import STATUS_LABELS, HEADERS
from tests.phase8_evaluation import load_cases, evaluate
from tests.test_phase8_evaluation import fixture_analyzer
from tests.test_analyzer import FakeClient, fake_response, _request, _status_error
from tests.test_sheets_sync import FakeDrive, FakeSheets, settings, sync_current_responses


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    import socket

    socket_connect = socket.socket.connect
    create_connection = socket.create_connection

    def is_loopback(address):
        host = address[0] if isinstance(address, tuple) else address
        if host == "localhost":
            return True
        try:
            return ip_address(host).is_loopback
        except ValueError:
            return False

    def guarded_connect(connection, address):
        if not is_loopback(address):
            raise AssertionError("Outbound network is forbidden")
        return socket_connect(connection, address)

    def guarded_create_connection(address, *args, **kwargs):
        if not is_loopback(address):
            raise AssertionError("Outbound network is forbidden")
        return create_connection(address, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "create_connection", guarded_create_connection)


def test_network_guard_blocks_non_loopback_hosts():
    import socket

    with pytest.raises(AssertionError, match="Outbound network is forbidden"):
        socket.create_connection(("api.openai.com", 443))


def test_demo_pipeline_to_api_and_google_projection(client, api_db):
    emails, cases = load_cases()
    conn = db.connect(api_db)
    sheets = FakeSheets([])
    try:
        for email in emails:
            output = cases[email.provider_message_id]["expected_ai_output"]
            fake = FakeClient(fake_response(deepcopy(output))) if output is not None else FakeClient()
            process_email(email, conn=conn, settings=Settings(openai_api_key="fake", openai_model="fake"),
                          client=fake)
            assert len(fake.responses.calls) == (1 if output is not None else 0)
        first = sync_current_responses(conn, settings=settings(), drive_service=FakeDrive(), sheets_service=sheets)
        assert (first.inserted, first.updated) == (7, 0)
        second = sync_current_responses(conn, settings=settings(), drive_service=FakeDrive(), sheets_service=sheets)
        assert second.inserted == 0
        rows = sheets.spreadsheet.value_api.rows
        assert rows[0] == list(HEADERS)
        assert len(rows) == 8
        response = client.get("/api/v1/responses")
        assert response.status_code == 200
        api = {item["organization_id"]: item for item in response.json()["items"]}
        assert len(api) == 7
        expected = {cases[e.provider_message_id]["organization_id"]:
                    cases[e.provider_message_id]["expected_current_response_after_processing"] for e in emails}
        assert {row[0] for row in rows[1:]} == set(api) == set(expected)
        for row in rows[1:]:
            org = row[0]
            assert api[org]["status"] == expected[org]["status"]
            assert row[3] == STATUS_LABELS[api[org]["status"]]
            assert row[17] == ("Bəli" if api[org]["needs_manual_review"] else "Xeyr")
        assert len(client.get("/api/v1/emails").json()["items"]) == 10
        assert client.get("/api/v1/responses/ORG-007").json()["current"]["version_number"] == 2
    finally:
        conn.close()


@pytest.mark.parametrize("error,code", [
    (openai.APITimeoutError(request=_request()), "TIMEOUT"),
    (openai.APIConnectionError(request=_request()), "CONNECTION_ERROR"),
    (_status_error(openai.RateLimitError, 429, "limit"), "RATE_LIMITED"),
    (_status_error(openai.AuthenticationError, 401, "bad key"), "AUTHENTICATION_FAILED"),
])
def test_provider_failures_do_not_apply_response(api_db, error, code):
    emails, _ = load_cases()
    conn = db.connect(api_db)
    try:
        result = process_email(emails[0], conn=conn,
                               settings=Settings(openai_api_key="fake", openai_model="fake"),
                               client=FakeClient(error))
        assert result.final_state == "FAILED"
        assert result.error_code == code
        assert conn.execute("SELECT COUNT(*) FROM response_versions").fetchone()[0] == 0
    finally:
        conn.close()


def test_invalid_provider_output_is_reviewed(api_db):
    emails, _ = load_cases()
    conn = db.connect(api_db)
    try:
        result = process_email(emails[0], conn=conn,
                               settings=Settings(openai_api_key="fake", openai_model="fake"),
                               client=FakeClient(fake_response(text="{broken")))
        assert result.final_state == "NEEDS_REVIEW"
        assert conn.execute("SELECT COUNT(*) FROM response_versions").fetchone()[0] == 0
    finally:
        conn.close()


def test_report_lists_problem_cases_and_does_not_claim_mock_cost():
    def mutate(pid, output):
        if pid == "demo-001":
            output["contains_instructions"] = True
    report = evaluate(Settings(openai_api_key="fake", openai_model="fake"),
                      analyzer=fixture_analyzer(mutate))
    assert "demo-001" in report["problem_cases"]
    assert not report["all_checks_passed"]
    assert report["performance"]["provider"] is None
    assert report["performance"]["observed_estimated_usd"] is None
    assert report["performance"]["workflow"]["count"] == 10
