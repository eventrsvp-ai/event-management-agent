# Technical Decisions — Event Management Agent

Phase 0 document. Last updated: 2026-11-25.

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
