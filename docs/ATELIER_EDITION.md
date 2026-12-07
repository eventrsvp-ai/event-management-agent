# EventRSVP AI — Atelier Edition

This local ZIP is based on Harmony Edition; the shared GitHub repository was not modified.

## Visual design
Warm paper backgrounds, muted slate-blue primary actions, soft semantic icon surfaces, rounded components, low-glare charcoal dark theme and retained interactive status filters. Both themes respect reduced motion. No backend behavior was removed.

## Local configuration
A ready-to-edit `.env` with **no secrets** is bundled. The selected default is OpenAI Responses API with `gpt-4o-mini`; use the model approved for your account. Local SQLite and legacy API paths are configured. No valid key or OAuth token was present in the original uploaded archive.

1. Extract into a new folder. Do not overwrite the team repository or your existing local database.
2. If the older local project has actual credentials, double-click `Import-Existing-Env.cmd` and enter the full path of its `.env`. Only nonempty integration settings are imported; relative credential-file paths are resolved relative to the old project. The old file and database are untouched. The provider settings are imported as a group with the API key. Confirm that the provider URL is your trusted provider before importing. No credentials are printed.
3. Otherwise use `Edit-Connections.cmd` to open `.env` locally. Set the valid AI key and approved model. Google Sheets also requires the authorized service account JSON path, folder ID and sheet ID. Gmail requires the approved test email, authorized-user token path and custom event label ID. The app does not create credentials or obtain access without authorization.
4. For fresh Gmail authorization, first set `GMAIL_TEST_EMAIL` and `GMAIL_AUTHORIZED_USER_FILE`, then run `.venv\Scripts\python.exe -m app.web.gmail_setup --client "C:\path\to\desktop-oauth-client.json"` after installing dependencies via Start. Sign in with the dedicated test account and use the printed custom label ID in `.env`. Do not share token files.
5. Double-click `Start-EventRSVP.cmd`, open http://127.0.0.1:8501/, and use Settings to check real connections. Restart the server after `.env` changes. Do not commit `.env` or credentials.

Offline demo, CSV, database and review work without a live AI key; rule-based demo is explicitly marked offline. Live AI/Gmail/Sheets are not verified here and require valid credentials. The application remains local-only, not an authenticated production service.

## Verification in this edition
- 23 selected tests passed (`tests/test_atelier_config_import.py`, `test_final_edition.py`, `test_final_matching.py`, `test_studio_csv.py`, `test_web_landing.py`).
- 112 reflow checks passed across seven screens, two themes and eight widths (320–1920px), with zero observed JavaScript errors. The browser used the existing HTTP bridge to the local real FastAPI server and isolated SQLite DB.
- The browser test also checked persistent theme, onboarding, demo CSV, keyboard menu and interactive status filters. API checks validated 200 persisted initial statuses and no-key/foreign-origin guards.
- 62 selected contrast pairs passed; see `ATELIER_CONTRAST_AUDIT.md`. These are static token pairs, not a complete rendered WCAG audit.
- Full backend suite and live provider tests not rerun. Google SDK and OpenAI SDK unavailable in this sandbox. Existing migration and Gmail adapter still require team review before merging. Prior edition reports describe earlier builds only.
