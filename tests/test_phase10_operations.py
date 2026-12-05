import sqlite3
from pathlib import Path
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
        conn.execute("UPDATE organizations SET organization_name=? WHERE organization_id=?",
                     ("Synthetic updated name", "ORG-001"))
        backup = tmp_path / "backup.db"
        restored = tmp_path / "restored.db"
        copy_verified(source, backup)
        copy_verified(backup, restored)
        with sqlite3.connect(restored) as check:
            assert check.execute("SELECT organization_name FROM organizations WHERE organization_id='ORG-001'").fetchone()[0] == "Synthetic updated name"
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
