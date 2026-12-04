# Phase 6 — Pre-Acceptance and Phase 7 Readiness Checklist

**Updated:** 2026-12-04  
**Scope:** Prepare Phase 6 for formal acceptance. This checklist does not authorize a Google write or Phase 7 implementation.

## Verified baseline

- Phase 5 is formally accepted; PR #59 is merged and Issue #25 is closed.
- Phase 6 code is implemented and mock-verified in PR #60.
- Recorded Phase 6 regression: 850 passed, 9 skipped; 28 targeted Google tests passed.
- The nine skipped tests are live OpenAI tests. No real OpenAI behavior or accuracy claim follows from the mock suite.
- PR #60 is open as Draft and targets `main`. The latest `main` has been integrated into the Phase 6 branch with merge commit `611a2e94a9302254f00ed917e9aa3cab5156afed`; compare now reports 22 commits ahead and 0 behind. This is a merge-based sync, not a rebase.
- GitHub Actions run #6 on the latest checked head completed successfully: 850 passed, 9 skipped; `pip check` reported no broken requirements. The nine skips are the live OpenAI tests, which were intentionally disabled.
- Live Google access has not been tested. No credentials, Drive Folder ID, or Spreadsheet ID are registered.
- Phase 7 design is approved in PR #61; Issue #35 is closed. Issues #36–#42 remain gated by Phase 6 acceptance and a separate start approval.

## Gate A — repository and branch hygiene

- [x] Integrate the latest `origin/main` into `feature/phase-6-google-sheets-sync` (merge commit `611a2e94a9302254f00ed917e9aa3cab5156afed`; 0 commits behind).
- [x] Preserve the approved Phase 5 acceptance and Phase 7 design changes from `main` during the merge.
- [ ] Confirm the resulting PR diff contains only intended Phase 6 changes.
- [ ] Confirm `.gitignore` ignores `/secrets/`; keep the service-account JSON outside the repository where possible.
- [ ] Run a secret scan against tracked files and Git history. Never print or commit credentials.
- [x] GitHub Actions full regression on the pre-merge head: 850 passed, 9 skipped; `pip check` clean.
- [ ] GitHub Actions full regression on the merge-synced head: pending.
- [ ] After rebasing onto current `main`, rerun the complete regression suite and targeted Google tests; confirm the workflow reports success on the rebased head.
- [ ] Run `pip check` and `git diff --check`.
- [ ] Update the PR description and report with the fresh commit SHA and actual test output.

Suggested PowerShell commands from the repository root:

```powershell
git fetch origin
git status --short
git switch feature/phase-6-google-sheets-sync
git rebase origin/main
```

After resolving any conflicts:

```powershell
$env:RUN_LIVE_OPENAI_TESTS = "0"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest tests/test_sheets_sync.py -q
.\.venv\Scripts\python.exe -m pip check
git diff --check
```

Do not force-push until the rebased branch has been inspected and its expected old head SHA is confirmed. Use a lease-protected update.

## Gate B — live Google read-only verification

The Project Lead must configure these values locally in the ignored `.env`:

- `GOOGLE_SERVICE_ACCOUNT_FILE`: local path to the service-account JSON key.
- `GOOGLE_DRIVE_FOLDER_ID`: designated Drive folder ID.
- `GOOGLE_SHEET_ID`: designated spreadsheet ID.

The service account must have access to both the folder and spreadsheet. The required Google Drive and Sheets APIs must be enabled.

1. Keep the JSON key out of chat and Git. Prefer a protected directory outside the repository; if stored under the repository root, use the ignored `secrets/` directory.
2. Run the read-only preflight:

```powershell
.\.venv\Scripts\python.exe -m app.check_sheets
```

3. Inspect the reported spreadsheet title, first worksheet, header state, and keyed row count.
4. Run preview only:

```powershell
.\.venv\Scripts\python.exe -m app.sync_sheets
```

5. Review every planned INSERT/UPDATE, target row, organization ID/name, and changed-field list. The preview must target the intended spreadsheet and worksheet.

**No write is authorized by this checklist.** A controlled write requires a separate explicit Project Lead approval of the exact target and preview fingerprint. Only then use:

```powershell
.\.venv\Scripts\python.exe -m app.sync_sheets --confirm-write --expected-fingerprint <approved-preview-fingerprint>
```

After writing, re-run preview and verify row counts, stable Organization IDs, representative fields, and that no unrelated rows or columns changed. Record the actual result and timestamp.

## Gate C — decisions to record before Phase 6 acceptance

- [x] Export contract follows approved D7 / ARCHITECTURE §8: one row per organization with a stored response; invited organizations without a stored response are omitted. The Phase 7 dashboard's `Cavab gözlənilir` label is a separate presentation rule and does not change the Phase 6 Sheet contract.
- [ ] Confirm the actual spreadsheet and first worksheet are the designated resources.
- [ ] Confirm whether the observed live sync result satisfies the project brief.
- [ ] Record any live API permission, quota, or worksheet compatibility issue.

The current implementation exports organizations with a stored response only. Organizations without a response are omitted. The Phase 7 dashboard design uses `Cavab gözlənilir` as a display label, not a new response status; this does not automatically change the Phase 6 sheet contract.

## Phase 6 formal acceptance criteria

- [x] Branch is synchronized with current `main` (22 ahead / 0 behind); final CI after merge-sync is pending.
- [ ] Fresh full suite, targeted tests, dependency check, diff check, and secret scan pass.
- [ ] GitHub Actions regression workflow passes on the final head.
- [ ] Read-only Google preflight succeeds against the designated folder and spreadsheet.
- [ ] Preview is reviewed and matches the approved sheet contract.
- [ ] Controlled sync is explicitly approved, executed, and independently verified.
- [ ] PR #60 is reviewed and merged into `main`.
- [ ] `docs/PROJECT_STATUS.md` and `docs/PHASE_6_ACCEPTANCE_REPORT.md` record the exact evidence and remaining limitations.

## Phase 7 start gate

Phase 7 design is already approved in `docs/PHASE_7_MANUAL_REVIEW_DESIGN.md` (PR #61 / Issue #35). Do not begin Issues #36–#42 until:

1. Phase 6 is formally accepted and PR #60 is merged into `main`.
2. The Project Lead explicitly confirms Phase 7 implementation may start.

The approved Phase 7 decisions remain authoritative. Do not reopen settled design questions or broaden the approved workflow during implementation.
