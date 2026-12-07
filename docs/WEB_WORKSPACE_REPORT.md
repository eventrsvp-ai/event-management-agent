# EventRSVP AI — Professional local workspace

## Start (Windows)
Extract the complete ZIP into a new folder. Do not replace your existing Git repository. Python 3.13 is required. Double-click `Start-EventRSVP.cmd`; the launcher installs the web dependencies on first run and opens the local server. Open http://127.0.0.1:8501/workspace/ in your browser. If port 8501 is already occupied, stop the previous Streamlit/web process first.

PowerShell equivalent (project root):

```powershell
if (!(Test-Path .venv)) { py -3.13 -m venv .venv }
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m pip install -r requirements-web.txt
.\.venv\Scripts\python.exe -m app.web.launch
```

The launcher initializes a new database with 200 synthetic invitations only when the configured database file does not exist. Existing databases are not seeded automatically. The original FastAPI and Streamlit versions remain available; full legacy tests require `requirements.txt`. No real keys, OAuth tokens, database files, or Git history are shipped.

## Live integrations
- To analyze real text with the configured AI provider, privately populate `OPENAI_API_KEY`, `OPENAI_MODEL` and (only for a compatible non-default provider) `OPENAI_BASE_URL`/`OPENAI_API_STYLE` in `.env`. Restart the app, then use Tənzimləmələr → AI bağlantısını yoxla. The test sends synthetic text only and may consume provider quota. It does not write to SQLite. No AI results are fabricated if credentials are missing.
- For Google Sheets populate `GOOGLE_SERVICE_ACCOUNT_FILE`, `GOOGLE_DRIVE_FOLDER_ID` and `GOOGLE_SHEET_ID` locally. Tənzimləmələr → Bağlantını yoxla uses the original read-only preflight. Hesabatlar → Sinxronizasiya planı computes the real read-only plan and fingerprint. External writes are intentionally only through the approved CLI and require separate explicit confirmation; never send credentials in a chat or commit them.
- Gmail: the team's PR #66 was open/unmerged at review. This package does not merge its implementation. Demo inbox remains available. Live Gmail needs authorized test account verification and Project Lead approval.
- Keep the server on localhost; authentication/public deployment are outside the MVP. Never expose this unauthenticated app publicly. Do not run the legacy pipeline CLI and web processing at the same time against the same database.

## Changes in Professional edition
- `app/web/static/app.js`, `style.css`: redesigned overview, six metrics, progress summary, compact dark sidebar, integration cards, truthful connection states, server-backed CSV validation and confirmation, individual retry, existing mobile-friendly views.
- `app/web/workspace.py`: local guarded CSV dry-run using a temporary copy of SQLite, integration status, synthetic AI check, read-only Sheets check and plan, guarded batch and individual retry with a shared process-level lock for the new UI. Reuses existing importer, services, and business rules. No schema change.
- `app/web/server.py`, `app/web/launch.py`: workspace route registration, localhost launch and non-destructive first-run setup.
- `app/analyzer.py`: gracefully handles unavailable optional AI SDK for local browsing, preserving configured provider calls and error handling when SDK installed.
- `Start-EventRSVP.cmd`, `requirements-web.txt`: web-specific install and launch, avoiding legacy Streamlit dependency for the new interface.
- `qa/live_workspace.py`, `qa/contrast_audit.py`, `qa/browser_smoke.py`: real backend verification, static contrast and retained fixture test.

## MVP traceability
| Requirement | Implementation | Verification / limitation |
|---|---|---|
| 200 CSV invitations | Existing importer, new real dry-run and confirmation, export | Real HTTP import, idempotency and invalid CSV tested. Pending status derived; thread ID remains mandatory in existing schema. |
| Read and match inbox | Existing synthetic inbox, guarded processing, per-message retry | Actual demo inbox reads; fixture-based workflow tests. Gmail PR still pending. |
| Extract response status and participants | Existing strict structured outputs and validation | Fixture-based workflows tested; live AI unavailable without credentials and SDK. |
| Automatically update participant table | Existing transactional update and version history; existing manual review UI | Existing selected workflow and retry tests pass with injected test analyzer; no real provider request. |
| Participant panel and CSV | Real API table/cards, search/filter/sort, pagination, full and filtered CSV | HTTP CSV verified and browser search/pagination checked. |

## Verification performed in this environment
- 537 existing selected pytest tests passed (428 database/API/validation etc., 109 workflow/pipeline/retry/review etc.). Other suites could not be collected because OpenAI, Streamlit, and Google SDK dependencies were unavailable and network package install was blocked. This is not a full-suite pass.
- Real FastAPI process and temporary SQLite: 200 initial invitations, dry-run for duplicate and new row with original unchanged, invalid CSV rejected, foreign origin rejected, real import and repeat import, exported CSV count, missing AI/Sheets configuration and processing/retry errors verified.
- Browser: 48 page/viewport checks, six pages at eight widths (320–1920 px), no document-level horizontal overflow. Tested mobile menu, search, pagination, real CSV preview/import, demo inbox detail, missing-AI warning, no uncaught JavaScript page errors. Direct Chromium HTTP navigation was blocked by the environment; browser fetch calls were bridged to the actual running backend using Python HTTP, not mocked responses. Screenshots use 201 synthetic organizations (200 seed + one QA import). No participant or response data fabricated.
- 21 static color contrast pairs passed their specified 4.5:1 or 3:1 target; see `WEB_CONTRAST_AUDIT.md`. Not full WCAG 2.2 AA certification (axe, screen reader, full keyboard/zoom audit not completed).
- No external provider requests or external writes performed. Real AI and Sheets successful connection, Windows installation, and Gmail are not verified here.

## Remaining decisions and PR
Project Lead approval is needed for the new native web interface architecture, explicit pending status and optional thread ID schema migration, Gmail integration merge, and any production/authentication changes. Existing backend and previous frontend retained. This is a local source archive, not a Git commit or PR. No remote change made.

Suggested branch: `feature/eventrsvp-premium-ui-accessibility`

Suggested PR title: `feat: refine EventRSVP workspace and validate local integration actions`

Suggested description: Improves the responsive local workspace, introduces real CSV dry-run validation and guarded integration checks, reuses original pipeline and read-only Sheets preflight, preserves Streamlit and existing security rules. Selected existing tests and local HTTP/browser checks pass. Full regression/live integration/accessibility checks and schema approval remain pending.
