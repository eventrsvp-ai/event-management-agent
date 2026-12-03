# Phase 6 — Google Drive and Sheets Technical Report

**Prepared:** 2026-12-03
**Branch:** `feature/phase-6-google-sheets-sync`
**Base:** P5.18 report commit `0faa124578ae21f24289198486b6c82b4c84ed7c`
**Status:** Implementation and mocked verification complete. Full Phase 6 acceptance remains pending a real Google connection.

## Scope

Implement the approved service-account-based export of current SQLite response
state to a designated Google Sheet in a designated Drive folder. This phase
adds environment configuration, the sync service and CLI, mocked API tests,
and synchronized architecture/API/configuration documentation. SQLite schema
and Phase 5 business rules are unchanged. Google IDs and service-account
credentials were not available, so no live Google request or write was made.

## Implementation overview

- `GOOGLE_SERVICE_ACCOUNT_FILE`, `GOOGLE_DRIVE_FOLDER_ID`, and
  `GOOGLE_SHEET_ID` configure local service-account access. Credentials remain
  in a protected local directory outside Git; the repository default is empty
  so the exact local path must be configured explicitly.
- `app.sheets.sync_current_responses` reads response-bearing organizations
  from SQLite. It exports `CONFIRMED`, `PARTIAL`, `REJECTED`, and
  `NEEDS_REVIEW`; organizations without a stored response have no row, in
  accordance with approved D7 and ARCHITECTURE §8.
- `python -m app.check_sheets` performs a read-only preflight without opening
  SQLite or writing spreadsheet data. It validates credential-file
  readability, Drive folder and spreadsheet access, metadata, and worksheet
  headers, using the Sheets read-only OAuth scope.
- `python -m app.sync_sheets` previews the target worksheet and planned row
  counts by default. `--confirm-write` is required to apply writes. It uses the
  service account with Drive metadata-read and Sheets scopes.
- A:V are the managed Azerbaijani-header columns. The first worksheet must be
  empty or have the exact header row. An empty sheet receives only the header.
  Existing rows are indexed by organization ID; new response rows are
  appended, existing matches are updated in place, and unknown rows/columns
  outside A:V remain untouched.
- Duplicate IDs, keyless nonempty rows, wrong headers, and folder mismatches
  fail before response-row writes. There are no delete/clear operations.
  Writes use `RAW` input mode. Repeated serial syncs update the same
  organization row. Google API failures are retried up to three times and
  mapped to messages that suppress provider response bodies.
- The projection excludes email bodies, AI evidence, processing logs and
  credentials. Approved D7 semantics mean user edits inside managed A:V cells
  are replaced by SQLite values on the next sync. Run sync processes serially.

## Verification commands and actual results

Commands were run in the dedicated worktree with Python 3.13. All database
fixtures/checks used pytest temporary files or separate files under the OS
temporary directory. No application database exists in this worktree.

```powershell
$env:PYTHONUTF8 = "1"
$env:RUN_LIVE_OPENAI_TESTS = "0"
$env:OPENAI_API_KEY = ""
$env:OPENAI_MODEL = ""
$env:DATABASE_PATH = Join-Path $env:TEMP "ema-p6-regression.sqlite"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
git diff --check
```

Results:

- **Full Phase 5 + Phase 6 suite:** 843 passed, 9 skipped in 67.28 seconds.
  Skipped cases are the live OpenAI analyzer tests; mocks do not establish
  OpenAI or model accuracy.
- **Phase 6/config targeted tests:** 27 passed. Mock coverage includes
  service-account construction and least-privilege scopes; folder/spreadsheet
  identity checks; first-sheet/header rules; all response statuses; append
  followed by stable-ID update; duplicate/keyless row rejection; preservation
  of unrelated rows/cells; sanitized errors; missing IDs/credentials; and a
  read-only connection checks, preview-only CLI behavior, and a CLI path that
  does not create or change a missing/unconfigured database.
- **pip check:** passed; no broken requirements.
- **git diff --check:** passed on the current working diff.
- **FastAPI:** latest P6 dependency environment started on `127.0.0.1:18765`;
  health returned `ok`, database available with 7 organizations, and OpenAI
  not configured. The database was under `$env:TEMP`.
- **Streamlit:** started on `127.0.0.1:18766`; `/_stcore/health` returned
  HTTP 200 / `ok`, using the disposable API database.
- **P5 demo CLI:** separately verified in the P5.18 report using a temporary
  database; no credentialed OpenAI request was made.

## Security checks

The service account is loaded from a local file only; no credentials or IDs
are embedded in code. The requested OAuth scopes are Drive metadata read and
Sheets access. Neither provider error bodies nor email bodies are included in
logs or the Sheet projection. Sheet writes are confined to declared A:V cells
and use `RAW` values; unknown rows are preserved; destructive clear/delete
operations are absent. API and UI continue to bind only to loopback and have
no authentication, so the application remains local-development software.

Gitleaks 8.30.1 was run against current project files (excluding the ignored
local `.venv`) and the repository history after this report was prepared.
Both scans returned no findings in current project files or the 100-commit
Git history. The scanner binary and logs were kept under the OS temporary
directory. Full-directory scans that include the ignored `.venv` can match
dependency test/example strings; this final project-file scan excludes those
installed dependencies.

## Live Google verification status

**NOT VERIFIED — credentials and resource identifiers not provided.** No real
service-account credential file, Drive folder ID, or spreadsheet ID was
supplied. All Phase 6 API behaviors above were tested
with fake services; Drive permissions, spreadsheet access, actual sheet
headers, and real sync results remain unknown. Full Phase 6 completion must
not be claimed until a successful real connection and sync are observed.

Connection-only verification is read-only: no spreadsheet data is created,
overwritten, or deleted. A controlled sync may be considered only after the
preflight succeeds, the worksheet and write behavior are reviewed, and the
Project Lead confirms the specific target and plan.

## Known limitations and remaining risks

- A single local CLI process serializes its own sync operations. Separate
  processes and external editors must not write concurrently; Google Sheets
  does not enforce unique organization IDs.
- If the remote batch partially succeeds before a provider/network failure,
  rerun the serial sync. Upserts make a later run converge, but SQLite and
  Google Sheets do not share a transaction.
- The service account must be granted access to the designated folder and
  spreadsheet, and the required Drive and Sheets APIs must be enabled.
- Manual edits within managed A:V cells are overwritten on sync under D7.
  Phase 7 approve/correct/manual-match UI actions remain unimplemented.
- Real Google API quotas, permissions, rate-limit behavior and worksheet
  compatibility have not been exercised.

## Acceptance recommendation

Recommend **mocked implementation acceptance** for the code, configuration,
security boundaries, upsert contract and offline regression evidence. Do not
mark Phase 6 complete or formally accepted yet: the approved completion
criteria require a real folder/spreadsheet connection and observed data sync.
Owner-provided credentials and identifiers are the remaining external input.
