"""Command integration tests using synthetic data and a fake OpenAI client."""
from dataclasses import replace
from types import SimpleNamespace
import json

import pytest
from app import db, process_demo
from app.config import Settings
from app.agent.pipeline import FinalMatch, ProcessingDependencies
from app.agent.context import build_current_response_context
from tests.test_processing_pipeline import conn, deps, EMAILS, FIXTURES


def test_demo_command_order_and_idempotency(conn, monkeypatch):
    # Equal clock times in different offsets are different instants.
    later = replace(EMAILS[0], provider_message_id="later", received_at="2026-11-06T10:00:00+04:00")
    earlier = replace(EMAILS[0], provider_message_id="earlier", received_at="2026-11-06T10:00:00+05:00")
    monkeypatch.setattr(process_demo, "load_demo_emails", lambda: [later, earlier])
    calls = []
    def create(**kwargs):
        assert not conn.in_transaction
        calls.append(kwargs)
        return SimpleNamespace(status="completed", output=[],
                               output_text=json.dumps(FIXTURES[0]["expected_ai_output"], ensure_ascii=False),
                               model="test-model", _request_id="test-request")
    client = SimpleNamespace(responses=SimpleNamespace(create=create))
    messages = []
    options = dict(dependencies=deps(), client=client,
                   settings=Settings(openai_api_key="synthetic-key", openai_model="test-model"), emit=messages.append)
    first = process_demo.run_demo(conn, **options)
    assert [db.get_email(conn, r.email_id)["provider_message_id"] for r in first] == ["earlier", "later"]
    assert [r.final_state for r in first] == ["APPLIED", "DUPLICATE_CONTENT"]
    assert len(calls) == 1
    second = process_demo.run_demo(conn, **options)
    assert all(r.action == "DUPLICATE_MESSAGE_ID" for r in second)
    assert len(calls) == 1
    assert conn.execute("SELECT COUNT(*) FROM emails").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM response_versions").fetchone()[0] == 1
    assert "Məzmun dublikatı: 1" in messages
    assert "Təkrar mesaj ID: 2" in messages


def test_unconfigured_demo_records_failures_without_fake_results(conn):
    messages = []
    def forbidden(*args, **kwargs):
        pytest.fail("unconfigured demo attempted API call or final match")
    dependencies = replace(deps(), final_match=forbidden,
                           build_context=build_current_response_context)
    client = SimpleNamespace(responses=SimpleNamespace(create=forbidden))
    results = process_demo.run_demo(conn, dependencies=dependencies,
                                    settings=Settings(), client=client, emit=messages.append)
    assert len(results) == 10
    assert sum(r.final_state == "FAILED" for r in results) == 9
    assert sum(r.final_state == "DUPLICATE_CONTENT" for r in results) == 1
    assert all(r.error_code == "CONFIGURATION_MISSING" for r in results if r.final_state == "FAILED")
    assert conn.execute("SELECT COUNT(*) FROM response_versions").fetchone()[0] == 0
    assert any("OpenAI konfiqurasiya edilməyib" in m for m in messages)
    assert "FAILED: 9" in messages
    assert "APPLIED: 0" in messages
    assert "Əl ilə yoxlanılacaq: 0" in messages


def test_main_requires_bootstrap(tmp_path, monkeypatch, capsys):
    path = tmp_path / "absent.db"
    monkeypatch.setattr(process_demo, "load_settings", lambda: Settings(database_path=str(path)))
    assert process_demo.main() == 2
    assert not path.exists()
    assert "app.bootstrap" in capsys.readouterr().err


def test_main_reports_failed_without_fake_success(conn, monkeypatch, capsys):
    path = conn.execute("PRAGMA database_list").fetchone()[2]
    monkeypatch.setattr(process_demo, "load_settings", lambda: Settings(database_path=path))
    monkeypatch.setattr(process_demo, "create_dependencies", deps)
    assert process_demo.main() == 1
    out = capsys.readouterr().out
    assert "FAILED: 9" in out and "APPLIED: 0" in out
    assert conn.execute("SELECT COUNT(*) FROM response_versions").fetchone()[0] == 0
