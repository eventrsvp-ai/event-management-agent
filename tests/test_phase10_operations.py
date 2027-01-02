import sqlite3
from contextlib import closing
import pytest

from app import bootstrap, db
from app.backup import BackupError, copy_verified
from app.config import Settings
from app.ops_check import inspect


def test_backup_includes_committed_wal_and_restores_to_new_file(tmp_path):
    source = tmp_path / "source.db"
    bootstrap.run(source)
    conn = db.connect(source)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        db.insert_email(conn, source="demo", provider_message_id="wal-test",
                        rfc_message_id=None, thread_id="test-thread",
                        sender_email="sender@example.test", subject="Synthetic subject",
                        body="Synthetic WAL content", received_at="2026-12-05T10:00:00Z",
                        content_fingerprint="a" * 64)
        assert source.with_name(source.name + "-wal").exists()
        backup = tmp_path / "backup.db"
        restored = tmp_path / "restored.db"
        copy_verified(source, backup)
        copy_verified(backup, restored)
        with closing(sqlite3.connect(restored)) as check:
            assert check.execute("SELECT body FROM emails WHERE provider_message_id='wal-test'").fetchone()[0] == "Synthetic WAL content"
        assert source.exists()
    finally:
        conn.close()


def test_existing_destination_is_not_overwritten(tmp_path):
    source = tmp_path / "source.db"
    bootstrap.run(source)
    destination = tmp_path / "backup.db"
    destination.write_bytes(b"keep")
    with pytest.raises(BackupError):
        copy_verified(source, destination)
    assert destination.read_bytes() == b"keep"


def test_bad_source_never_publishes_output(tmp_path):
    source = tmp_path / "bad.db"
    source.write_bytes(b"not sqlite")
    with pytest.raises(BackupError):
        copy_verified(source, tmp_path / "backup.db")
    assert not (tmp_path / "backup.db").exists()
    assert not list(tmp_path.glob(".snapshot-*"))


def test_preflight_does_not_create_database_or_reveal_secrets(tmp_path):
    path = tmp_path / "missing.db"
    report = inspect(Settings(database_path=str(path), openai_api_key="test-private-key", openai_model="model"))
    assert not path.exists()
    assert report["database_verified"] is False
    assert report["openai_configured"] is True
    assert "test-private-key" not in str(report)
    assert report["live_verification"] is False


def test_preflight_valid_database(tmp_path):
    path = tmp_path / "valid.db"
    bootstrap.run(path)
    assert inspect(Settings(database_path=str(path)))["database_verified"] is True


def test_recovery_is_explicit_and_preview_does_not_write(tmp_path, monkeypatch):
    from app import recover_failed
    path = tmp_path / "demo.db"
    bootstrap.run(path)
    assert recover_failed.preview_failed(path) == 0
    monkeypatch.setattr("sys.argv", ["recover_failed", "--apply", "--email-id", "1"])
    with pytest.raises(SystemExit) as exc:
        recover_failed.main()
    assert exc.value.code == 2


def test_recovery_requires_model_before_retry(tmp_path):
    from app.recover_failed import recover_one
    path = tmp_path / "demo.db"
    bootstrap.run(path)
    conn = db.connect(path)
    try:
        with pytest.raises(ValueError, match="OPENAI_CONFIGURATION_REQUIRED"):
            recover_one(conn, 1, settings=Settings())
        assert inspect(Settings(database_path=str(path)))["processing_state_counts"]["FAILED"] == 0
    finally:
        conn.close()


def test_explicit_recovery_reuses_existing_row_and_does_not_repeat_success(tmp_path):
    from app.agent import load_demo_emails, process_email
    from app.recover_failed import recover_one, preview_failed
    from tests.test_analyzer import FakeClient, fake_response, EXPECTED
    import openai
    from tests.test_analyzer import _request
    path = tmp_path / "recovery.db"
    bootstrap.run(path)
    conn = db.connect(path)
    settings = Settings(openai_api_key="fake", openai_model="fake")
    try:
        email = load_demo_emails()[0]
        failed = process_email(email, conn=conn, settings=settings,
                               client=FakeClient(openai.APITimeoutError(request=_request())))
        assert failed.final_state == "FAILED" and preview_failed(path) == 1
        client = FakeClient(fake_response(EXPECTED["demo-001"]["expected_ai_output"]))
        recovered = recover_one(conn, failed.email_id, settings=settings, client=client)
        assert recovered.email_id == failed.email_id and recovered.final_state == "APPLIED"
        unchanged = recover_one(conn, failed.email_id, settings=settings, client=client)
        assert unchanged.action == "not_reprocessed"
        assert len(client.responses.calls) == 1 and preview_failed(path) == 0
    finally:
        conn.close()
