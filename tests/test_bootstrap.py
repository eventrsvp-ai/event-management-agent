"""Idempotent demo database bootstrap."""

import sqlite3

from app import bootstrap, db


def _counts(path):
    conn = db.connect(path)
    try:
        return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in db.EXPECTED_TABLES}
    finally:
        conn.close()


def test_fresh_bootstrap_imports_seven_organizations(tmp_path):
    path = tmp_path / "boot.db"
    result = bootstrap.run(path)
    assert (result.inserted, result.unchanged, result.organizations_total) == (7, 0, 7)
    conn = db.connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    conn.close()


def test_repeated_bootstrap_is_idempotent(tmp_path):
    path = tmp_path / "boot.db"
    bootstrap.run(path)
    second = bootstrap.run(path)
    third = bootstrap.run(path)
    assert (second.inserted, second.unchanged) == (0, 7)
    assert (third.inserted, third.unchanged) == (0, 7)
    assert _counts(path)["organizations"] == 7


def test_bootstrap_creates_no_emails_or_responses(tmp_path):
    path = tmp_path / "boot.db"
    bootstrap.run(path)
    bootstrap.run(path)
    counts = _counts(path)
    assert counts == {"organizations": 7, "emails": 0, "responses": 0, "response_versions": 0,
                      "representatives": 0, "processing_logs": 0, "manual_resolutions": 0}


def test_main_reports_in_azerbaijani(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "cli.db"))
    assert bootstrap.main() == 0
    out = capsys.readouterr().out
    assert "7 əlavə edildi, 0 dəyişməz qaldı" in out
    assert bootstrap.main() == 0
    assert "0 əlavə edildi, 7 dəyişməz qaldı" in capsys.readouterr().out


def test_main_fails_cleanly_on_unsupported_schema(tmp_path, monkeypatch, capsys):
    path = tmp_path / "bad.db"
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA user_version = 99")
    conn.close()
    monkeypatch.setenv("DATABASE_PATH", str(path))
    assert bootstrap.main() == 1
    assert "Xəta" in capsys.readouterr().err
