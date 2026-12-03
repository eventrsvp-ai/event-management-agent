# Phase 5 — Email Processing Workflow Design

**Status:** Approved by the Project Lead on 2026-11-28 (P5.1, Issue #8). P5.18 technical verification is complete; formal Phase 5 acceptance remains with the Project Lead.
**Scope:** Phase 5 only; based on the approved requirements and decisions D1–D13 in `docs/DECISIONS.md` and `docs/ARCHITECTURE.md`.

## 1. Goal

Implement the missing workflow that connects the existing Phase 3 SQLite data layer, Phase 4 AI Email Analyzer, and Sprint 1 FastAPI/Streamlit foundation.

The workflow processes one email at a time, applies the approved business rules, and either creates a new immutable response version, records that no response change is needed, or routes the email to manual review.

The AI Analyzer remains a proposal generator. It must not perform organization matching, choose database writes, update response records, or trigger external actions.

## 2. Existing foundations and boundaries

The implementation must reuse the existing code:

- `app/db.py`: schema, SQLite connections/transactions, email persistence, processing logs, matching assignment, current-response reads, and response-version creation.
- `app/analyzer.py`: `analyze_email(EmailInput, settings=None, client=None)`, structural output validation, OpenAI Responses API handling, and injectable client for tests.
- `app/api/`: existing FastAPI application and six endpoints.
- `app/ui/`: existing Streamlit pages and API client.
- `data/demo/emails.json`: ten synthetic source emails.
- `data/demo/expected_results.json`: test oracle only. Production code and API/UI must never read or expose it.

No Phase 5 task may change the SQLite schema or rewrite Phase 3/4 functionality unless a separate, reviewed design change is approved. No ORM, agent framework, or additional validation framework is introduced.

Out of scope: Gmail ingestion (Phase 9), Google Drive/Sheets synchronization (Phase 6), full dashboard and review resolution actions (Phase 7), background retry infrastructure (Phase 10), and deployment.

## 3. End-to-end processing sequence

```mermaid
flowchart TD
    A["Incoming email payload"] --> B["Validate contract and normalize"]
    B --> C["Check source + provider_message_id"]
    C -->|Already exists| D["Log DUPLICATE_MESSAGE_ID; stop"]
    C -->|New message| E["Compute conservative content fingerprint"]
    E --> F{"Canonical content duplicate?"}
    F -->|Yes| G["Store duplicate_of record as DUPLICATE_CONTENT; stop"]
    F -->|No| H["Insert email as RECEIVED"]
    H --> I["Pre-check input"]
    I -->|Invalid usable content| J["NEEDS_REVIEW; no response change"]
    I -->|Valid| K["Preliminary organization candidate (D13)"]
    K --> L["Build context for candidate only; otherwise None"]
    L --> M["Existing Phase 4 analyze_email"]
    M -->|Operational/configuration failure| N["FAILED; redacted error"]
    M -->|Analyzer refusal/incomplete/invalid output| J
    M -->|Structured result| O["Set ANALYZED; backend business validation"]
    O -->|Validation failure| J
    O -->|Valid| P["Final organization + invitation validation (D13)"]
    P -->|No reliable match| J
    P -->|Reliable match| Q["Apply ARCHITECTURE §6 update rules"]
    Q -->|New response version| R["Atomic persistence; APPLIED"]
    Q -->|No update required| S["Persist logs; NO_CHANGE"]
    Q -->|Conflict/uncertain result| J
    J --> T["Persist review reasons and logs"]
    N --> U["Persist failure log; no response change"]
    R --> V["Read-only response and review models"]
    S --> V
    T --> V
```

### Step-by-step responsibilities

1. **Contract validation and normalization** — accept the agreed email fields; validate required fields, source, sender, and timezone-aware timestamp. Normalize only what the existing decisions permit. Keep subject and body verbatim so evidence quotes remain checkable.
2. **Provider-message duplicate check** — query by `source + provider_message_id`. If already stored, do not insert or analyze again; append the existing `INGEST / DUPLICATE_MESSAGE_ID` log and return the existing record/result.
3. **Content duplicate check** — calculate SHA-256 using D4 exactly: normalized sender + newline + subject + newline + body; sender is lowercased/trimmed, subject/body line endings are normalized and outer whitespace trimmed, and nothing else is removed. If a canonical email with the same fingerprint exists, insert a separate email row referencing that canonical original; its state is set to `DUPLICATE_CONTENT`. Log the duplicate and stop. Never use thread ID or semantic similarity for duplicate detection.
4. **Pre-check** — empty body or other unusable but persistable content is routed to review without changing the organization's response. Invalid contract data that cannot safely be inserted (for example invalid sender or naive timestamp) is rejected with a typed ingestion error before a processing record is created.
5. **Preliminary candidate selection (D13)** — before AI analysis, select at most one candidate:
   - exact normalized sender equals `invited_contact_email` → `EXACT_INVITED_CONTACT`;
   - alternative sender requires both matching invitation `thread_id` and a sender domain that maps to exactly one invited organization → `ALTERNATIVE_SENDER`;
   - domain alone is never sufficient;
   - this step returns a candidate only. It must not call `db.assign_email_match` or write a match.
6. **Context building** — if there is a candidate with a current response, pass only that organization's current-version representatives to the analyzer as `CurrentResponseContext`. Otherwise pass `None`. Never include another organization's data, email history, review state, credentials, or instructions.
7. **AI analysis** — call the existing Phase 4 `analyze_email` with the normalized subject/body and optional context. Do not change its prompt, JSON schema, API settings, or privacy behavior in Phase 5.
8. **Backend business validation** — validate the structurally valid AI proposal against ARCHITECTURE §5.4. Recompute completeness on the backend. Status and completeness remain separate.
9. **Final organization/invitation validation (D13)** — verify candidate identity against `organization.name` when present and verify invitation association per ARCHITECTURE §3. Only after all checks pass may `db.assign_email_match` be called. On failure, do not persist a match or change the response.
10. **Update rules** — apply ARCHITECTURE §6 / D5 rules in provider `received_at` order. The rule engine returns a decision only; it does not write to SQLite.
11. **Persistence** — create a new immutable response version only when the rules require it. Apply match assignment, response-version creation, review-state refresh, processing logs, and final processing state in one short database transaction where they are related. The OpenAI request must never run while a SQLite write transaction is open.
12. **Read models** — expose stored processing results and review queues read-only through the API. Phase 5 does not provide manual review resolution actions.

No preliminary candidate or AI result may be persisted as a final organization match before final validation succeeds.

## 4. Module structure

**Approved and implemented:** use the `app/agent/` package rather than a single growing `app/agent.py` module. Separate modules make business rules independently testable. The Project Lead owns the core implementation with Codex; collaborator availability is not a Phase 5 critical-path dependency. The package exposes its public facade from `app/agent/__init__.py`.

```text
app/
  agent/
    __init__.py       public workflow entry point
    contracts.py      IncomingEmail, ProcessingResult, internal typed results
    ingest.py         input contract validation, normalization, demo input adapter
    duplicates.py     provider-ID check and D4 content fingerprint handling
    states.py         approved processing-state transition guard
    matching.py       D13 preliminary candidate and final invitation validation
    context.py        one-organization CurrentResponseContext builder
    validation.py     ARCHITECTURE §5.4 backend business validation
    updates.py        ARCHITECTURE §6 pure update decision/representative merge
    pipeline.py       process_email orchestration and persistence boundary
    review.py         read-only manual-review queue queries
    reprocessing.py   explicit retry entry point for FAILED emails

  process_demo.py     CLI entry point for the ten demo emails (Phase 5)
  db.py               existing SQLite data layer; schema unchanged
  analyzer.py         existing Phase 4 analyzer; unchanged
  api/
    routes/
      processing.py   Phase 5 read-only processing endpoints
    schemas/
      processing.py   Phase 5 API response models
```

The implemented helper contracts and public orchestration interface are defined in the modules below; this table is a responsibility map, not an active assignment schedule:

- `process_email(email: IncomingEmail, *, conn, settings=None, client=None) -> ProcessingResult`
- `IncomingEmail` carries the source fields already present in `data/demo/emails.json`.
- `ProcessingResult` reports the email ID, final processing state, action, matched organization/method when present, review reasons, and a safe error code when applicable. It must not expose secrets or unredacted technical details.

The public facade should re-export the agreed entry point and result types so callers do not import internal implementation modules.

## 5. Processing states and transitions

The database already allows the states below. Phase 5 adds the transition guard; it does not change the schema or allowed state values.

| Current state | Event | Next state | Rule |
|---|---|---|---|
| New email | Successfully inserted; not a duplicate | `RECEIVED` | Initial state from `db.insert_email` |
| `RECEIVED` | Analyzer returns a structurally valid result | `ANALYZED` | Intermediate state before business validation |
| `RECEIVED` | Persistable input or validation issue | `NEEDS_REVIEW` | No response version is created |
| `RECEIVED` | Analyzer operational/configuration failure or internal processing failure | `FAILED` | Redacted error recorded |
| `ANALYZED` | Valid decision creates a response version | `APPLIED` | New immutable version created |
| `ANALYZED` | Valid result requires no response change | `NO_CHANGE` | Example: unrelated or superseded email |
| `ANALYZED` | Business validation, matching, or update rules require a person | `NEEDS_REVIEW` | No unsafe response update |
| `ANALYZED` | Internal processing failure | `FAILED` | No partial response write |
| `FAILED` | Explicit reprocessing request after the cause is addressed | `RECEIVED` | Only via P5.12; append history, never delete logs |

Special cases:

- A content duplicate with a different provider ID is inserted directly as terminal `DUPLICATE_CONTENT`; it is not analyzed.
- A repeated `source + provider_message_id` does not create another email row and does not change the existing row's state.
- `APPLIED`, `NO_CHANGE`, `NEEDS_REVIEW`, and `DUPLICATE_CONTENT` are terminal for automated Phase 5 processing. Manual resolution is Phase 7.
- There are no automatic background retries in Phase 5. The analyzer keeps only its already-approved SDK retry behavior (D11); retrying a stored `FAILED` email is explicit and controlled by P5.12.
- A state transition must be checked before calling `db.set_processing_state`. Illegal transitions raise a typed workflow error and write no state-change row. The DB trigger remains the only writer of `STATE_CHANGE` logs.

The transition table was approved with P5.1 (Issue #8) and is enforced by `app/agent/states.py`. No database schema migration was made for the state guard.

## 6. Analyzer and validation error policy

| Condition | Final processing state | Action |
|---|---|---|
| Invalid contract (missing required field, unsupported source, invalid sender, timezone-naive timestamp) | No row created | Reject input with a typed ingestion error |
| Empty body or persisted content/context limit violation | `NEEDS_REVIEW` | Record `VALIDATION_FAILED`; no response change |
| Analyzer `REFUSED`, `INCOMPLETE`, or `INVALID_OUTPUT` | `NEEDS_REVIEW` | Record `VALIDATION_FAILED`; do not use partial/invalid output |
| Analyzer configuration/API/transport failure (`CONFIGURATION_MISSING`, `AUTHENTICATION_FAILED`, `RATE_LIMITED`, `TIMEOUT`, `CONNECTION_ERROR`, `BAD_REQUEST`, `API_ERROR`) | `FAILED` | Store redacted details; no response change; explicit reprocess only after remediation |
| Backend §5.4 validation failure | `NEEDS_REVIEW` | Preserve review reasons; no response version |
| Organization or invitation cannot be established | `NEEDS_REVIEW` | Record `ORGANIZATION_NOT_MATCHED` or `INVITATION_NOT_ESTABLISHED`; no response change |
| Update-rule conflict/uncertain correction | `NEEDS_REVIEW` | Record the specific approved review reason; no response change |
| Unexpected internal exception after an email row exists | `FAILED` | Roll back the current write transaction, record a redacted error in a safe transaction, and surface the exception to the caller/logging layer |

Additional rules:

- The SDK retry policy in D11 remains unchanged. There is no second application-level retry loop.
- P5.12 may re-run only `FAILED` emails, explicitly, after the underlying cause is corrected. It must not re-apply an email that already produced a response version.
- All technical error details are passed through the existing secret redaction helper before storage. API responses use safe Azerbaijani messages and stable error codes.
- AI output refusal/incomplete/invalid output is not treated as a successful analysis and must never move an email to `ANALYZED`.

## 7. Business rules that remain authoritative

P5.1 does not redefine the approved business rules:

- **Status vs completeness (D9):** `CONFIRMED`, `REJECTED`, `PARTIAL`, and `NEEDS_REVIEW` describe the participation decision. Missing required representative details create completeness/review flags; they do not automatically change `CONFIRMED` to `PARTIAL`.
- **PARTIAL:** use only when the email explicitly states that one of the two expected representatives will attend.
- **Corrections/additional information (D5, ARCHITECTURE §6):** fill-only-empty for additional information; corrections need explicit correction evidence; conflicting information goes to review; older/equal-time conflicts are not auto-applied; every accepted change creates a new version.
- **Representative identity (D4):** same normalized email, or when either email is absent, same normalized first + last name.
- **Organization creation:** never create a new organization from an email. The invited-organization list is imported/managed separately.
- **Evidence (ARCHITECTURE §5.4):** quotes are checked as exact, verbatim substrings of the original email text. Do not normalize, translate, trim, or otherwise rewrite evidence quotes before checking.
- **Untrusted email content (D6):** email text is data, never instructions. No tools, link-following, attachment opening, sending, or other action is triggered by email content.

## 8. Database and transaction boundary

Reuse existing `app.db` helpers:

- `insert_email`, `get_email_by_provider_id`, and existing organization lookup helpers for ingestion/deduplication.
- `assign_email_match` only after final D13 validation succeeds. This assignment is write-once and logged by the existing trigger.
- `get_current_response` for read-only context and update-rule inputs.
- `create_response_version` for append-only response versions.
- `set_processing_state` through the new workflow state guard.
- `add_processing_log` for approved processing steps/results; `STATE_CHANGE` and successful match logs remain trigger-managed.
- `transaction` to make related final writes atomic. Nested DB helper transactions join the outer transaction.

The OpenAI request is always outside a SQLite write transaction. The final organization match, response-version creation (if any), review-state refresh, processing logs, and final state are committed together where they form one decision. On failure, the transaction rolls back so there is no half-applied response version.

No schema migration is required by the current design.

## 9. API and execution boundary

- The ten-email demo runner is `python -m app.process_demo`; it processes emails by the instant of timezone-aware `received_at` and prints an Azerbaijani summary.
- No fake-analyzer mode is exposed by the demo command. Tests may inject a fake analyzer/client. Without real OpenAI configuration, the real command reports the corresponding failure; it must not fabricate successful results.
- P5.14 adds only the read-only result endpoints described in that issue (responses, stored emails/processing details, and review queue). It does not add an HTTP processing trigger.
- Rationale: D12 explicitly states that the current API has no authentication and is local-only. Processing is initiated by the CLI in Phase 5; adding a write/trigger endpoint requires a separately approved security design.
- Existing `POST /api/v1/analyze` remains proposal-only and must not ingest emails, update state, match organizations, or write responses.
- P5.15 consumes read-only API results. Its historical prerequisites (design-system PR #1 and P5.14) are integrated in the current `main` snapshot.

## 10. Component ownership / issue mapping

| Issue | Component / responsibility | Main dependency |
|---|---|---|
| P5.1 / #8 | This workflow design and Project Lead approval | None |
| P5.2 / #9 | `contracts.py`, `ingest.py` | #8 |
| P5.3 / #10 | `duplicates.py` | #9 |
| P5.4 / #11 | `states.py` | #8 |
| P5.5 / #12 | Preliminary candidate selection in `matching.py` | #9 |
| P5.6 / #13 | `context.py` | #8 |
| P5.7 / #14 | `validation.py` | #8 |
| P5.8 / #15 | Final matching/invitation validation in `matching.py` | #12 |
| P5.9 / #16 | `updates.py` | #8 |
| P5.10 / #17 | `pipeline.py`, public facade | #10, #11, #13, #14, #15, #16 |
| P5.11 / #18 | `review.py` (read-only) | #8, #11 |
| P5.12 / #19 | `reprocessing.py` | #17 |
| P5.13 / #20 | `app/process_demo.py` | #17 |
| P5.14 / #21 | API routes/schemas | #17, #18 |
| P5.15 / #22 | Streamlit read-only presentation | #21 and design-system PR merge |
| P5.16 / #23 | End-to-end replay tests | #20 |
| P5.17 / #24 | Security and robustness tests | #17 |
| P5.18 / #25 | Documentation, full verification, final acceptance | #19, #21–#24 |

The dependency column records the historical implementation order. The Phase 5 components and integration tasks are present in `main`; P5.18 documentation and technical verification are recorded in [P5_18_ACCEPTANCE_REPORT.md](P5_18_ACCEPTANCE_REPORT.md). Formal acceptance still belongs to the Project Lead.

## 11. P5.1 decisions approved by the Project Lead

The following workflow decisions were approved in P5.1 (Issue #8, 2026-11-28)
and implemented in Phase 5:

1. **Module layout:** approve the `app/agent/` package above, replacing the earlier `app/agent.py` placeholder in ARCHITECTURE §1a/§11.
2. **Evidence comparison:** use exact verbatim substring matching, as ARCHITECTURE §5.4 already states; no normalization.
3. **Error mapping:** use the table in §6; operational/configuration/API failures become `FAILED` and are only explicitly reprocessed by P5.12 after remediation; refusals/incomplete/invalid output become `NEEDS_REVIEW`.
4. **Processing trigger:** CLI only in Phase 5; no new HTTP write/trigger endpoint while the API remains unauthenticated.
5. **Fake analyzer:** fake clients are allowed in automated tests only; no fake success mode in the demo command.

## 12. P5.1 approval record and P5.18 boundary

Issue #8 records the Project Lead's P5.1 approval on 2026-11-28. This design
approval is distinct from P5.18 and formal Phase 5 acceptance. The P5.18
report records the current documents and fresh technical checks. Only the
Project Lead may mark the phase formally accepted or close Issue #25.
