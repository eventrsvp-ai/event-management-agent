# Integrated QA — Phases 7–9 and release readiness

This branch is a disposable combined verification candidate. It takes the
Phase 7 PR #63 head (3b39b070071517dd27fc6fe55f13fc38f8311717), adds the Phase 8 PR #65 head changes
(660d0f9cd36a126e41b0426646bb8671872fee9d) and Phase 9 PR #66 head changes (478eeb59f9a72885343b267ce3431da77a2458f1), and combines the README
sections. The original PRs and main are unchanged. Do not merge this
aggregate draft PR; individual phases must follow their acceptance order.

## Acceptance checklist

| Gate | Status / evidence required |
|---|---|
| Phases 0–6 | Existing approved main; Phase 6 live Google check documented |
| Phase 7 (#29, #36–42) | PR #63 pending review and integration; validate full manual review, UI and API |
| Phase 8 (#30) | PR #65 standalone CI passed; combined CI and live accuracy/latency/cost evaluation required |
| Phase 9 (#31) | PR #66 standalone CI passed; combined CI and controlled Gmail live preview/intake required |
| Phase 10 (#32) | Security design, privacy, exposure/auth boundary, recovery, backup and operations plan require approval |
| Phase 11 (#33) | Docker target and packaging design, clean build/startup and operator documentation require approval |
| Phase 12 (#34) | Audience, presentation format, evidence and demo plan require approval |

## Live prerequisites — project lead / authorized operator

Never paste credentials into a chat, issue or PR. Use protected local
files or an approved secret manager. Do not use a personal connected
mailbox or invent resource identifiers. No real email transfer without
approved data handling.

- Select and configure the approved OpenAI model and local API key.
  Run the synthetic-only evaluator with RUN_LIVE_OPENAI_TESTS=1 and
  `python -m tests.phase8_evaluation --live`. If cost is assessed, pass
  the verified selected-model rates; capture the JSON report locally.
- Enable Gmail API in the approved cloud project, provision an authorized
  user grant with exactly gmail.readonly, and set GMAIL_TOKEN_FILE,
  GMAIL_MAILBOX and GMAIL_LABEL_ID in the ignored local .env. Follow
  PHASE_9_GMAIL.md for controlled test messages and a disposable DB.
  First run --check, then a narrowly filtered --query preview.
  Only after consent use --apply --allow-openai; verify mailbox unchanged.
- Review combined CI, actual live discrepancies and logs; repeat the
  full suite after each approved merge. No real calls from CI.
- Retain the local-only boundary until authentication/exposure design
  is approved. Keep production deployment, Docker and presentation
  work in separate approved phase scopes.

The combined offline suite is evidence of compatibility for this exact
snapshot only. A passing fixture does not establish live model accuracy,
Gmail permissions, cost, production security or formal acceptance.
