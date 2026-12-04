# Phase 7 — Manual Review and Dashboard Implementation Plan

**Status:** Authorized to start. PR #60 (Phase 6) merged into `main` on
2026-12-04 (merge commit `0ecdfb8d301cb6067d92f8f18e57d8a6c72d6824`). The
Project Lead has authorized Yunis to begin Issues #36–#42 now under this
approved design. Phase 6 live Google preflight and controlled seven-row sync
were verified on 2026-12-04.

## Goal

Give an operator a safe way to inspect current response state and review
uncertain messages, then record explicit corrections or organization
matches without editing immutable history or bypassing Phase 5 business rules.

## Existing foundation

- Six Streamlit pages exist, including the processing view and a read-only
  review queue.
- FastAPI exposes current responses, response history, stored email metadata,
  safe processing logs, and review-queue read models.
- SQLite supports manual-sourced response versions, immutable history,
  write-once email-to-organization match assignment, and a `MANUAL` match
  method. The database alone does not define an operator authorization model.
- The application is local-only and has no authentication. Current APIs are
  not suitable for untrusted network exposure.

## Proposed work sequence

1. **Confirm safety and authorization boundary.** Decide whether Phase 7
   write actions stay loopback-only for the single operator or require an
   authentication design before any API mutation endpoint. Preserve the
   currently read-only API until that decision is recorded.
2. **Define review actions and audit contract.** Specify approve/no-change,
   correct response fields/status, and manually assign organization actions;
   required actor/reason fields; stale-version conflict handling; duplicate
   resolution behavior; and what may be changed in a manual version.
3. **Design API request/response schemas.** Add narrow, explicit mutation
   endpoints only after authorization is decided. Use optimistic concurrency
   against `version_id`/`updated_at`, return stable error codes, and never
   expose email bodies or AI internals unnecessarily.
4. **Validate persistence boundaries.** Reuse append-only manual response
   versions and write-once match helpers. Do not edit prior versions or
   rewrite Phase 5 state rules. If the current schema cannot store the
   approved audit information, present a schema proposal to the Project Lead
   before implementation.
5. **Build the dashboard workflow.** Add queue filters/search, response and
   source-email detail, explicit reason display, and a confirmation step for
   mutations. Keep untrusted email content rendered as plain text. Make
   read-only state visually distinct from committed manual actions.
6. **Test and review.** Use temporary SQLite databases for success, invalid
   input, stale versions, duplicate clicks, authorization failures, rollback,
   audit history, cross-organization isolation, XSS-like email content, and
   API/UI readback. Run the complete suite and security scan.

## Design questions for Project Lead approval

- Which operator actions are required: approve a valid proposal, enter a
  corrected status/details, assign an unmatched email, or mark a message as
  unrelated/duplicate?
- Must each manual action record operator identity and a free-text reason?
- Should an unresolved manual review block Phase 6 sync, or may the current
  `NEEDS_REVIEW` state be synchronized as today?
- Is loopback-only operator access sufficient, or is authentication required
  before enabling write endpoints?
- What conflict response should be shown when another action changes the
  current response after a page was opened?

## Acceptance criteria

- Manual changes create new immutable versions with source `manual`; older
  versions remain unchanged and readable.
- Organization matching is explicit, validated, write-once, and auditable.
- Phase 5 ingestion, matching, validation, and update rules are unchanged.
- Read-only and mutation capabilities are clearly separated.
- Concurrent/stale submissions cannot silently overwrite newer state.
- Email content is handled as untrusted plain text; secrets and message
  bodies do not appear in logs or error responses.
- Full offline test suite passes; API/UI workflows are verified with isolated
  databases; deployment/authentication limits are stated honestly.
- Project Lead approves the design before Phase 7 implementation begins.
