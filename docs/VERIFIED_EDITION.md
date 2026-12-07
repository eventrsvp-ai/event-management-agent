# EventRSVP AI — Verified Edition (local review build)

## Start and connection setup (Windows)
1. Extract this ZIP into a new folder (do not overwrite your team repository or its database).
2. Double-click `Setup-Connections.cmd`. Import an existing local `.env` if it contains real values, or choose OpenAI, Groq or Gemini and enter the model and your provider's actual key locally (hidden input). Optional Google Sheets and Gmail settings can be entered in the same setup. For Gmail's first OAuth authorization, use `Gmail-Authorize.cmd` with your approved Desktop OAuth client JSON and select your dedicated test account. Enter the custom event label ID in the `.env`, or run Setup again. Keep all credentials private.
3. Double-click `Start-EventRSVP.cmd`. It checks the web dependencies, installs missing packages, then serves http://127.0.0.1:8501/. A new SQLite database gets the 200 synthetic invitations; existing v1/v2 databases are backed up before migration.
4. In Settings, click AI connection check, then the live accuracy check. The latter uses a separate SQLite database with 200 invitations and the 10 official synthetic messages, measures actual model results against the test oracle (never supplied to the analyzer), and checks the resulting CSV row count, duplicate handling and referential integrity. Download the JSON report. This may consume provider credits. Do not use the offline walkthrough as evidence of live AI accuracy.
5. From Inbox, use the demo processing action to update your main local database after the live check succeeds. If configured, Gmail is restricted to a named test mailbox, a custom label and read-only OAuth. Google Sheets check/preview are read-only; real writes require the existing explicit CLI fingerprint confirmation.

`.env` contains only nonsecret defaults. No valid keys or OAuth credentials were present in the uploaded original archive or available runtime. Google resource IDs remain with the Project Lead according to `PROJECT_RESOURCES.md`. No credentials or project IDs were fabricated. Setup is local and does not send the key or print it. Restart the application after configuration changes. Never upload `.env`, service account keys or OAuth tokens to GitHub. This is an unauthenticated localhost MVP; do not expose it publicly.

## MVP traceability
| Requirement | Current evidence | Remaining limitation |
|---|---|---|
| 1. Import 200 invitations; persisted WAITING status; optional thread ID | SQLite/HTTP tests pass, 200 initial statuses and idempotent import checked; legacy API now accepts optional thread and domain too | Schema migration needs team review before merging |
| 2. Read and link replies (Gmail or demo); separate quoted replies | Demo inbox, matching and replay tests; sender/thread/invitation checks; explicit subject ID conflict detection; read-only Gmail adapter | Gmail live access unverified; subject is a conflict signal, not independent matching evidence |
| 3. AI classification, names/roles (max two), rejection reason and evidence | Structured analyzer, validation and isolated official 10-message test-double replay; evaluator compares real output when configured | No real AI API key/SDK available here; live accuracy not measured |
| 4. Auto-update, duplicate and corrections, manual review | SQLite pipeline and isolated replay tested, with test-double model responses | Live AI-to-database workflow still needs actual key |
| 5. Searchable participants, statuses and CSV export | Real SQLite/HTTP import, search/status UI, CSV export; evaluator now verifies 200 exported rows | Full regression suite not executed successfully |

## New fixes
- Correct `.env.example` template contract and `test_config.py` Gmail variable list; actual ignored `.env` retains safe local defaults.
- Atomic setup writes, import existing config, hidden AI key entry, Gmail OAuth launch helper. No fake API key included.
- Startup now checks imports, not just a stale installation marker.
- Isolated evaluation now verifies 200 invitations, duplicate CSV import, 10 stored messages, export of 200 unique IDs and foreign-key integrity, as well as analysis and workflow correctness. UI displays these checks and downloads JSON.
- Legacy import API now follows optional thread/domain rules already used by web workspace. Demo retry is restricted to demo messages; it will not unexpectedly reprocess Gmail messages.

## Actual verification in this build
- `python -m pytest -q --continue-on-collection-errors`: **585 passed, 3 failed, 20 collection errors**. All 3 failures are missing imports (`openai`, `httpx2`); other collection failures are dependency-related (not a successful full suite). The previously failing configuration test now passes. Package installation attempted but unavailable in this sandbox. See `qa-output/verified-test-summary.txt`.
- 30 targeted tests passed: setup, configuration, evaluator, migration, offline walkthrough, optional CSV, Gmail parser and prior import settings. Official replay is a test-double, not a real model result.
- Real API + isolated SQLite and Chromium with an HTTP bridge: 200 persisted initial statuses, isolated demo, missing-credential/foreign-origin guards, status chart filter, 112 light/dark responsive checks, persistent theme, onboarding and keyboard menu; no observed JavaScript errors. See `qa-output/verified-browser.txt`.
- 62 selected static contrast pairs passed. Not a full WCAG 2.2 AA audit. The Atelier theme has been retained; no comprehensive visual redesign was requested for this build.
- Live AI, Gmail and Google Sheets are unverified. No GitHub push/merge or real external writes performed. The supplied project is a standalone local review build, not a production deployment.
