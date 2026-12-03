# Project Status — Event Management Agent

**Single source of truth for execution status.** This snapshot was prepared for
P5.18 on 2026-12-03. It distinguishes implementation evidence from formal
Project Lead acceptance.

## Current snapshot

| Item | Verified status |
|------|-----------------|
| Repository base | `main` commit `7a35d8533f47c9a81b374fe3e606f3e95b059533` (2026-12-01); P5.18 work is isolated in `codex/p5-acceptance`. |
| Phase 5 implementation | Present in `main`: email contract/ingestion, duplicate detection, candidate selection and final matching, context, backend validation, update rules, state guard, persistence, safe failed-email retry, demo CLI, read-only processing API/UI, fixture E2E and security tests. |
| Phase 5 acceptance | P5.18 technical verification and documentation are complete. Formal Phase 5 acceptance remains with the Project Lead; Issue #25 is open. |
| Phase 6 | Google Drive/Sheets synchronization is authorized and underway after the P5.18 technical report. |
| Phase 7 | Full dashboard search/filtering and manual approve/correct/match actions are not implemented. The current review queue is read-only. |
| Live OpenAI | No real model accuracy claim. Report live schema/API behavior only if a successful real request is performed and recorded. |
| Deployment | Local-only MVP. No authentication, approved public deployment, or production configuration. |

## P5.18 verification record

Fresh results below were run in the P5.18 worktree at base commit
`7a35d8533f47c9a81b374fe3e606f3e95b059533`, with documentation updates and a
bootstrap status-message correction. Database-dependent checks used separate
files under the OS temporary directory. Do not reuse historical counts as
current results.

| Check | Result |
|-------|--------|
| `python -m pytest -q` (with live tests explicitly disabled) | 821 passed, 9 skipped (nine live OpenAI cases), 82.46s; Python 3.13 |
| `python -m pip check` | Passed: no broken requirements |
| `git diff --check` | Passed |
| Secret scan (Gitleaks 8.30.1, tracked/current project files and Git history) | Passed: no findings in project files; no findings in 98 commits. Full ignored `.venv` scan found 17 dependency example/test string matches only; excluded from the source scan. |
| FastAPI start and health using disposable database | Passed: `/api/v1/health` returned `ok`, database available with 7 organizations, OpenAI not configured |
| Streamlit start using API and disposable database | Passed: local server started and `/_stcore/health` returned HTTP 200 / `ok` |
| Demo CLI using a separate disposable database and no OpenAI credentials | Ran safely: 10 emails, 1 content duplicate, 9 `FAILED`, exit code 1 as expected without model credentials; no real OpenAI request |
| Live OpenAI smoke test | Not run; mocks/fixtures are not live verification |

The repository test suite includes nine live OpenAI cases gated by
`RUN_LIVE_OPENAI_TESTS=1` and configured credentials. The standard P5.18
regression run should set that variable to `0`; the resulting skip count must
be reported. Fixture replay tests use fake analyzer output and blocked network
access, so they verify backend workflow behavior rather than real AI accuracy.

## Implemented Phase 5 behavior

- The public processing interface is `app.agent.process_email`; the demo CLI
  is `python -m app.process_demo`.
- Provider message identity is `source` + `provider_message_id`. A different
  message ID is stored separately; conservative content duplicates are marked
  and do not change an organization response.
- Candidate selection uses invited-contact or thread-plus-unique-domain
  evidence. Final organization and invitation validation follows analysis.
- Backend validation checks the structured proposal and email evidence.
  Update rules route conflicts and uncertain changes to review and preserve
  immutable response versions.
- Processing transitions are guarded. Failed emails can be explicitly retried
  without replaying successful or terminal messages.
- SQLite remains the source of truth. API processing/result endpoints and the
  Streamlit processing/review pages are read-only; the API does not trigger
  processing. Manual resolution actions belong to Phase 7.
- The demo processor reads synthetic email inputs, not
  `data/demo/expected_results.json`. Without OpenAI configuration, analysis-
  dependent messages fail safely; no fixture success is fabricated.

## Current limits and risks

| Item | Status / impact |
|------|-----------------|
| OpenAI schema acceptance and model accuracy | Not established by fake-client tests; requires a successful live request for API behavior and a separate evaluation for accuracy. |
| Google Drive/Sheets | Not implemented; Phase 6 needs service-account configuration and owner-provided folder/spreadsheet identifiers for real verification. |
| Manual review actions | Not implemented; Phase 7 must define approved workflows and version semantics before write endpoints. |
| Authentication / authorization | None; do not expose beyond loopback without an approved security design. |
| CI / branch protection / public deployment | Not evidenced as configured; do not claim production readiness. |
| SQLite schema changes | Protected. Any proposed schema change requires a documented design and Project Lead approval. |
| Email content | Untrusted. UI must continue to render it safely as plain text; AI output remains a proposal validated by backend code. |

## Roadmap and dependencies

1. Complete P5.18 documentation and technical verification; prepare the Phase
   5 acceptance report. Issue #25 must remain open until the Project Lead
   makes the formal acceptance decision.
2. Phase 6: implement and test Google Drive/Sheets synchronization with SQLite
   as source of truth, mocked service tests, safe upsert by organization ID,
   and no deletion/overwrite outside the approved sync contract.
3. Phase 7: prepare the manual-review design and implementation plan for
   Project Lead approval. Do not begin Phase 7 implementation before approval.
4. Phases 8–12 remain outside the current execution authorization.

The past Sprint 3 and Sprint 4 deadlines do not establish an overall project
completion percentage. Do not infer project completion from closed issues.

## Historical verification

- **2026-11-27:** prior snapshot reported 334 passed / 9 skipped and local
  API/UI checks. These results apply to the earlier source snapshot only and
  are not the P5.18 result.
- **2026-12-03 — P5.18 fresh verification:** 821 passed / 9 skipped;
  `pip check` and `git diff --check` clean; Gitleaks 8.30.1 found no secrets
  in current project files or the 98-commit history; API and Streamlit
  startup checks returned healthy results using temporary databases. The demo
  CLI no-credential safety run ended with 9 `FAILED`, 1 content duplicate,
  and expected exit code 1. Live OpenAI was not verified.

## Acceptance boundary

P5.18 may recommend technical acceptance only after its fresh checks pass and
the documents match the implementation. The Project Lead alone decides
formal Phase 5 acceptance and whether Issue #25 is closed.
