# Remaining delivery proposal — Phases 9–12

Draft only. References #31–#34 and PROJECT_STATUS.md. Each phase requires previous acceptance, Project Lead authorization, separate feature branches and review. This is not an approved architecture change.

## Phase 9 — Gmail read-only (#31)

- Agree credential mechanism and least-privilege Gmail read-only scope before adding dependencies; no send, modify, attachment download or automatic replies.
- Define adapter from provider message/thread IDs, From, Subject, internalDate and supported plain-text MIME parts into the existing IncomingEmail contract. Reject malformed messages safely; define HTML-only handling and size limits with the lead.
- Reuse existing processing pipeline and duplicate identity; never bypass state guards. Decide pagination/checkpoint semantics before implementation. Avoid advancing a checkpoint past unhandled failures.
- Mock API pagination, invalid MIME, duplicate IDs, authorization errors, rate limits and partial failures. Real mailbox smoke test only after separate authorization, using a designated test account.
- Acceptance evidence: no write Gmail scopes/calls, no secrets in logs, repeat ingestion does not duplicate records, full regression passes.

## Phase 10 — reliability and security (#32)

- Inventory trust boundaries, API exposure, email prompt injection, privacy and credential storage. Keep loopback-only until an approved authentication design exists.
- Review transient failures with bounded retry/backoff and explicit terminal states; preserve existing duplicate guards and avoid retrying uncertain writes blindly.
- Review provider error redaction, minimal context, timeout budgets and recovery procedures. No schema/auth/dependency changes without approved design.
- Add mocked failure injection, regression and secret scan evidence; document remaining risks.

## Phase 11 — Docker and documentation (#33)

- Propose pinned Python 3.13 image and separate API/UI processes using approved configuration. Clarify internal service networking versus public exposure; no public port exposure without security approval.
- Persist SQLite in approved local volume; mount credentials read-only outside image; exclude secrets, caches and local DB from build context.
- Document install, bootstrap, synthetic demo, start/stop, backup/restore and troubleshooting. Test from a clean environment and record real build/start outcomes.
- Do not claim container readiness without build and smoke test.

## Phase 12 — final presentation (#34)

- Use verified facts only: problem, email-to-agent-to-SQLite-to-Sheets architecture, human review, demo, evaluation and limitations.
- Record reproducible synthetic demo script: bootstrap, ingest, inspect organization status, review decision, history, approved Sheets preview; show actual results only.
- Capture screenshots on desktop/mobile; redact secrets and real personal data. Assign speakers after team agreement.
- Final rehearsal and QA sign-off before release.

## Proposed visual UX refinement (separate approval)

After PR #63 review, validate 1366px desktop and 375px mobile layouts against existing DESIGN_SYSTEM.md. Prioritize hierarchy, concise labels, status counts, search/filter discoverability, accessible contrast, empty/error states and safe plain-text emails. Use native Streamlit components only under current design. A React/Tailwind migration, custom CSS or a new theme is a separate architecture/design proposal, not part of the approved Phase 7 work.

## Review gates

| Phase | Entry gate | Exit evidence |
|---|---|---|
| 9 | Phase 8 accepted; scope/credentials approved | adapter tests, read-only verification, regression |
| 10 | Phase 9 accepted; security design approved | failure tests, risk report, regression |
| 11 | Phase 10 accepted; container boundary approved | clean build/start, docs, backup test |
| 12 | Phase 11 accepted | verified demo, presentation and rehearsal |

No implementation, real service calls, test results or acceptance are asserted by this document.
