# Architecture — Event Management Agent

Approved foundation: 2026-11-25. Updated for Phase 3 (D10), Phase 4 (D11),
Sprint 1 (D12), and the Phase 5 workflow approved by the Project Lead on
2026-11-28 (P5.1, Issue #8). P5.18 technical verification is complete and
Phase 5 was formally accepted by the Project Lead on 2026-12-04:
[PHASE_5_WORKFLOW_DESIGN.md](PHASE_5_WORKFLOW_DESIGN.md). Implementation status:
[PROJECT_STATUS.md](PROJECT_STATUS.md).

Scope: **one event**, many invited organizations, two expected
representatives per organization.

## 1. Data flow

```
email files (Phase 9: Gmail, read-only)
        │
        ▼
   ingest + duplicate check ──► analyzer (OpenAI, structured output)
                                        │  (proposal only)
                                        ▼
                                backend validation
                                        │
                                        ▼
                        organization & invitation matching
                                        │
                                        ▼
                         update rules (new response version?)
                                        │
                                        ▼
                    SQLite  (source of truth, append-only history)
                          │                       │
                          ▼                       ▼
              Streamlit dashboard        Google Sheets sync
              (view, review, correct)    (service account, one current
                                          row per organization)
```

The AI returns a **proposal**. Only backend code, after validation and the
rules below, writes to the database.

## 1a. Layers and their status (D12)

| # | Concern | Responsibility | Module | Status |
|---|---------|----------------|--------|--------|
| 1 | Email analysis | Analyze ONE email; return a §5.1 proposal or a controlled error | `app/analyzer.py` | Implemented; real OpenAI behavior and accuracy not verified |
| 2 | Backend API | UI/client reads, filters, CSV export, one-email proposal analysis and Phase 7 manual-review decisions; no workflow trigger | `app/api/` | Implemented; the only writes are the four `/api/v1/review/...` routes (§9c) |
| 3 | Email processing workflow | Ingestion, duplicates, validation, matching, update rules, retry | `app/agent/`, `app/process_demo.py` | Implemented in Phase 5; P5.18 verified and formally accepted |
| 4 | Database persistence | Seven STRICT tables, append-only history, access helpers | `app/db.py` | Implemented; schema version 2 (Phase 7 adds `manual_resolutions`) |
| 5 | Google Drive / Sheets sync | Service-account sync of current SQLite responses, upserted by organization ID | `app/sheets.py`, `app/sync_sheets.py` | Implemented and mock-tested; real Google connection not verified |
| 6 | Frontend presentation | Azerbaijani Streamlit UI; talks to API only | `app/main.py`, `app/ui/` | Six pages: dashboard with filters and CSV, email inbox with filters, review queue with decision forms (Phase 7) |

The current runtime shape:

```
Browser ─► Streamlit (six pages, 127.0.0.1:8501)
                │ HTTPX / API_BASE_URL
                ▼
           FastAPI (read APIs + POST /analyze proposal + POST /review/..., 127.0.0.1:8000)
             │                  │                       │
             ▼                  ▼                       ▼
       SQLite reads,      demo source JSON       analyzer proposal ─► OpenAI
       history and        (read-only API)         (no DB writes)
       manual decisions
       (app.agent.manual_review)

CLI: app.process_demo ─► app.agent pipeline ─► app.analyzer
                         │                         │
                         ▼                         └── OpenAI request outside DB write transaction
                    SQLite source of truth

CLI: app.sync_sheets ─► SQLite current-response projection ─► Drive metadata check
                                           │                         │
                                           └─────────────────────────┴─► Sheets API
                                                        (explicit local command)
```

Google Sheets synchronization is implemented as an explicit CLI; it does not
add an HTTP write endpoint or run automatically after email processing.
Gmail (Phase 9) remains unimplemented. Real Google API access is unverified
until owner-provided credentials and identifiers are configured.

## 2. Email processing workflow

1. **Validate and ingest** — validate `IncomingEmail`; same `source` +
   `provider_message_id` already stored → log `DUPLICATE_MESSAGE_ID` against
   the existing row and stop.
2. **Content duplicate check** (§4) — same fingerprint as a stored email →
   store a separate email row with `duplicate_of_email_id`, log
   `DUPLICATE_CONTENT`, and stop without analysis or response change.
3. **Pre-check** — an empty body is routed to `NEEDS_REVIEW`.
4. **Candidate and context** (§2a) — choose at most one preliminary candidate
   from sender/thread metadata; pass only that organization's current response
   context to the analyzer.
5. **Analyze** — call the Responses API with untrusted email text as data.
   The request is outside a SQLite write transaction. Tests inject fake output.
6. **Validate** (§5) — validate structure, allowed combinations, evidence and
   supported values; invalid proposals do not change the response.
7. **Final match** (§3) — validate organization identity and invitation
   association after analysis; failure routes to review.
8. **Apply updates** (§6) — resolve correction/additional-information rules,
   chronology, stale state, completeness and conflicts.
9. **Persist** — atomically save related match, response version, review state,
   processing logs and terminal state. Response history remains append-only.
10. **Read models** — API and Streamlit expose processing results and the
    review queue read-only. Approval/correction/manual-match actions are Phase 7.
11. **Demo execution** — `python -m app.process_demo` processes the ten
    fixtures in `received_at` order. Google Sheets synchronization is Phase 6
    and is not part of the current pipeline.

### 2a. Candidate selection vs final matching (D13, implemented in Phase 5)

The analyzer's optional current-response context (§9a, D11) must be chosen
before step 4, while final matching (step 6) needs the analyzer's
`organization.name`. These are two distinct steps:

1. **Preliminary candidate selection (before analysis).** Only the exact
   invited contact (§3 rule 1) or the reliable alternative-sender conditions
   that do not need the AI output (invitation thread ID + sender domain mapped
   to exactly one invited organization, §3 rule 2) may name **one** candidate
   organization. Domain alone never does. No candidate → no context.
2. **Context.** Only that candidate's current-response context
   (representatives of its current version) may be sent to the analyzer;
   never other organizations' data.
3. **Final validation (after analysis).** Organization identity is validated
   with the analyzer output (`organization.name` consistent, §3 rule 2) and
   invitation association is checked (§3 rule 4), together with §5.4.
4. **Persistence.** `assign_email_match` is called only after final
   validation succeeds — no final match is stored for a candidate.
5. **Failure.** No candidate, an inconsistent candidate or an ambiguous
   result → manual review (`ORGANIZATION_NOT_MATCHED` /
   `INVITATION_NOT_ESTABLISHED`); the current response is not changed.

## 3. Organization and invitation matching

The invited-organization dataset stores, per organization: name, invited
contact email, email domain and invitation thread ID.

1. **Preferred:** the normalized sender address exactly equals the
   organization's invited contact email.
2. **Alternative sender** — accepted automatically only when **all** hold:
   * the email's thread ID equals the organization's invitation thread ID;
   * the sender's domain maps to exactly one invited organization, and it is
     this one;
   * the organization identity in the email (AI `organization.name`, if
     present) is consistent with this organization.
3. **Domain match alone is never sufficient.**
4. **Invitation association** is established when the thread ID equals the
   organization's invitation thread ID, or the sender is the exact invited
   contact and the reply is about participation (`response_type` is not
   `UNRELATED`).
   An email in another invited organization's known thread is rejected even
   when its sender matches this organization's invited contact.
5. **Organization-name comparison** uses `db.normalize_name` (NFC,
   case-folding and collapsed whitespace). For names containing Azerbaijani
   letters, apply Turkic casing first (`I` → `ı`, `İ` → `i`); these two
   lowercase forms remain distinct. No transliteration or fuzzy matching is
   used.
6. If organization identity or invitation association cannot be established
   reliably → manual review (`ORGANIZATION_NOT_MATCHED` /
   `INVITATION_NOT_ESTABLISHED`). The current response is not changed.

## 4. Duplicate detection

1. **Primary identifier:** `source` + `provider_message_id` (unique).
   Gmail: the API message `id`. Demo: an explicit synthetic ID in each file
   (e.g. `demo-001`); a file without an ID, or with a repeated ID, is refused
   at load time with an error.
2. **Different message IDs always produce separate email records.**
3. **Thread ID is never a duplicate identifier** — several legitimate
   replies can share a thread. It is used only for context and §3.
4. **Content fingerprint:** SHA-256 of
   `sender + "\n" + subject + "\n" + body`, after conservative
   normalization only:
   * sender address: lowercase, trim whitespace;
   * subject and body: convert `\r\n` and `\r` to `\n`; trim leading and
     trailing whitespace;
   * signatures, quoted text, punctuation and all other content are kept.
5. **Exact content duplicate with a different message ID:** stored as its
   own email record with `duplicate_of_email_id` set to the original; never
   analyzed again and never changes the organization's current response.
6. **No semantic similarity** is used for duplicate detection.
7. **Representative identity** (within an organization): same normalized
   email; if either has no email, same normalized first + last name;
   otherwise different people.

## 5. AI output schema and backend validation

### 5.1 JSON schema (OpenAI strict structured output)

All keys are required; additional properties are prohibited.

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["response_type", "status", "organization", "representatives",
               "attending_count_stated", "rejection_reason", "contact_details",
               "evidence", "missing_fields", "needs_manual_review",
               "review_reasons", "contains_instructions"],
  "properties": {
    "response_type": {
      "type": "string",
      "enum": ["INITIAL_REPLY", "CORRECTION", "ADDITIONAL_INFO", "UNRELATED"]
    },
    "status": {
      "type": ["string", "null"],
      "enum": ["CONFIRMED", "REJECTED", "PARTIAL", "NEEDS_REVIEW", null]
    },
    "organization": {
      "type": "object",
      "additionalProperties": false,
      "required": ["name", "evidence"],
      "properties": {
        "name":     { "type": ["string", "null"] },
        "evidence": { "type": ["string", "null"] }
      }
    },
    "representatives": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["first_name", "last_name", "position", "email", "missing_fields"],
        "properties": {
          "first_name": { "type": ["string", "null"] },
          "last_name":  { "type": ["string", "null"] },
          "position":   { "type": ["string", "null"] },
          "email":      { "type": ["string", "null"] },
          "missing_fields": {
            "type": "array",
            "items": { "type": "string", "enum": ["first_name", "last_name", "position"] }
          }
        }
      }
    },
    "attending_count_stated": { "type": ["integer", "null"] },
    "rejection_reason":       { "type": ["string", "null"] },
    "contact_details": {
      "type": "object",
      "additionalProperties": false,
      "required": ["name", "position", "phone", "email"],
      "properties": {
        "name":     { "type": ["string", "null"] },
        "position": { "type": ["string", "null"] },
        "phone":    { "type": ["string", "null"] },
        "email":    { "type": ["string", "null"] }
      }
    },
    "evidence": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": ["quote", "supports"],
        "properties": {
          "quote":    { "type": "string" },
          "supports": {
            "type": "string",
            "enum": ["status", "organization", "representative",
                     "rejection_reason", "correction", "additional_info"]
          }
        }
      }
    },
    "missing_fields": {
      "type": "array",
      "items": { "type": "string", "enum": ["representative_1", "representative_2"] }
    },
    "needs_manual_review": { "type": "boolean" },
    "review_reasons": {
      "type": "array",
      "items": {
        "type": "string",
        "enum": ["AMBIGUOUS_DECISION", "ORGANIZATION_UNCLEAR", "CONFLICTING_INFORMATION",
                 "MISSING_REQUIRED_FIELD", "MORE_THAN_TWO_REPRESENTATIVES",
                 "SENDER_RELATIONSHIP_UNCLEAR", "REFERS_TO_ATTACHMENT",
                 "SUSPICIOUS_INSTRUCTIONS", "OTHER"]
      }
    },
    "contains_instructions": { "type": "boolean" }
  }
}
```

### 5.2 Field meaning

- `representatives` — people the email states **will attend**. Names and
  positions must be supported by the email. The sender is included only if
  the email establishes that the sender attends. Non-attending contact
  persons go to `contact_details`. No upper limit in the schema, so no data
  is silently dropped. For `ADDITIONAL_INFO`, also a person named in the
  email who matches a representative from the caller-supplied current
  response context and about whom the email gives new information. All
  values must come from the email itself. (Approved clarification, D11.)
- `attending_count_stated` — a number **explicitly stated** in the email
  ("one of us", "two people"); otherwise `null`. Never derived from the
  number of names.
- `missing_fields` (per representative and per response) — the AI's
  suggestion; the backend recomputes both (§5.4) and uses its own result.
- `needs_manual_review`, `review_reasons` — the AI's suggestion; the backend
  can add flags but never removes a flag it determined itself.

### 5.3 Null and empty values

1. Every key is always present; unstated values are `null` — never omitted,
   never `""`, never placeholders such as "N/A".
2. Lists are `[]` when empty, never `null`.
3. The backend converts empty or whitespace-only strings to `null` before
   validation.
4. Names, positions and reasons are stored as written; never translated.

### 5.4 Backend validation rules

Validation failure → the email is marked for manual review and no response
version is created.

1. **Schema** — JSON matches §5.1.
2. **`response_type` ↔ `status`:**
   * `INITIAL_REPLY`, `CORRECTION` → `status` must be non-null;
   * `ADDITIONAL_INFO`, `UNRELATED` → `status` must be `null`.
3. **Evidence** — every `quote` must appear verbatim in the email text;
   `INITIAL_REPLY` / `CORRECTION` need at least one `status` quote;
   `CORRECTION` needs at least one `correction` quote (§6).
4. **Email formats** — representative and contact emails must be valid if
   present.
5. **Consistency** (flag `CONFLICTING_INFORMATION`):
   * `PARTIAL` with `attending_count_stated` not `1` or `null`;
   * `PARTIAL` with more than one representative;
   * `CONFIRMED` with `attending_count_stated = 1`;
   * `REJECTED` with any representative listed (people stated to attend);
   * `rejection_reason` present when `status` is not `REJECTED`.
   Names of non-attending contacts in a rejection are **not** a conflict.
6. **Completeness** (backend-computed, REQUIREMENTS §5):
   * `CONFIRMED` — expects 2 representatives; each must have `first_name`,
     `last_name`, `position`; anything missing → `MISSING_REQUIRED_FIELD`.
   * `PARTIAL` — expects 1; missing required fields → `MISSING_REQUIRED_FIELD`;
     the second is not missing.
   * `REJECTED` — expects 0; missing rejection reason → no flag.
   * More than 2 representatives → all kept; `MORE_THAN_TWO_REPRESENTATIVES`.
   * `NEEDS_REVIEW` status → flag always set.
7. **Suspicious content** — `contains_instructions = true` →
   `SUSPICIOUS_INSTRUCTIONS`.

Backend-only review reasons: `ORGANIZATION_NOT_MATCHED`,
`INVITATION_NOT_ESTABLISHED`, `VALIDATION_FAILED`,
`CORRECTION_WITHOUT_EVIDENCE`, `STATUS_CHANGE_WITHOUT_CORRECTION`,
`OUT_OF_ORDER_CONFLICT`, `ADDITIONAL_INFO_WITHOUT_RESPONSE`.

## 6. Update rules (corrections, additional information, ordering)

Applied only after validation passed and organization **and** invitation
association are reliable (§3). Emails are processed in order of provider
`received_at`, never processing order. "Current" = the organization's
current response version.

| # | Situation | Result |
|---|-----------|--------|
| 1 | No current version; `INITIAL_REPLY` or `CORRECTION` | Version 1 is created with the given status (including `NEEDS_REVIEW`). |
| 2 | No current version; `ADDITIONAL_INFO` | No change; manual review (`ADDITIONAL_INFO_WITHOUT_RESPONSE`). |
| 3 | Newer `INITIAL_REPLY`, same status as current | Only empty fields are filled (new version if anything filled). Conflicting values → manual review; nothing overwritten. |
| 4 | Newer `INITIAL_REPLY`, different status | No change; manual review (`STATUS_CHANGE_WITHOUT_CORRECTION`). A status never changes only because an email is newer. |
| 5 | Newer `CORRECTION` with `correction` evidence and status `CONFIRMED` / `REJECTED` / `PARTIAL` | New version from the correction; previous version preserved. Same status: fields the correction leaves `null` carry forward. Changed status: representatives come only from the correction (matched to previous ones by §4.7 to carry their unstated fields); `REJECTED` has none. |
| 6 | `CORRECTION` without `correction` evidence | No change; manual review (`CORRECTION_WITHOUT_EVIDENCE`). |
| 7 | Newer `CORRECTION` or `INITIAL_REPLY` with status `NEEDS_REVIEW` | No change; manual review. |
| 8 | Newer `ADDITIONAL_INFO` (`status = null`) | Only previously empty fields are filled (new version if anything filled). Conflicting values → manual review. Existing values are never overwritten. |
| 9 | `UNRELATED` (e.g. out-of-office) | No change; email stored and logged; visible in the email list. |
| 10 | Email older than the current version's source email | No automatic change. If it conflicts with the current version → manual review (`OUT_OF_ORDER_CONFLICT`); otherwise logged `superseded`. |
| 11 | Same `received_at` as the current source email and conflicting | No change; manual review. |

A detail-only correction that does not restate the participation decision
is `ADDITIONAL_INFO`; if it conflicts with existing values it goes to manual
review (rule 8). The reviewer's decision creates a new version
(`source = manual`).

**Ordering watermark (Phase 7, P7-3).** Rules 10 and 11 compare a new email
with the `received_at` of the latest **AI** version's source email
(`pipeline.ordering_watermark`). A manual version has no source email and does
not move the watermark, so an email newer than the last AI-applied email is
still processed normally after a manual decision; an older one is still
`OUT_OF_ORDER_CONFLICT` / superseded.

## 7. Data model (implemented in Phase 3 — `app/db.py`, DECISIONS D10)

SQLite (`sqlite3`, STRICT tables), schema version tracked with
`PRAGMA user_version` (currently 2; `init_db` upgrades 0/1 → 2 by adding
`manual_resolutions`, nothing else changes). Historical records are **append-only**
and protected by triggers: `emails` (content and metadata), `response_versions`,
`representatives`, `processing_logs`; `organizations` are import-only.

**organizations** — organization_id (CSV ID, primary key), organization_name,
normalized_name (NFC + casefold + collapsed spaces), invited_contact_email
(normalized, unique), email_domain (derived from the contact address; not
unique), invitation_thread_id (unique)

**emails** — id, source (`demo`/`gmail`), provider_message_id (unique with
source), rfc_message_id, thread_id, sender_email_normalized, subject, body,
received_at (ISO 8601 with timezone; ordered by `julianday`),
content_fingerprint (SHA-256 hex), duplicate_of_email_id,
matched_organization_id, match_method, processing_state.
Content and metadata are immutable. `matched_organization_id` +
`match_method` are **write-once** (NULL → value, both together, never at
insert) and every assignment is logged. `processing_state` changes are
logged automatically. A duplicate must reference an existing **canonical**
email (itself not a duplicate) with the same fingerprint; its state is
`DUPLICATE_CONTENT` and terminal.

**responses** — one per organization: id, organization_id (unique),
current_version_id (deferred FK; must point to the latest version of this
response, only forward), needs_manual_review, review_reasons, updated_at.
The review fields are the **organization-level** state: the current
version's own reasons plus reasons of the organization's emails still in
`NEEDS_REVIEW` (recomputed by the data layer).

**response_versions** — id, response_id, version_number (sequential),
response_type (`INITIAL_REPLY` / `CORRECTION` / `ADDITIONAL_INFO`; NULL for
manual), status (the organization's **effective** status after applying the
email, always one of the four), attending_count_stated, rejection_reason,
contact_details, evidence, missing_fields, needs_manual_review and
review_reasons (the version's own review state, kept forever), source
(`ai` / `manual`), source_email_id (unique when present: one version per
email; never a duplicate), created_at

**representatives** — id, response_version_id, order_index, first_name,
last_name, position, email_normalized (unique per version when present),
missing_fields. No upper limit; rows can be added only while their version
is being created.

**processing_logs** — id, email_id, step, result (validated per step),
ai_output (JSON object; secret-like strings redacted), error (redacted,
≤ 2000 characters), created_at

**manual_resolutions** (schema v2, Phase 7) — id, email_id (unique),
response_version_id, created_at. Written once when a reviewer resolves a
`NEEDS_REVIEW` email as `APPLIED`: it records which manual version applied the
email. Triggers allow the insert only if the version is `manual`, the email is
in `NEEDS_REVIEW`, is not a duplicate and is matched to the version's
organization; update and delete are refused.

**Contact addresses:** `organizations.invited_contact_email` is the canonical
invited contact and is never overwritten; `emails.sender_email_normalized` is
the actual sender; `response_sender_email` is derived from the source email of
the relevant version.

## 8. Google Sheets

- Google **Service Account**; access only to the one shared Drive folder and
  Sheet. No user OAuth. Store its JSON key in a protected local directory
  outside Git and configure only its path through
  `GOOGLE_SERVICE_ACCOUNT_FILE`.
- **One current row per organization with a stored response**, keyed by
  organization ID. `CONFIRMED`, `PARTIAL`, `REJECTED`, and `NEEDS_REVIEW`
  responses are included; organizations with no response have no row.
- `python -m app.check_sheets` is a read-only preflight: it validates local
  credential-file readability, Drive folder and spreadsheet access, spreadsheet
  metadata, and the first worksheet's header structure. It uses the Sheets
  read-only OAuth scope, does not require or access SQLite, and issues no write
  requests.
- `python -m app.sync_sheets` previews the target spreadsheet/worksheet and
  exact insert/update operations by default, without writing. It prints
  organization ID/name, operation, target row, changed column names and a
  deterministic SHA-256 plan fingerprint; contact values are not printed.
  Writing requires a separate invocation with both `--confirm-write` and
  `--expected-fingerprint <fingerprint>`. The CLI recomputes source rows,
  worksheet contents and target identity before applying; a mismatch aborts.
  `--confirm-write` alone is rejected. It reads current responses from SQLite
  and never triggers email processing or changes the database. Sync is not
  exposed as an HTTP endpoint.
- The service account must be able to read metadata for the configured Drive
  folder and spreadsheet, and edit the spreadsheet. The spreadsheet's parent
  folder must match `GOOGLE_DRIVE_FOLDER_ID`.
- The first worksheet must be empty or have the exact configured A:V header
  row. The read-only preflight accepts an empty worksheet without initializing
  it. During an explicitly confirmed sync, an empty worksheet receives the
  header row before response rows. It does not create a Drive folder or
  spreadsheet, invent IDs, or migrate existing data.
- Columns A:V (Azerbaijani headers): organization ID, organization, contact
  email, status (Azerbaijani label), rejection reason, contact person (name,
  position, phone, email), representative 1 (first name, last name,
  position, email), representative 2 (same), manual review (Bəli / Xeyr),
  review reasons (Azerbaijani), missing fields, last email date, last sync.
- Representatives beyond two are not shown in the sheet; they are preserved
  in SQLite and the row's review reasons show `MORE_THAN_TWO_REPRESENTATIVES`.
- Existing rows are matched by the unique organization ID in column A. New
  rows are appended with automatic retries disabled because append is not
  idempotent. If an append succeeds remotely but its response is lost, the
  next preview rereads the sheet and plans an update for that existing ID.
  Idempotent reads, updates and batch updates retain bounded retries. Existing
  rows are updated only in the managed A:V range.
  Duplicate IDs, keyless nonempty rows, or unexpected headers abort before
  data writes. Unknown rows and columns beyond V are preserved. No delete or
  clear request is issued.
- Values are sent with Sheets `RAW` input mode. The current row is a
  projection only; email bodies, AI evidence, credentials and processing logs
  are never synchronized. Google failures are retried for transient API
  responses, then mapped to safe messages without provider response bodies.
- The sheet shows only current state; immutable history (emails, response
  versions, logs) stays in SQLite. As approved in D7, manual edits within the
  managed A:V cells are overwritten by the next sync; corrections must be
  recorded in SQLite through an authorized workflow. Phase 7 manual UI actions
  are not yet implemented. Run sync invocations serially.
- Emails that could not be matched to an organization have no sheet row;
  they appear only in the dashboard review screen.

## 9. Safety boundaries

- Email text is always untrusted. It is sent only as user content inside
  clear delimiters; the system instructions say it is data and must never be
  followed.
- The model has no tools or function calls; its output is parsed only as
  data against §5.1.
- The application never follows links, opens attachments, replies or sends
  anything based on email content.
- All database writes and synchronization decisions are made by backend code
  (§5.4, §6), never directly by AI output.
- Email length is limited before sending (subject + body ≤ 20,000 characters,
  context ≤ 5,000 characters; §9a).
- Secrets come from local configuration or protected local files and are never
  committed, logged, or displayed.

## 9a. AI Email Analyzer (Phase 4 — `app/analyzer.py`, DECISIONS D11)

**Interface:** `analyze_email(EmailInput, *, settings=None, client=None) ->
AnalysisResult`. `EmailInput` = subject, body and optional
`CurrentResponseContext` (already-recorded representatives of ONE
organization: first name, last name, position, email). The caller supplies the
context; the analyzer never reads the database. `AnalysisResult` = `ok`,
`output` (the 12-key §5.1 object), `error_code`, `error_message`
(Azerbaijani), `error_detail` (English, redacted), `model`, `request_id`.

**Boundary:** the analyzer only builds the request, calls OpenAI and validates
the output **structure**. It performs no database writes, no matching, no
duplicate detection, no merging and no §5.4 business validation — all of these
are Phase 5.

**Request:** OpenAI Responses API (`client.responses.create`), system prompt
as `instructions`, one user message with the blocks
`<current_response_context>` (JSON, optional), `<email_subject>`,
`<email_body>`. Inside data, the opening `<` of any reserved-tag variant
(opening or closing, any capitalization, whitespace or newlines, attributes,
backslash-escaped `/`, missing `>`) is replaced with `&lt;`; all other text is
unchanged so evidence stays verbatim. Context values are neutralized before
JSON serialization, and the 5,000-character limit applies to the text actually
sent. Strict JSON Schema
Structured Outputs with the §5.1 schema (identical copy, drift tested),
`store=False`, `max_output_tokens=16000`, timeout 60 s, model only from
`OPENAI_MODEL`, no temperature.

**Limits:** subject + body ≤ 20,000 characters (`INPUT_TOO_LONG`), serialized
context ≤ 5,000 characters (`CONTEXT_TOO_LARGE`), empty body (`EMPTY_INPUT`);
invalid input never reaches the API and is never truncated.

**Retries:** only the SDK (`max_retries=2`: connection errors, 408, 409, 429,
5xx). No application-level retry loop. An incomplete response (HTTP 200,
`status="incomplete"`) is not an HTTP failure, is not retried and returns
`INCOMPLETE` with no partial output.

**Error codes:** `CONFIGURATION_MISSING`, `EMPTY_INPUT`, `INPUT_TOO_LONG`,
`CONTEXT_TOO_LARGE`, `AUTHENTICATION_FAILED`, `RATE_LIMITED`, `TIMEOUT`,
`CONNECTION_ERROR`, `BAD_REQUEST`, `API_ERROR`, `REFUSED`, `INCOMPLETE`,
`INVALID_OUTPUT`. API keys never appear in results, errors or logs.

**Output parsing:** output is parsed only when the response status is
explicitly `completed`; `incomplete` → `INCOMPLETE`; any other value (missing,
`in_progress`, `queued`, `failed`, `cancelled`, unknown) → `API_ERROR`, never
with output. Duplicate JSON keys are rejected (`INVALID_OUTPUT`);
empty/whitespace strings become null only for free-text fields — an empty
enum value (status, response_type, codes) stays invalid.

**Verification limitation:** the standard suite uses a fake client and does
**not** verify that OpenAI accepts the §5.1 schema in strict mode (in
particular the nullable `status` enum) or real model accuracy. The live smoke
test stays disabled unless credentials are configured. Live integration may be
claimed only after a successful real API request has been recorded.

**Privacy:** `store=False` disables storing the response as Responses API
application state for later API retrieval; it does **not** guarantee that
OpenAI retains nothing. Under standard terms, abuse-monitoring logs may keep
prompts and responses for up to 30 days. API data is not used for model
training by default. Zero Data Retention and Modified Abuse Monitoring are
separate arrangements that require OpenAI approval and configuration; they are
not enabled or assumed for this project. Transmitted data is minimized to the
subject, body and, when applicable, minimal context of one organization. The
demo uses synthetic data only; using real emails requires a privacy review and
project-owner authorization.

## 9b. HTTP API and frontend (Sprint 1 foundation, DECISIONS D12)

**API** — FastAPI application `app.api.main:app`, served locally by Uvicorn on
`127.0.0.1:8000`. Versioned routes under `/api/v1`; Swagger UI `/docs`, ReDoc
`/redoc`, OpenAPI `/openapi.json`. Endpoint reference: [API.md](API.md).

| Method | Path | Source | Writes? |
|--------|------|--------|---------|
| GET | `/api/v1/health` | settings, database file (read-only check) | No; never creates a database |
| GET | `/api/v1/organizations`, `/{organization_id}` | `db.list_organizations`, `db.get_organization` | No |
| GET | `/api/v1/demo/emails`, `/{provider_message_id}` | `data/demo/emails.json` (source fields only) | No; never ingests |
| POST | `/api/v1/analyze` | `analyzer.analyze_email` | No; never opens the database |
| GET | `/api/v1/responses`, `/api/v1/responses/{organization_id}` | Current response and immutable history | No |
| GET | `/api/v1/emails`, `/api/v1/emails/{email_id}` | Stored email and safe processing metadata | No |
| GET | `/api/v1/review-queue` | Read-only email, organization and failed-item queues | No |
| GET | `/api/v1/responses/export.csv` | Participant table, one row per invited organization | No |
| POST | `/api/v1/review/responses/{id}/approve`, `/correct` | `manual_review.approve`, `manual_review.correct` | Yes: one new manual version |
| POST | `/api/v1/review/emails/{id}/match`, `/resolve` | `manual_review.manual_match`, `manual_review.resolve_email` | Yes: write-once match / state change (+ link) |

Rules:

- The API never triggers the processing workflow. `/analyze` returns one
  analyzer proposal only — no matching, duplicate detection, state changes,
  response versions or merges. Full processing runs through the CLI.
- `data/demo/expected_results.json` is a test oracle and is never exposed by
  the API or the UI.
- Organization endpoints require a bootstrapped database
  (`python -m app.bootstrap`); otherwise `503 DATABASE_NOT_INITIALIZED`.
- Errors use `{"detail": {"code", "message"}}` (Azerbaijani message); the
  analyzer's technical `error_detail` is never returned to API clients.
- No authentication and no CORS middleware: local development only. Before
  any exposure beyond `127.0.0.1`, authentication must be designed and approved.
- Each request opens its own SQLite connection (`get_db`) with
  `db.connect(..., any_thread=True)`: FastAPI may open it and run the route in
  different worker threads. The connection is still used by one request at a
  time; concurrent writers are serialized by `BEGIN IMMEDIATE` and the busy timeout.
- Write routes (§9c) need `X-Event-Agent-Request: 1`, a JSON body, and an
  `Origin` (when sent) of the Streamlit UI on port 8501.

**Frontend** — Streamlit multipage app (`st.navigation`): Ana səhifə,
Təşkilatlar, Demo e-poçtlar, Emal vəziyyəti, Yoxlama növbəsi, Sistem haqqında.
The review page sends manual decisions through the API write routes; every
other page is read-only. Pages call the API through `app/ui/api_client.py`
(HTTPX, `API_BASE_URL`); they never import `app.db` or `app.analyzer`. Theme,
local binding (`127.0.0.1`) and minimal toolbar: `.streamlit/config.toml`.
Shared UI components, page states (error / empty / data) and usage rules:
[DESIGN_SYSTEM.md](DESIGN_SYSTEM.md).

**Bootstrap** — `python -m app.bootstrap` runs `db.init_db` and
`db.import_organizations` (idempotent). It never ingests the demo emails and
never creates responses or processing results.

## 9c. Manual review (Phase 7, `app/agent/manual_review.py`)

Approved design: [PHASE_7_MANUAL_REVIEW_DESIGN.md](PHASE_7_MANUAL_REVIEW_DESIGN.md).

- **Queue types.** A = a response whose current version has its own review
  reasons; B = a matched email in `NEEDS_REVIEW`; C = an unmatched email in
  `NEEDS_REVIEW`. Each reason is shown once, at its origin.
- **approve** copies the current version into a new manual version; judgment
  reasons are cleared, data-derived reasons (`MISSING_REQUIRED_FIELD`,
  `MORE_THAN_TWO_REPRESENTATIVES`) are recomputed. `NEEDS_REVIEW` status must
  be corrected, not approved. An approve that would change nothing is refused.
- **correct** writes reviewer-entered data as a new manual version after the
  same business validation as AI output; evidence of the replaced version is
  kept.
- **manual_match** assigns `match_method = MANUAL` once (write-once rule).
- **resolve_email** moves an email out of `NEEDS_REVIEW` through the state
  guard (`MANUAL_TRANSITIONS`: `NO_CHANGE` or `APPLIED`). `APPLIED` needs a
  manual version of the same organization, current, created after the email
  entered review, recorded in `manual_resolutions`.
- **Stale protection.** approve/correct take `expected_version_id`; if the
  current version changed, `409 STALE_VERSION` and nothing is written.
- **Atomicity and audit.** Each decision is one transaction; history rows are
  append-only; state changes and the `REVIEW` log are written automatically.
- **Statuses and Phase 5 rules are unchanged.** "Cavab gözlənilir" is a UI/CSV
  label for an invited organization without a response, never a stored status.

## 10. Demo vs production

- **Demo / MVP:** 10 synthetic emails with explicit synthetic message IDs,
  thread IDs and timestamps; automated tests use mocked AI responses.
- **Live AI verification:** depends on credentials configured in the execution
  environment. No successful real request or model-accuracy result is implied
  by mock/fixture tests; report live integration only after a real run.

## 11. Project structure

```
app/
  config.py        settings from .env                          (Phase 1)
  main.py          Streamlit entry point + navigation          (Phase 1, Sprint 1)
  db.py            SQLite schema and data access               (Phase 3)
  analyzer.py      OpenAI call + structural validation         (Phase 4)
  bootstrap.py     idempotent schema + organization import     (Sprint 1)
  api/             FastAPI app, dependencies, routes, schemas  (Sprint 1)
  ui/              API client, layout components, six pages   (Phase 5)
  agent/            processing contracts and workflow modules  (Phase 5)
    __init__.py    public workflow entry point
    contracts.py, ingest.py, duplicates.py, states.py
    matching.py, context.py, validation.py, updates.py
    pipeline.py, review.py, reprocessing.py
  process_demo.py  synthetic demo processing CLI               (Phase 5)
  sheets.py       service-account Drive validation and safe Sheets upsert (Phase 6)
  sync_sheets.py  explicit SQLite-to-Sheets CLI (Phase 6)
data/demo/         synthetic emails, organizations, expected results (Phase 2)
.streamlit/        Streamlit theme and local server settings  (Sprint 1)
tests/             pytest suites (offline)
docs/              requirements, architecture, decisions, status, API
```

Full dashboard search/filtering and manual approve/correct/match actions are
Phase 7; the current review queue is read-only.
