# Phase 6 — Google Drive and Sheets Technical Report

**Prepared:** 2026-12-03
**Branch:** `feature/phase-6-google-sheets-sync`
**Base:** P5.18 report commit `0faa124578ae21f24289198486b6c82b4c84ed7c`
**Status:** Live Google Drive/Sheets connection and controlled seven-row synchronization verified on 2026-12-04; PR #60 merged into `main` on 2026-12-04.

## Scope

Implement the approved service-account-based export of current SQLite response
state to a designated Google Sheet in a designated Drive folder. This phase
adds environment configuration, the sync service and CLI, mocked API tests,
and synchronized architecture/API/configuration documentation. SQLite schema
and Phase 5 business rules are unchanged. Live Google verification was
subsequently performed from the Project Lead's local Windows environment; the
Service Account key remained local and was not committed.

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
- `python -m app.sync_sheets` previews the exact plan by default. It displays
  organization ID/name, INSERT/UPDATE, target row, changed column names, target
  worksheet identity and a deterministic SHA-256 fingerprint; contact values
  are omitted. A separate invocation must include both `--confirm-write` and
  `--expected-fingerprint`; source rows, worksheet contents and target are
  recomputed before writes, and any mismatch aborts. No plan is persisted.
  `--confirm-write` alone is rejected. The service account uses Drive metadata
  read and Sheets scopes.
- A:V are the managed Azerbaijani-header columns. The first worksheet must be
  empty or have the exact header row. An empty sheet receives only the header.
  Existing rows are indexed by organization ID; new response rows are
  appended, existing matches are updated in place, and unknown rows/columns
  outside A:V remain untouched.
- Duplicate IDs, keyless nonempty rows, wrong headers, and folder mismatches
  fail before response-row writes. There are no delete/clear operations.
  Writes use `RAW` input mode. Repeated serial syncs update the same
  organization row. Read and idempotent update requests retain bounded retries;
  `values.append` uses zero retries because retrying after an ambiguous network
  failure can duplicate rows. If append succeeded remotely but its response
  was lost, the next sync rereads the worksheet and reconciles the existing
  Organization ID as an update. Both Drive metadata `files.get` calls set
  `supportsAllDrives=True`, supporting My Drive and Shared Drives. API errors
  map to messages that suppress provider response bodies.
- The projection excludes email bodies, AI evidence, processing logs and
  credentials. Approved D7 semantics mean user edits inside managed A:V cells
  are replaced by SQLite values on the next sync. Run sync processes serially.

## Verification commands and actual results

Commands were run in the dedicated worktree with Python 3.13. All database
fixtures/checks used pytest temporary files or separate files under the OS
temporary directory. No application database exists in this worktree. No live
Google request or write was performed.

```powershell
$env:PYTHONUTF8 = "1"
$env:RUN_LIVE_OPENAI_TESTS = "0"
$env:OPENAI_API_KEY = ""
$env:OPENAI_MODEL = ""
$env:DATABASE_PATH = Join-Path $env:TEMP "ema-p6-regression.sqlite"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest tests/test_sheets_sync.py -q
.\.venv\Scripts\python.exe -m pip check
git diff --check
```

Results:

- **Full Phase 5 + Phase 6 suite:** 850 passed, 9 skipped in 85.59 seconds.
  Skipped cases are the live OpenAI analyzer tests; mocks do not establish
  OpenAI or model accuracy.
- **Phase 6/config targeted tests:** 28 passed. Mock coverage includes
  service-account construction and least-privilege scopes; folder/spreadsheet
  identity checks; first-sheet/header rules; all response statuses; append
  followed by stable-ID update; ambiguous append response with no retry and
  later ID reconciliation; Shared Drive request parameters; fingerprint
  approval, source/sheet/target changes, duplicate invocation and invalid or
  missing confirmation; duplicate/keyless row rejection; preservation of
  unrelated rows/cells; sanitized 403/404 errors; missing IDs/credentials;
  read-only preflight; and preview-only CLI/database-safety behavior.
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

Gitleaks 8.30.1 was run against all non-ignored project files (including the
working changes) and all Git history. Both scans returned no findings across
current project files or 103 commits. The scanner binary, scan copy and logs
were kept under the OS temporary directory. A whole-directory scan that
included ignored `.venv` dependencies produced example/test-string matches;
the final repository-only scan excluded that installed environment.

## Live Google verification (2026-12-04)

The Project Lead performed the real Google checks from the local Windows
worktree. The Service Account JSON and local `.env` were not uploaded or
committed.

1. **Read-only preflight succeeded.** `python -m app.check_sheets` returned
   `Google connection verified (read-only)`. The target spreadsheet was
   `EventRSVP Responses`; the first worksheet was `Лист1` (worksheet ID
   `0`). At preflight time the worksheet was empty with zero keyed rows.
   No spreadsheet data was written by the preflight.
2. **Preview was reviewed.** `python -m app.sync_sheets` planned seven new
   rows and zero updates, covering `ORG-001` through `ORG-007`, including
   `ORG-003` (Северный Мост Консалтинг). No contact values were printed in
   the preview.
3. **The Project Lead explicitly approved the exact fingerprint and ran the
   controlled write.** Fingerprint:
   `f5e503d9f14f1aeffe1b8768de60984455fa065b7ff2c94958daf2a9ce1d64a8`.
   The CLI returned `Sinxronizasiya tamamlandı: 7 yeni, 0 yenilənmiş sətir.`
4. **A subsequent preview read the existing rows by stable Organization ID.**
   It planned `0 new, 7 updated`; for all seven rows the only changed field
   was `Son sinxronizasiya`. No second write was performed. This confirms the
   seven IDs were found rather than planned as duplicate appends. The timestamp
   behavior is expected: preview uses a `<SYNC_TIMESTAMP>` marker while an
   applied sync writes the actual current timestamp, so a later preview sees
   column V as differing even when the business fields are unchanged.

The live read and write demonstrate that the configured Service Account had
the required access to the designated Drive folder and spreadsheet and that
the seven-row upsert completed. No credential JSON, key contents, or token
were included in repository changes.

## Known limitations and remaining risks

- A single local CLI process serializes its own sync operations. Separate
  processes and external editors must not write concurrently; Google Sheets
  does not enforce unique organization IDs.
- If a remote write succeeds but the provider/network response is lost, the
  plan fingerprint may become stale; run preview again before another write.
  Append is never retried automatically, and a subsequent plan reconciles an
  already-appended Organization ID. SQLite and Google Sheets do not share a
  transaction, and Google does not provide an atomic transaction across the
  separate header, batch-update and append requests.
- The Google Values API does not make the final plan-read/write interval
  atomic. An external editor or another process can still race after the
  recomputation and before the write; separate CLI processes are not covered
  by the in-process synchronization lock.
- The service account must be granted access to the designated folder and
  spreadsheet, and the required Drive and Sheets APIs must be enabled.
- Manual edits within managed A:V cells are overwritten on sync under D7.
  Phase 7 approve/correct/manual-match UI actions remain unimplemented.
- A preview after a completed sync reports timestamp-only updates in column V,
  because preview uses a stable placeholder and each applied sync writes a fresh
  timestamp. The stable Organization IDs prevent duplicate row appends.
- Real Google API quotas, permissions, rate-limit behavior and worksheet
  compatibility have not been exercised.

## Acceptance recommendation

The live acceptance checks are complete: read-only preflight succeeded, the
exact seven-row plan was reviewed and approved, and the controlled write
returned seven inserts with zero updates. The subsequent preview recognized
all seven stable Organization IDs and proposed no new rows. PR #60 was marked
ready and squash-merged into `main` on 2026-12-04 (merge commit
`0ecdfb8d301cb6067d92f8f18e57d8a6c72d6824`). GitHub Actions run #32 passed on
the final PR head, including the full regression suite and `pip check`. The
Project Lead has authorized Yunis to start Phase 7 Issues #36–#42 now that the
Phase 6 merge is complete.
