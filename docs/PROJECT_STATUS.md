# Project Status — Event Management Agent

**Single source of truth for execution status.** Only verified facts are
recorded here. Last updated: 2026-11-27. The roadmap after Phase 4 and the
team role distribution will be prepared later together with the team.

## Snapshot (verified 2026-11-27)

| Item | Value |
|------|-------|
| Branch | `main` |
| Latest commit (local = `origin/main`) | `65280ee` — `docs: mark Phase 3 complete` (0 ahead / 0 behind) |
| Local working tree | **Uncommitted:** Phase 4 implementation, the Sprint 1 foundation (FastAPI `app/api/`, `app/bootstrap.py`, Streamlit `app/ui/`, new `app/main.py`, `.streamlit/config.toml`, tests, `requirements.txt`, `.env.example`, `app/config.py`) and documentation (`README.md`, `docs/API.md`, `docs/SPRINT_1_FOUNDATION.md`, D12, handover documents, `.github/` templates). Nothing staged. |
| Completed phases | 0, 1, 2, 3 (approved and pushed) |
| Phase 4 | **IMPLEMENTED — AWAITING FINAL PROJECT OWNER ACCEPTANCE** |
| Sprint 1 foundation (API + Home page) | **IMPLEMENTED AND LOCALLY VERIFIED — AWAITING OWNER REVIEW** (D12) |
| Phases not started | 5 and later |
| Python / key packages | 3.13.14 · streamlit 1.67.0 · python-dotenv 1.2.4 · openai 3.60.0 · fastapi 0.165.0 · uvicorn 0.54.0 · httpx 0.29.0 · pytest 9.2.0 (`pip check` clean) |

### Test results (2026-11-27, `python -m pytest -q`)

**334 passed, 9 skipped.** All tests are offline; the suite also passes with
outbound network blocked (loopback allowed).

| Module | File | Kind | Result |
|--------|------|------|--------|
| Configuration | `tests/test_config.py` | unit | 5 passed |
| App startup | `tests/test_app_startup.py` | unit (Streamlit AppTest) | 1 passed |
| Demo dataset | `tests/test_demo_dataset.py` | fixture integrity | 38 passed |
| Database | `tests/test_db.py` | unit (temporary SQLite files) | 84 passed |
| Analyzer | `tests/test_analyzer.py` | unit (fake OpenAI client) | 138 passed |
| Analyzer live | `tests/test_analyzer.py` | live OpenAI smoke | **9 skipped — not run** |
| API | `tests/test_api.py`, `test_api_organizations.py`, `test_api_demo.py`, `test_api_analyzer.py` | FastAPI `TestClient`, temporary DBs, fake analyzer client | 49 passed |
| Bootstrap | `tests/test_bootstrap.py` | unit | 5 passed |
| UI | `tests/test_ui.py` | Streamlit AppTest routed in-process to the real API; HTTPX mock transport | 14 passed |

Manual verification (2026-11-27): bootstrap 7/0 then 0/7; Uvicorn and Streamlit
listening on `127.0.0.1` only; every endpoint over real HTTP; Swagger "Try it
out" on `/analyze` (503 `CONFIGURATION_MISSING`); browser at 1366 px and 375 px
(no horizontal page overflow, mobile navigation menu works).

Not implemented yet: end-to-end processing tests (Phase 5), Google Sheets
tests (Phase 6), dashboard tests (Phase 7), live accuracy evaluation (Phase 8).

**Important:** the Phase 4 tests use a fake OpenAI client. They verify request
construction and response handling, **not** real model accuracy and **not**
that OpenAI accepts the §5.1 schema in strict mode. No real API request has
been made.

### Pending acceptance items

1. Owner acceptance of Phase 4 (code-review fixes M1, L1–L6 applied).
2. Owner review of the Sprint 1 foundation (API, Home page, D12).
3. Commit and push (only after approval).

### Open limitations and risks

| # | Item | Severity | Owner action |
|---|------|----------|--------------|
| M2 | Live Structured Outputs acceptance of §5.1 (nullable `status` enum) and live model accuracy unverified | MEDIUM | Provide project OpenAI key and model; run the live smoke test |
| A1 | Workflow order: candidate selection before analysis vs final matching after analysis | — | **Resolved in documentation** by D13 / ARCHITECTURE §2a; implementation belongs to Phase 5 |
| A2 | Phase numbering after Phase 4 | LOW | Roadmap to be prepared later with the team |
| A3 | `.env` is read relative to the current directory, while the database path resolves relative to the project root | LOW | Run commands from the project root; change only with approval |
| A4 | Transitive dependencies are not pinned (only direct ones) | LOW | Decide on a lock file |
| A5 | No CI and no branch protection on GitHub | LOW | Owner decides (TEAM_WORKFLOW.md) |
| A6 | Original rule "one phase at a time" vs. parallel team work | LOW | Decide with the team together with the role distribution |
| A7 | Look-alike Unicode characters (e.g. fullwidth `＜`) are not neutralized as delimiters | LOW | Review in Phase 10 |
| A8 | No authentication on the API/UI (D12) — safe only on `127.0.0.1` | MEDIUM before any exposure | Design and approve authentication before deployment |
| A9 | Swagger UI / ReDoc load their assets from a public CDN; offline they render blank (`/openapi.json` still works) | LOW | Self-host assets if offline docs are required |
| A10 | Responsive layout verified by browser emulation (1366 px, 375 px), not on physical devices | LOW | Check on real devices during Phase 7 |
| A11 | Input validation used to run after the OpenAI configuration check | — | **Fixed 2026-11-27:** input is validated first (`EMPTY_INPUT` / `INPUT_TOO_LONG` / `CONTEXT_TOO_LARGE` → HTTP 400 without an API key); regression tests added |

### Outstanding dependencies and credentials

- Project OpenAI API key and model name (Phase 4 live verification, Phase 8).
- Google service account, Drive folder and Sheet (Phase 6).
- Gmail read-only access (Phase 9).
- Collaborator invitations and GitHub settings — owner only.

### Exact next step

Owner reviews Phase 4, the Sprint 1 foundation and the documentation, then
either accepts (→ commit and push) or requests changes. Phase 5 is **not
started** and requires explicit approval, including a decision on item A1.

---

## Phase history

### Phase 0 — Project Planning (COMPLETE)

- [x] Requirements, scope, statuses, required/optional fields, risks — `docs/REQUIREMENTS.md`
- [x] Architecture, matching, duplicates, schema, update rules, data model — `docs/ARCHITECTURE.md`
- [x] Owner decisions A1–A9 and technical decisions D1–D9 — `docs/DECISIONS.md`
- [x] Approved 2026-11-25; commit `73a0617`

### Phase 1 — Environment and Repository (COMPLETE)

- [x] Local Git repository, branch `main`; initial commit `adceaa1`
- [x] Python 3.13 virtual environment; dependencies installed; `pip check` clean
- [x] `app/config.py`, `.env.example` (placeholders only), `.gitignore`
- [x] `app/main.py` starts (health `ok`) with the Azerbaijani title "Tədbir İdarəetmə Agenti"
- [x] Private GitHub repository <https://github.com/eminsultanov7777/event-management-agent>; `origin` configured
- [x] Commits `98c9d10`, `8fbf71b`

### Phase 2 — Demo Dataset (COMPLETE)

- [x] `data/demo/organizations.csv` (7 synthetic organizations), `emails.json`
  (10 synthetic emails), `expected_results.json` (10 records, 12-key AI output),
  `README.md` (Azerbaijani)
- [x] `tests/test_demo_dataset.py` — 38 tests (37 in Phase 2 + 1 contact-email
  test added with the approved demo-006 fixture fix in Phase 3)
- [x] Scenarios 001–010; languages: Azerbaijani 5, English 3, Russian 2
- [x] The dataset is test data only; it is not connected to any runtime workflow
- [x] Commit `cc42d6a`; fixture fix in `ae1cd89`

### Phase 3 — Database and Data Models (COMPLETE)

- [x] `app/db.py`: 6 STRICT tables, 4 indexes, 24 triggers, `user_version` = 1,
  foreign keys, 5 s busy timeout, explicit transactions with rollback,
  idempotent organization import, append-only history, write-once matching,
  automatic state/match logging, secret redaction, review-state aggregation
- [x] Re-verified 2026-11-27 on a fresh database: `integrity_check` ok,
  `foreign_key_check` 0 rows, import 7/0 then 0/7
- [x] `tests/test_db.py` — 84 tests
- [x] Decision D10 (C1–C9); commits `ae1cd89`, `65280ee`
- Not included (Phase 5): ingestion workflow, matching, duplicate detection,
  update rules, state-transition rules

### Phase 4 — AI Email Analyzer (IMPLEMENTED, AWAITING FINAL OWNER ACCEPTANCE — uncommitted)

- [x] `app/analyzer.py`: `analyze_email` with `EmailInput`,
  `CurrentResponseContext`, `KnownRepresentative`, `AnalysisResult`; §5.1
  schema copy (drift-tested); English system prompt; Responses API
  (`store=False`, `max_output_tokens=16000`, timeout 60 s, SDK
  `max_retries=2`); structural validation; 13 error codes with Azerbaijani
  messages and redacted English details; no database access
- [x] `tests/test_analyzer.py`: 133 mock-based tests + 9 live tests (skipped)
- [x] `requirements.txt`: `openai==3.60.0`
- [x] Code-review corrections: M1 (reserved-tag neutralization incl.
  attributes, case, whitespace, `\/`, unterminated tags, context values),
  L1 (empty enum values stay invalid), L2 (context limit on text sent),
  L3 (duplicate JSON keys rejected), L4 (only `status == "completed"` is
  parsed), L5 (docstring), L6 (test tightened)
- [x] ARCHITECTURE §5.2 clarification and §9a; decision D11
- [ ] Live OpenAI smoke test — **not run** (no credentials); M2 open
- [ ] Owner acceptance
- [ ] Commit and push (after approval)

### Sprint 1 foundation — API + Home page (IMPLEMENTED AND LOCALLY VERIFIED — AWAITING OWNER REVIEW, uncommitted)

- [x] FastAPI `app.api.main:app`: `/api/v1/health`, `/organizations`,
  `/organizations/{id}`, `/demo/emails`, `/demo/emails/{id}`, `POST /analyze`;
  Swagger `/docs`, ReDoc `/redoc`, OpenAPI `/openapi.json`
- [x] `python -m app.bootstrap` (idempotent; no emails, no responses)
- [x] Streamlit multipage UI: Ana səhifə, Təşkilatlar, Demo e-poçtlar, Sistem
  haqqında; API client over HTTPX; theme and local binding in `.streamlit/config.toml`
- [x] Dependencies `fastapi==0.165.0`, `uvicorn==0.54.0`, `httpx==0.29.0`
  (Python 3.13 compatible; no other package upgraded)
- [x] 74 new offline tests (49 API, 5 bootstrap, 14 UI, 1 config, 5 analyzer
  input-order regression tests)
- [x] Input validation runs before the OpenAI configuration check (A11 fixed)
- [x] Database schema and ARCHITECTURE §5.1 unchanged; no Phase 5 code
- [x] Docs: `docs/API.md`, `docs/SPRINT_1_FOUNDATION.md`, ARCHITECTURE §1a/§9b/§11,
  REQUIREMENTS FR-14/FR-15/NFR-08, DECISIONS D12
- [ ] Owner review; commit and push after approval

### Phase 5 and later — NOT STARTED

The remaining roadmap and the team role distribution will be prepared later
together with the team. Phase 5 must follow D13 (ARCHITECTURE §2a).

## Approved decisions

- A1–A9 (owner decisions), D1–D9 (technical), D10 (database, C1–C9),
  D11 (AI Email Analyzer; Phase 4 awaiting acceptance), D12 (API and
  frontend foundation; awaiting review), D13 (candidate selection vs final
  matching; documented for Phase 5) — `docs/DECISIONS.md`

## Verification log

- **2026-11-27 — final cleanup** (D13 documented, input-validation order fixed,
  draft roadmap/role documents removed): 334 passed / 9 skipped.
- **2026-11-27 — Sprint 1 foundation:**
  - 325 passed / 9 skipped, also with outbound network blocked;
  - `pip check` clean; `git diff --check` clean;
  - real HTTP check of all endpoints; Swagger, ReDoc and OpenAPI return 200;
  - browser check at desktop and mobile widths;
  - fresh database bootstrap 7/0 → 0/7.
- **2026-11-27 — project-wide audit:**
  - 260 passed / 9 skipped, also with outbound network blocked;
  - per-module results as above;
  - `pip check` clean; Streamlit health `ok`; `git diff --check` clean;
  - schema test passes;
  - database: 6 tables / 4 indexes / 24 triggers, integrity ok;
  - secret scan of the working tree and the full Git history: none;
  - all demo addresses `.example.test`;
  - fresh clone + `py -3.13 -m venv` + `pip install -r requirements.txt` →
    260 passed / 9 skipped, Streamlit health `ok`.
- **2026-11-27 — Phase 4** after code-review corrections: 260 passed, 9 skipped.
- **2026-11-25 — Phase 3:** 127 passed; commit `ae1cd89` pushed and verified.
- **2026-11-25 — Phase 2:** 42 passed; commit `cc42d6a` pushed and verified.
- **2026-11-25 — Phase 1:** 5 passed; repository private (anonymous API 404);
  synchronized at `98c9d10`.
