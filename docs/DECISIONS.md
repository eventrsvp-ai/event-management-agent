# Technical Decisions — Event Management Agent

Last updated: 2026-12-03. D1–D13 remain the approved architecture and business
decisions. P5.1 was approved on 2026-11-28 in Issue #8. P5.18 technical
verification is complete; formal Phase 5 acceptance remains with the Project
Lead. This status note is not formal acceptance.

## Approved by the project owner

| # | Decision | Reason |
|---|----------|--------|
| A1 | MVP supports **one event**; replies from multiple invited organizations. No multi-event management. | Minimal scope. |
| A2 | Final status definitions (REQUIREMENTS §4); `PARTIAL` = explicitly only one of two expected representatives; missing info ≠ `PARTIAL`. | Unambiguous classification. |
| A3 | Rejected organizations are recorded in SQLite and Google Sheets (organization, email, status, reason if available, explicit contact info). | Complete picture of all replies. |
| A4 | Google **Service Account** with access to one specific Drive folder and Sheet; no OAuth unless a real technical need arises. | Simplest single-user setup. |
| A5 | Google Sheets is the primary structured data destination. | Owner requirement. |
| A6 | Credentials are never committed to GitHub. | Security. |
| A7 | Python 3.13; dependency compatibility verified when each dependency is introduced. | 3.10 is end-of-life; 3.13 installed. |
| A8 | A GitHub repository is created during Phase 1; it starts empty. | Owner requirement. |
| A9 | MVP uses 10 synthetic demo emails; production uses the project's OpenAI credentials, which are not yet available. Tests may mock AI; live AI is not claimed verified without real credentials. | Honest verification. |

## Technical decisions D1–D9 (approved 2026-11-25)

| # | Decision | Detail |
|---|----------|--------|
| D1 | **SQLite** via Python's built-in `sqlite3`, no ORM. Parameterized queries; foreign keys on. Historical records (`emails` content, `response_versions`, `representatives`, `processing_logs`) are append-only. | ARCHITECTURE §7 |
| D2 | **AI JSON schema** in OpenAI strict mode: all keys required, no additional properties, `status` nullable. `INITIAL_REPLY` / `CORRECTION` require a status; `ADDITIONAL_INFO` / `UNRELATED` require `status = null` — validated by the backend. `attending_count_stated` is only an explicitly stated number; `PARTIAL` is never inferred from the count of names. Representatives must be supported by the email; the sender is a representative only when the email establishes it; non-attending contacts in a rejection are not a contradiction. All representatives are preserved; more than two → manual review flag. AI output is a proposal and never modifies database records directly. | ARCHITECTURE §5 |
| D3 | **OpenAI model** name comes only from `OPENAI_MODEL` via `app/config.py`; no hardcoded model name; missing key or model → clear Azerbaijani error, no default fallback. | ARCHITECTURE §10 |
| D4 | **Duplicates:** `source` + provider message ID is the primary identifier; different IDs always produce separate email records; thread ID is never a duplicate identifier. Conservative fingerprint (sender lowercased/trimmed; line endings normalized and outer whitespace trimmed in subject and body; nothing else removed). Exact content duplicate with a different ID → separate record marked `duplicate_of`, never changes the current response. No semantic similarity. Demo files carry explicit unique synthetic IDs. | ARCHITECTURE §4 |
| D5 | **Matching and corrections:** exact invited-contact sender is preferred; an alternative sender needs matching invitation thread ID + uniquely mapped domain + consistent identity; domain alone is insufficient; otherwise manual review. Reliable invitation association is required before any change. A status changes only via `CORRECTION` with explicit correction evidence, never just because an email is newer. `ADDITIONAL_INFO` (status null) fills only empty fields; conflicts → manual review; nothing silently overwritten. Every change creates a new response version; previous versions and emails are preserved. Ordering by provider `received_at`. | ARCHITECTURE §3, §6 |
| D6 | **Prompt injection:** email content is always untrusted, sent inside delimiters as data, cannot instruct the AI or trigger actions; no tools; backend makes all write decisions; suspicious content flagged. | ARCHITECTURE §9 |
| D7 | **Google Sheets:** one current row per organization keyed by organization ID, with columns for up to two representatives; upsert by key. SQLite keeps full history (emails, response versions, logs) so updates are auditable. Extra representatives preserved in SQLite and flagged. | ARCHITECTURE §8 |
| D8 | **Language:** UI in Azerbaijani; AI results shown with Azerbaijani labels (extracted names/positions/reasons kept as written); incoming emails in Azerbaijani, English, Russian; code identifiers, codes, prompts and schema in English. | REQUIREMENTS NFR-01, NFR-02 |
| D9 | **Missing information:** status (decision) is separate from completeness (manual review flag + missing fields). Required representative fields: first name, last name, position. Optional: representative email, contact phone, rejection reason, other contact details. `CONFIRMED` keeps its status when details are missing, with the flag set; fewer than two names without an explicit statement is not `PARTIAL`. `PARTIAL`: the second representative is not missing. `REJECTED`: missing reason stays `null` with no flag. `NEEDS_REVIEW` is a decision classification, separate from the flag. | REQUIREMENTS §4–5, ARCHITECTURE §5.4 |

## D10 — Database implementation (approved 2026-11-25, Phase 3)

Approved clarifications C1–C9 and implementation details. Previously
approved requirements and business rules are unchanged.

| # | Change | Affects | Type |
|---|--------|---------|------|
| C1 | `response_versions` stores its own `needs_manual_review` and `review_reasons` (immutable). `responses` review fields are the organization-level state: current version's reasons + reasons of the organization's emails still in `NEEDS_REVIEW`. A valid correction clears only the previous version's issue; independent pending email issues remain. | ARCHITECTURE §7 | Additive + clarified meaning |
| C2 | `response_versions.status` is the effective status after applying the email (always one of four; e.g. `CONFIRMED` carried forward for `ADDITIONAL_INFO`). AI versions need `response_type` and `source_email_id`; manual versions have `response_type = NULL`. The AI rule "ADDITIONAL_INFO → status null" applies to AI output and is preserved in `processing_logs.ai_output`. | ARCHITECTURE §5.4, §7 | Clarification + checks |
| C3 | Email content/metadata immutable; `matched_organization_id` + `match_method` write-once (NULL → value), each assignment logged; `processing_state` changes logged automatically. `MANUAL` is an allowed match method (manual matching itself is Phase 7). | ARCHITECTURE §7 | Narrow exception to "only processing_state is mutable" |
| C4 | `contact_email` = canonical invited contact (`organizations.invited_contact_email`, never overwritten); `response_sender_email` derived from the version's source email. No new column. | Fixtures ↔ §7 | Clarification |
| C5 | Only normalized sender / representative emails are stored (as §7). | §7 | No change |
| C6 | Organization columns named `organization_id` (CSV ID, primary key) and `organization_name`. | §7 | Rename |
| C7 | Representative email unique per **version** (when present). | §7 | Scope change |
| C8 | `.gitignore` also excludes `*.db-journal`, `*.db-wal`, `*.db-shm`. | `.gitignore` | Additive |
| C9 | A repeated provider message ID is logged against the existing email (`INGEST` / `DUPLICATE_MESSAGE_ID`). | ARCHITECTURE §2, §7 | Clarification |

Mandatory additions (owner): one response version per source email (partial
unique index); canonical duplicate references only (existing, same
fingerprint, never itself, never a duplicate → no chains); contact address
distinction as in C4.

Implementation details: Python `sqlite3`, STRICT tables, `PRAGMA user_version`
= 1, foreign keys on every connection, 5-second busy timeout, no WAL, explicit
`BEGIN IMMEDIATE` transactions with rollback (nested calls join the outer
transaction), parameterized SQL, append-only triggers, idempotent
organization import (conflicts raise and roll back), secret redaction in logs
that keeps JSON valid, timestamps ordered with `julianday(received_at)`,
organization names compared with NFC + `casefold()`.

Allowed values:

- `processing_state`: `RECEIVED`, `DUPLICATE_CONTENT`, `ANALYZED`, `APPLIED`,
  `NO_CHANGE`, `NEEDS_REVIEW`, `FAILED` (transitions are validated in Phase 5).
- `match_method`: `EXACT_INVITED_CONTACT`, `ALTERNATIVE_SENDER`, `MANUAL`.
- Log steps: `INGEST`, `DUPLICATE_CHECK`, `PRE_CHECK`, `ANALYZE`, `VALIDATE`,
  `MATCH`, `APPLY_UPDATE`, `REVIEW`, `STATE_CHANGE`.
- Log results: `STATE_CHANGE` → a processing state; `MATCH` → a match method,
  `ORGANIZATION_NOT_MATCHED`, `INVITATION_NOT_ESTABLISHED`; other steps →
  `OK`, `DUPLICATE_MESSAGE_ID`, `DUPLICATE_CONTENT`, `VERSION_CREATED`,
  `NO_CHANGE`, `SUPERSEDED`, `FAILED` or one of the 16 review-reason codes.

## D11 — AI Email Analyzer (Phase 4, approved for implementation 2026-11-27)

| Topic | Decision |
|-------|----------|
| API | OpenAI Python SDK `openai==3.60.0` (Python ≥ 3.10; Python 3.13 verified), Responses API `client.responses.create`. No agent frameworks, no extra validation libraries. |
| Model | Only from `OPENAI_MODEL`; no hardcoded or default model; no temperature. Missing key or model → `CONFIGURATION_MISSING`, no API call. |
| Schema | Strict JSON Schema Structured Outputs with the unchanged §5.1 schema (Python copy tested against ARCHITECTURE.md). The analyzer validates structure only: exact keys, types, enums; empty/whitespace strings → null. |
| Context | Optional `CurrentResponseContext`: already-recorded representatives of one organization (name, position, email). Supplied by the caller (Phase 5); never other organizations, email history, credentials or instructions. Used only to recognize a person; output values and evidence must come from the current email. Serialized size ≤ 5,000 characters, never truncated. |
| §5.2 | Clarified: for `ADDITIONAL_INFO`, `representatives` may include a person named in the email who matches a context representative and about whom the email gives new information; all values from the email. |
| Prompt | English system prompt (D8) with untrusted-data rules, context rules, positional `representative_1` / `representative_2` slots, no `MISSING_REQUIRED_FIELD` for `ADDITIONAL_INFO`. In data, the `<` starting any reserved-tag variant (attributes, case, whitespace/newlines, `\/`, missing `>`) becomes `&lt;`; other text unchanged. Context values are neutralized before JSON serialization; the context limit applies to the text sent. |
| Parsing | Only `status == "completed"` is parsed; `incomplete` → `INCOMPLETE`; any other or missing status → `API_ERROR` with no output. Duplicate JSON keys → `INVALID_OUTPUT`. Empty strings → null only for free-text fields; empty enum values stay invalid. |
| Verification | Mock tests do not verify real schema acceptance (nullable `status` enum) or model accuracy. §5.1 stays unchanged; no switch to `anyOf` without a demonstrated API rejection. Live integration is claimed only after a recorded successful real request. |
| Limits | Subject + body ≤ 20,000 characters; `max_output_tokens` 16,000; timeout 60 s. |
| Retries | SDK only (`max_retries=2`); no application retry loop. `INCOMPLETE`, `REFUSED`, `INVALID_OUTPUT` are never retried and never return partial output. |
| Errors | 13 stable codes with Azerbaijani user messages; English technical detail redacted (`app.db.redact_text`), ≤ 2,000 characters; API keys never exposed. |
| Privacy | `store=False` disables Responses API application-state storage; it does not guarantee non-retention. Standard abuse-monitoring logs may retain prompts and responses up to 30 days. API data is not used for training by default. Zero Data Retention / Modified Abuse Monitoring require separate approval and configuration and are not enabled or assumed. Data sent is minimized (subject, body, minimal one-organization context). |
| Tests | Standard suite uses a fake client (request construction and response handling, not model accuracy). Live smoke test runs only with `RUN_LIVE_OPENAI_TESTS=1` plus configured key and model; otherwise skipped and never reported as verified. |
| Boundary | Phase 5 owns orchestration, organization matching (including choosing the context's organization), duplicate detection, §5.4 business validation, merging and all database writes. These responsibilities are implemented in `app/agent/`; P5.18 verifies the implementation and documentation. |

## D12 — HTTP API and frontend foundation (Sprint 1, 2026-11-27)

Implemented on the owner's instruction for the Sprint 1 specification and
preserved as the API/frontend foundation. The review status in this dated
decision record describes the state when D12 was written on 2026-11-27; it is
not a statement about current Phase 5 acceptance. Business rules and the §5.1
analyzer schema were not changed by D12.

| Topic | Decision |
|-------|----------|
| API framework | FastAPI `0.165.0` served by Uvicorn `0.54.0`; HTTPX `0.29.0` as the direct HTTP client (Streamlit → API and FastAPI `TestClient`). All Python 3.13-compatible; added without upgrading any installed package. No other framework; one monorepo. |
| Structure | `app/api/` (`main.py`, `dependencies.py`, `routes/`, `schemas/`); application `app.api.main:app`. |
| Versioning | All endpoints under `/api/v1`. |
| Documentation | Swagger UI `/docs`, ReDoc `/redoc`, OpenAPI `/openapi.json`; Azerbaijani summaries and descriptions; Pydantic request/response models with examples. |
| Initial Sprint 1 endpoints | `GET /health`, `GET /organizations`, `GET /organizations/{id}`, `GET /demo/emails`, `GET /demo/emails/{id}`, `POST /analyze` (see current `docs/API.md` for the expanded API). |
| Boundaries | Organization and demo source endpoints are read-only; `expected_results.json` is never exposed. `/analyze` still wraps `analyze_email` only: it does not run the Phase 5 pipeline. The separate Phase 5 CLI ingests and processes demo messages. |
| Errors | `{"detail": {"code", "message"}}` with Azerbaijani messages; analyzer errors map to HTTP 400/422/429/502/503/504 with the `AnalyzeResponse` body; technical `error_detail` is not returned. |
| Bootstrap | `python -m app.bootstrap`: `init_db` + `import_organizations` (idempotent); never ingests emails or creates responses. API endpoints never create a database. |
| Frontend | Streamlit stays the frontend: `st.navigation`, `app/ui/api_client.py` (HTTPX, non-secret `API_BASE_URL`), native components, theme in `.streamlit/config.toml`. The original D12 foundation had four pages; Phase 5 added processing-status and read-only review-queue pages. UI pages never import `app.db` or `app.analyzer`; the OpenAI key never reaches the UI. |
| Authentication | **None** in the local MVP — no Login/Sign Up (no approved requirement). Must be designed and approved before any exposure beyond local development. |
| Local security | API and Streamlit bind to `127.0.0.1`; no CORS middleware (the UI calls the API server-side); Streamlit usage statistics off; developer toolbar minimal; no logging of secrets or email bodies by the application. |
| Tests | All offline: API via `TestClient` with temporary databases and a fake analyzer client; UI via Streamlit `AppTest` routed in-process to the real API. |

## D13 — Preliminary candidate selection vs final matching (approved 2026-11-28)

Architectural clarification of D5 / D11, approved with the Phase 5 workflow
in Issue #8. Implemented in `app/agent/matching.py` and orchestrated by
`app/agent/pipeline.py`. Details: ARCHITECTURE §2a.

| Step | Rule |
|------|------|
| Before analysis | A **candidate** organization may come only from the exact invited contact or from the alternative-sender conditions that do not need the AI output (invitation thread + uniquely mapped domain). Domain alone is never enough. |
| Context | Only the candidate's current-response context may be sent to the analyzer. |
| After analysis | Final identity (consistent `organization.name`) and invitation association are validated, with §5.4. |
| Persistence | No final match is stored before validation; `assign_email_match` only after success. |
| Failure | Unmatched, inconsistent or ambiguous → manual review; current response unchanged. |

## Phase 5 implementation record (P5.18 technical verification complete)

This is an implementation-status record, not a new architecture decision or
formal Phase 5 acceptance. The approved workflow is implemented across
`app/agent/` and `app/process_demo.py`; read-only processing endpoints and
Streamlit status/review views are also present. P5.18 records fresh
verification separately. Real OpenAI behavior and accuracy remain unverified
unless a successful live request is explicitly recorded.

## Phase 6 implementation record (mock-verified; real connection pending)

This records implementation details under existing owner decisions A3–A6 and
D7; it is not a new business-rule decision. `app.sheets` reads the current
organization responses from SQLite and maps each response-bearing
organization to one Azerbaijani-header row. The explicit
`python -m app.sync_sheets` command validates the configured Drive folder and
spreadsheet, then upserts by stable `organization_id` in column A. Confirmed,
partial, rejected, and review-required responses are included; organizations
without a stored response are omitted, matching ARCHITECTURE §8.

Only the managed A:V cells are updated. Existing unknown rows and columns
outside that range are preserved; no delete/clear call is made. Existing D7
policy allows SQLite values to replace manual edits inside managed cells.
Duplicate IDs, unkeyed nonempty rows, invalid headers, and folder/spreadsheet
mismatches fail before response-row writes. SQLite schema and Phase 5
processing rules are unchanged. Service-account OAuth scopes are limited to
Drive metadata read and Sheets access. Real Google API access remains
unverified without the owner's credential file, folder ID, and spreadsheet ID.

## Phase 7 implementation record (awaiting Project Lead review)

Implements the approved design (PHASE_7_MANUAL_REVIEW_DESIGN.md, P7-1..P7-9);
no new business rule. Statuses, Phase 5 update rules and the Phase 6 sheet
mapping are unchanged. Small choices made inside the approved design, listed
so the Project Lead can confirm or change them:

1. **approve refuses a no-op** (`INVALID_DECISION`) when the recomputed
   reasons equal the current version's reasons — it would add a version that
   changes nothing.
2. **correct with `expected_version_id = null`** is allowed only when the
   organization has no response yet (first manual response).
3. **APPLIED "created after review"** is checked as
   `version.created_at >= time the email entered NEEDS_REVIEW`.
4. **Allowed `Origin` is fixed** to the Streamlit UI on port 8501
   (`127.0.0.1` / `localhost`). The UI calls the API server-to-server and
   sends no `Origin`; the custom header and JSON-only rule still apply.
5. **Email `reason` filter** matches the email's pending review reasons
   (the ones that keep it in `NEEDS_REVIEW`), not its whole history.
6. **CSV export** has one row per invited organization (23 columns, listed in
   API.md); organizations without a response show "Cavab gözlənilir".
7. **UI offers APPLIED** only when the organization's current version is
   manual; otherwise it tells the reviewer to correct first. The API still
   enforces all six APPLIED checks.

## Superseded

- Earlier D6 (service account vs OAuth) → A4.
- Earlier D10 (Python version) → A7.
- Per-participant status and one Sheets row per participant → per-organization
  responses with version history (A2, D5, D7).
- Sheets keyed by response ID → keyed by organization ID (D7).
- "Newest email wins" → D5 update rules.
- AI confidence score / threshold → removed; review is driven by evidence and
  explicit rules (D2).
- Representative email as a required field → optional (D9).
- Cap of two representatives per response → no cap; extras flagged (D2, D7).
