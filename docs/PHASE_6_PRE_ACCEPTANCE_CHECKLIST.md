# Phase 6 — Pre-Acceptance and Phase 7 Readiness Checklist

**Updated:** 2026-12-04  
**Scope:** Final record of Phase 6 live acceptance and PR #60 merge. The controlled Google write was separately approved by the Project Lead; Phase 7 start authorization is recorded below.

## Verified baseline

- Phase 5 is formally accepted; PR #59 is merged and Issue #25 is closed.
- Phase 6 code is implemented and mock-verified in PR #60.
- Recorded Phase 6 regression: 850 passed, 9 skipped; 28 targeted Google tests passed.
- The nine skipped tests are live OpenAI tests. No real OpenAI behavior or accuracy claim follows from the mock suite.
- PR #60 was marked Ready and squash-merged into `main` on 2026-12-04 as `0ecdfb8d301cb6067d92f8f18e57d8a6c72d6824`.
- GitHub Actions run #6 on the latest checked head completed successfully: 850 passed, 9 skipped; `pip check` reported no broken requirements. The nine skips are the live OpenAI tests, which were intentionally disabled.
- Live Google preflight succeeded on 2026-12-04 against `EventRSVP Responses` / `Лист1` (worksheet ID 0). The Project Lead reviewed and approved the seven-row plan; controlled sync completed with 7 inserts and 0 updates. A follow-up preview recognized all seven Organization IDs and planned 0 new / 7 timestamp-only updates.
- Phase 7 design is approved in PR #61; Issue #35 is closed. Issues #36–#42 remain gated by Phase 6 acceptance and a separate start approval.

## Gate A — repository and branch hygiene

- [x] Integrate the latest `origin/main` into `feature/phase-6-google-sheets-sync` (merge commit `611a2e94a9302254f00ed917e9aa3cab5156afed`; 0 commits behind).
- [x] Preserve the approved Phase 5 acceptance and Phase 7 design changes from `main` during the merge.
- [x] Confirm the resulting PR diff contains only intended Phase 6 implementation, configuration, tests, CI, and supporting documentation.
- [x] Confirm `.gitignore` ignores `/secrets/`; the Service Account JSON remained local and was not committed.
- [x] Gitleaks 8.30.1 scan recorded no findings in non-ignored project files or the 103-commit history; the Service Account JSON remained local and was not committed.
- [x] GitHub Actions full regression on the pre-merge head: 850 passed, 9 skipped; `pip check` clean.
- [x] GitHub Actions run #16 passed on the merge-synced code head `b0dd46947d937bdb120c270166e1129a1269d91a` (full regression and `pip check`).
- [x] GitHub Actions run #32 passed on the final PR #60 head (full regression suite and `pip check`). The branch was merge-synced with `main`, not rebased.
- [x] `pip check` passed in GitHub Actions run #32; `git diff --check` passed in the recorded local verification. The final documentation changes were inspected for trailing whitespace before this follow-up PR.
- [x] Update the PR description and acceptance report with live verification evidence, final head SHA, and CI result.

Branch sync with `main` has already been completed using merge commit `611a2e94a9302254f00ed917e9aa3cab5156afed`. Do not rebase or force-push this shared branch. For any further inspection, use read-only status/compare commands.

Suggested PowerShell commands from the repository root:

```powershell
git fetch origin
git status --short
git switch feature/phase-6-google-sheets-sync
git log -1 --oneline
git diff --check
```

No rebase is required; the branch already contains a merge from `main`.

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

**The checklist itself does not authorize writes.** The Project Lead separately approved the exact target and preview fingerprint on 2026-12-04. The approved command was run and returned 7 new rows, 0 updated. The follow-up preview found 7 keyed rows and 0 new rows; it reported only timestamp-column updates. No second write was performed.

```powershell
.\.venv\Scripts\python.exe -m app.sync_sheets --confirm-write --expected-fingerprint <approved-preview-fingerprint>
```

After writing, the follow-up preview verified stable Organization IDs and proposed no new rows. The actual result and timestamp behavior are recorded in `docs/PHASE_6_ACCEPTANCE_REPORT.md`.

## Gate C — decisions to record before Phase 6 acceptance

- [x] Export contract follows approved D7 / ARCHITECTURE §8: one row per organization with a stored response; invited organizations without a stored response are omitted. The Phase 7 dashboard's `Cavab gözlənilir` label is a separate presentation rule and does not change the Phase 6 Sheet contract.
- [x] Confirm the actual spreadsheet and first worksheet: `EventRSVP Responses` / `Лист1` (worksheet ID 0).
- [x] Confirm the observed live sync result satisfies the approved D7 sheet contract: seven organizations with stored responses were inserted.
- [x] Record live API permission / worksheet behavior: preflight and write succeeded; no permission or quota error. Follow-up preview has the documented timestamp-only update behavior.

The current implementation exports organizations with a stored response only. Organizations without a response are omitted. The Phase 7 dashboard design uses `Cavab gözlənilir` as a display label, not a new response status; this does not automatically change the Phase 6 sheet contract.

## Phase 6 formal acceptance criteria

- [x] Branch is synchronized with current `main` (33 ahead / 0 behind; merge-based sync, no rebase).
- [x] Full regression and dependency check passed in GitHub Actions run #16 on the code head; the final docs-updated head still needs its CI result.
- [x] GitHub Actions regression workflow run #32 passed on the final PR #60 head.
- [x] Read-only Google preflight succeeded against the designated folder and spreadsheet.
- [x] Preview was reviewed and matched the approved sheet contract (7 INSERT, 0 UPDATE).
- [x] Controlled sync was explicitly approved, executed (7 inserted, 0 updated), and followed by a read preview confirming all 7 stable IDs.
- [x] PR #60 was marked Ready for review and merged into `main` (squash merge `0ecdfb8d301cb6067d92f8f18e57d8a6c72d6824`).
- [x] PR #60 is merged into `main` (squash merge `0ecdfb8d301cb6067d92f8f18e57d8a6c72d6824`).
- [x] `docs/PROJECT_STATUS.md` and `docs/PHASE_6_ACCEPTANCE_REPORT.md` record the live evidence and remaining limitations.

## Phase 7 start gate

Phase 7 design is approved in `docs/PHASE_7_MANUAL_REVIEW_DESIGN.md` (PR #61 / Issue #35). PR #60 has merged into `main`, and the Project Lead has explicitly authorized Yunis to start Issues #36–#42 now. Phase 7 implementation is unblocked under the approved scope.

The approved Phase 7 decisions remain authoritative. Do not reopen settled design questions or broaden the approved workflow during implementation.
