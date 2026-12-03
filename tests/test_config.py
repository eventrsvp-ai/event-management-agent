from app.config import load_settings

ENV_VARS = (
    "OPENAI_API_KEY",
    "OPENAI_MODEL",
    "DATABASE_PATH",
    "GOOGLE_SERVICE_ACCOUNT_FILE",
    "GOOGLE_DRIVE_FOLDER_ID",
    "GOOGLE_SHEET_ID",
    "API_BASE_URL",
)


def _clear_env(monkeypatch):
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_defaults_when_nothing_configured(monkeypatch):
    _clear_env(monkeypatch)
    settings = load_settings(env_file=None)
    assert settings.openai_api_key == ""
    assert settings.database_path == "data/event_agent.db"
    assert settings.google_service_account_file == "credentials/service-account.json"
    assert settings.google_drive_folder_id == ""


def test_reads_values_from_env_file(monkeypatch, tmp_path):
    _clear_env(monkeypatch)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "OPENAI_API_KEY=test-key-123\n"
        "OPENAI_MODEL=test-model\n"
        "DATABASE_PATH=custom.db\n"
        "GOOGLE_DRIVE_FOLDER_ID=folder-abc\n"
        "GOOGLE_SHEET_ID=sheet-abc\n",
        encoding="utf-8",
    )
    settings = load_settings(env_file=str(env_file))
    assert settings.openai_api_key == "test-key-123"
    assert settings.openai_model == "test-model"
    assert settings.database_path == "custom.db"
    assert settings.google_drive_folder_id == "folder-abc"
    assert settings.google_sheet_id == "sheet-abc"


def test_environment_overrides_env_file(monkeypatch, tmp_path):
    _clear_env(monkeypatch)
    env_file = tmp_path / ".env"
    env_file.write_text("OPENAI_MODEL=from-file\n", encoding="utf-8")
    monkeypatch.setenv("OPENAI_MODEL", "from-environment")
    assert load_settings(env_file=str(env_file)).openai_model == "from-environment"


def test_api_base_url_default_and_override(monkeypatch):
    _clear_env(monkeypatch)
    assert load_settings(env_file=None).api_base_url == "http://127.0.0.1:8000"
    monkeypatch.setenv("API_BASE_URL", "http://127.0.0.1:9000/")
    assert load_settings(env_file=None).api_base_url == "http://127.0.0.1:9000"


def test_api_key_hidden_from_repr(monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "test-secret-value")
    settings = load_settings(env_file=None)
    assert "test-secret-value" not in repr(settings)
