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
