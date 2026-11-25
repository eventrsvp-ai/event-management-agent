# Architecture — Event Management Agent

Phase 0 document. Status: **refined, awaiting final approval**.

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

## 2. Email processing workflow

1. **Ingest** — read the email and its metadata. Same `source` +
   `provider_message_id` already stored → log `duplicate_email`, stop.
2. **Content duplicate check** (§4) — same fingerprint as a stored email →
   store as a separate email record marked `duplicate_of`, log
   `duplicate_content`, stop (no analysis, no response change).
3. **Pre-check** — empty body → manual review.
4. **Analyze** — send the newest reply text (inside delimiters, marked as
   data) to OpenAI; receive JSON per §5. In tests this call is mocked.
5. **Validate** (§5) — failure → email marked for manual review; no
   response change.
6. **Match organization and invitation** (§3) — not reliable → email marked
   for manual review; no response change.
7. **Apply update rules** (§6) in order of provider `received_at`.
8. **Store** — new response version (if any), representatives, completeness
   result and a processing-log entry.
9. **Review** — flagged responses and unmatched emails appear in the
   dashboard; a reviewer's decision creates a new version (`source = manual`).
10. **Sync** — upsert the current state of each organization into Google
    Sheets.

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
5. If organization identity or invitation association cannot be established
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
  is silently dropped.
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

## 7. Data model (implemented in Phase 3 — `app/db.py`, DECISIONS D10)

SQLite (`sqlite3`, STRICT tables), schema version tracked with
`PRAGMA user_version` (currently 1). Historical records are **append-only**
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

**Contact addresses:** `organizations.invited_contact_email` is the canonical
invited contact and is never overwritten; `emails.sender_email_normalized` is
the actual sender; `response_sender_email` is derived from the source email of
the relevant version.

## 8. Google Sheets

- Google **Service Account**; access only to the one shared Drive folder and
  Sheet. No OAuth. The JSON key file stays in git-ignored `credentials/`.
- **One current row per organization**, keyed by organization ID; sync
  upserts by that key, so no duplicate rows. Every organization with a
  response gets a row, including `REJECTED` and flagged ones.
- Columns (Azerbaijani headers): organization ID, organization, contact
  email, status (Azerbaijani label), rejection reason, contact person (name,
  position, phone, email), representative 1 (first name, last name,
  position, email), representative 2 (same), manual review (Bəli / Xeyr),
  review reasons (Azerbaijani), missing fields, last email date, last sync.
- Representatives beyond two are not shown in the sheet; they are preserved
  in SQLite and the row's review reasons show `MORE_THAN_TWO_REPRESENTATIVES`.
- The sheet shows only current state; history (emails, response versions,
  logs) stays in SQLite. Manual sheet edits are overwritten by the next
  sync; corrections are made in the dashboard.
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
- Email length is limited before sending (limit set in Phase 4 / 10).
- Secrets come from `.env` / `credentials/` only and are never committed.

## 10. Demo vs production

- **Demo / MVP:** 10 synthetic emails with explicit synthetic message IDs,
  thread IDs and timestamps; automated tests use mocked AI responses.
- **Production:** uses the OpenAI API credentials provided for the project
  (model name from `OPENAI_MODEL`). These are **not currently available**;
  live AI integration is reported as verified only after a real run.

## 11. Project structure

Existing: `app/__init__.py`, `app/config.py`, `app/main.py` (Streamlit entry
point) — Phase 1; `data/demo/` — Phase 2; `app/db.py` — Phase 3; `tests/`,
`docs/`.

Planned, added only in their phases:

```
app/
  db.py          SQLite schema and queries          (Phase 3)
  analyzer.py    OpenAI call + JSON validation      (Phase 4)
  agent.py       processing workflow                (Phase 5)
  sheets.py      Google Sheets sync                 (Phase 6)
  ui/            Streamlit pages                    (Phase 7)
data/demo/       synthetic emails, invited-organization dataset,
                 expected results                   (Phase 2)
```
