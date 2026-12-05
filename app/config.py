"""Application settings loaded from environment variables / the .env file.

Secrets (the OpenAI API key) are kept out of repr() so they never appear in
logs or error messages by accident.
"""

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    openai_api_key: str = field(default="", repr=False)
    openai_model: str = ""
    # Optional OpenAI-compatible provider (e.g. Gemini, Groq). Empty = OpenAI itself.
    openai_base_url: str = ""
    # "responses" (OpenAI Responses API, default) or "chat_completions"
    # (for providers that only offer Chat Completions, such as Gemini).
    openai_api_style: str = "responses"
    database_path: str = "data/event_agent.db"
    google_service_account_file: str = ""
    google_drive_folder_id: str = ""
    google_sheet_id: str = ""
    gmail_token_file: str = field(default="", repr=False)
    gmail_mailbox: str = field(default="", repr=False)
    gmail_label_id: str = ""
    api_base_url: str = "http://127.0.0.1:8000"  # non-secret; used by the Streamlit UI


def load_settings(env_file: str | None = ".env") -> Settings:
    """Read settings from the environment, after loading the .env file if present.

    Values already set in the environment take precedence over the .env file.
    """
    if env_file:
        load_dotenv(env_file, override=False)

    defaults = Settings()
    return Settings(
        openai_api_key=os.getenv("OPENAI_API_KEY", defaults.openai_api_key),
        openai_model=os.getenv("OPENAI_MODEL", defaults.openai_model),
        openai_base_url=(os.getenv("OPENAI_BASE_URL") or defaults.openai_base_url).strip(),
        openai_api_style=(os.getenv("OPENAI_API_STYLE") or defaults.openai_api_style).strip().lower(),
        database_path=os.getenv("DATABASE_PATH") or defaults.database_path,
        google_service_account_file=os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE")
        or defaults.google_service_account_file,
        google_drive_folder_id=os.getenv("GOOGLE_DRIVE_FOLDER_ID", defaults.google_drive_folder_id),
        google_sheet_id=os.getenv("GOOGLE_SHEET_ID", defaults.google_sheet_id),
        gmail_token_file=os.getenv("GMAIL_TOKEN_FILE", defaults.gmail_token_file),
        gmail_mailbox=os.getenv("GMAIL_MAILBOX", defaults.gmail_mailbox),
        gmail_label_id=os.getenv("GMAIL_LABEL_ID", defaults.gmail_label_id),
        api_base_url=(os.getenv("API_BASE_URL") or defaults.api_base_url).rstrip("/"),
    )
