# Requirements — Event Management Agent

Phase 0 document. Status: **approved 2026-11-25** (A1–A9, D1–D9); later
clarifications are recorded in DECISIONS D10–D11.

## 1. Goal

An AI agent that processes email replies from the organizations invited to
**one event**. For each organization it determines the participation
decision, extracts only the information the email explicitly provides,
stores it with a complete history, synchronizes the current state to Google
Sheets and lets the user review the results in a Streamlit dashboard.

Each invited organization is expected to send **two representatives**.

## 2. Functional requirements

| ID | Requirement |
|----|-------------|
| FR-01 | Ingest emails. MVP: 10 synthetic demo emails from local files. Gmail only in Phase 9. |
| FR-02 | Classify each reply's type (`INITIAL_REPLY`, `CORRECTION`, `ADDITIONAL_INFO`, `UNRELATED`) and, where applicable, the participation status (§4). |
| FR-03 | Extract only explicitly supported information: organization, representatives (first name, last name, position, email), explicitly stated attending count, rejection reason, contact details. |
| FR-04 | Every classification includes evidence: verbatim quote(s) from the email. |
| FR-05 | The backend validates AI output: schema, allowed values, `response_type`–`status` rules, email formats, evidence quotes present in the email text, consistency checks (ARCHITECTURE §5). AI output never modifies database records directly. |
| FR-06 | Never invent names, positions, organizations or rejection reasons. Unstated values stay `null`. |
| FR-07 | Match each email to an invited organization using the rules in ARCHITECTURE §3. Domain matching alone is never sufficient. |
| FR-08 | Prevent duplicate emails using provider + message ID; detect exact content duplicates with a conservative fingerprint (ARCHITECTURE §4). |
| FR-09 | Handle corrections and additional information under the rules in ARCHITECTURE §6. Previous versions are always preserved. |
| FR-10 | Store organizations, emails, response versions, representatives and processing logs in SQLite; historical records are append-only. |
| FR-11 | Manual review: the user can approve or correct flagged responses and emails that could not be matched. |
| FR-12 | Synchronize one current row per organization — **including rejections** — to Google Sheets, updating existing rows. |
| FR-13 | Streamlit dashboard: email list, responses / representatives table, review screen, search and filters. |
| FR-14 | (Sprint 1) HTTP API with FastAPI under `/api/v1`, documented with Swagger/OpenAPI: health, organizations list/detail, synthetic demo emails list/detail, single-email analysis. Endpoints are ready for frontend integration and never silently apply business updates. Expected results of the demo dataset are never exposed. |
| FR-15 | (Sprint 1) Azerbaijani Streamlit Home page with working navigation (Ana səhifə, Təşkilatlar, Demo e-poçtlar, Sistem haqqında), a consistent design system and a responsive desktop / mobile layout. Pages use the API, show real data only and mark not-yet-implemented features clearly. |

## 3. Non-functional requirements

| ID | Requirement |
|----|-------------|
| NFR-01 | All user-facing text is in Azerbaijani. Code identifiers, status/reason codes, prompts and schema are in English. |
| NFR-02 | The analyzer understands Azerbaijani, English and Russian emails. Extracted names, positions and reasons are kept as written (not translated). |
| NFR-03 | Email content is untrusted data. It cannot instruct the AI or trigger any action. |
| NFR-04 | Secrets (OpenAI key, Google service-account file) stay in local protected configuration/files; the service-account JSON is outside Git and referenced only by `GOOGLE_SERVICE_ACCOUNT_FILE`. Secrets are never committed, logged or shown in the UI. |
| NFR-05 | Processing is idempotent: re-ingesting the same provider message ID creates no new records. |
| NFR-06 | Simple, understandable code; only the approved stack; Python 3.13; dependency compatibility checked when each dependency is introduced. |
| NFR-07 | Automated tests use mocked AI responses. Live AI behaviour is reported as verified only after a run with the project's real OpenAI credentials. |
| NFR-08 | (Sprint 1) No user accounts, Login or Sign Up in the MVP. API and UI listen on `127.0.0.1` only; authentication must be designed and approved before any exposure beyond local development. No wildcard CORS. |

## 4. Participation status (final)

Status describes **only the participation decision**. Data completeness is
tracked separately (§5).

| Code | Azerbaijani label | Definition |
|------|-------------------|------------|
| `CONFIRMED` | İştirak təsdiqləndi | The organization explicitly confirms participation. |
| `REJECTED` | İştirakdan imtina edildi | The organization explicitly declines participation. |
| `PARTIAL` | Qismən təsdiqləndi | The organization explicitly states that only **one of the two** expected representatives will attend. |
| `NEEDS_REVIEW` | Yoxlama tələb olunur | The participation decision or the organization's identity cannot be reliably determined. |

Rules:

- `INITIAL_REPLY` and `CORRECTION` must carry one of the four statuses.
- `ADDITIONAL_INFO` and `UNRELATED` must have `status = null`.
- `PARTIAL` is never inferred from the number of names in the email; it
  requires an explicit statement.
- `NEEDS_REVIEW` (a status) is different from the **manual review flag**
  (`needs_manual_review`, a completeness/validation indicator). A response
  can be `CONFIRMED` and still have the manual review flag set.

## 5. Required and optional fields; completeness rules

**Required representative fields:** `first_name`, `last_name`, `position`.

**Optional fields:** representative email, contact phone, rejection reason,
other contact details.

| Status | Expected representatives | Completeness rules |
|--------|--------------------------|--------------------|
| `CONFIRMED` | 2 | Missing required fields, or fewer than two representatives named, set the manual review flag (`MISSING_REQUIRED_FIELD`). Status stays `CONFIRMED`; it is never changed to `PARTIAL` because of missing names. |
| `PARTIAL` | 1 | Missing required fields of the one representative set the manual review flag. The second representative is **not** missing. |
| `REJECTED` | 0 | A missing rejection reason stays `null` and does **not** set the manual review flag. Names of non-attending contact persons go to contact details and are not a contradiction. |
| `NEEDS_REVIEW` | — | Manual review flag always set. |

More than two representatives named → all are preserved; manual review flag
set (`MORE_THAN_TWO_REPRESENTATIVES`).

Representatives must be supported by the email. The sender is treated as a
representative only if the email establishes it (e.g. "I will attend").

## 6. Data fields

**Email metadata** (read by code, not by the AI)

| Field | Required | Source |
|-------|----------|--------|
| source | yes | `demo` or `gmail` |
| provider_message_id | yes | Demo: explicit synthetic ID in the file. Gmail: API message `id`. |
| rfc_message_id | no | `Message-ID` header (stored for reference) |
| thread_id | no | Gmail thread / synthetic demo thread |
| sender_email | yes | `From` header |
| subject | no | `Subject` header |
| received_at | yes | Provider timestamp / demo file field |
| body | yes | Email text |

**Extracted by the AI and validated by the backend:** response type,
status, organization (name + evidence), representatives, explicitly stated
attending count, rejection reason, contact details, evidence, missing
fields, manual review suggestion, review reasons, suspicious-instruction
indicator. Full schema: ARCHITECTURE §5.

**Recorded for rejected organizations:** organization, contact email,
status, rejection reason (if available), any explicitly provided contact
information.

**Invited-organization dataset** (Phase 2): organization name, invited
contact email, organization email domain, invitation thread ID.

## 7. Scope

**In MVP (Phases 1–8):** one event; multiple invited organizations; 10
synthetic demo emails from files; SQLite; OpenAI analyzer (tested with mocked
responses until credentials are available); FastAPI HTTP API and Streamlit
Home page (Sprint 1 foundation, FR-14/FR-15); agent logic; Google Sheets sync
via service account (a Sheet stored in a designated Google Drive folder);
Streamlit dashboard; tests.

**Later (Phases 9–12):** Gmail API (read-only), production hardening,
Docker and documentation, presentation.

**Out of scope:** multi-event management; sending emails or auto-replies;
multiple users / login / sign-up (NFR-08); OAuth (unless a real technical need arises); other
databases or queues; Gmail write access; reading attachments; semantic
(similarity-based) duplicate detection.

## 8. Demo dataset coverage (Phase 2)

Confirmation, rejection, partial confirmation (one of two representatives),
missing information, ambiguous reply, duplicate email, updated reply /
correction, Azerbaijani, English and Russian emails, and one prompt-injection
email as a safety test (demo-004). Implemented in Phase 2 (`data/demo/`).

## 9. Risks and limitations

| Risk | Impact | Mitigation |
|------|--------|------------|
| AI misclassifies an ambiguous reply | Wrong status | Evidence required and checked; uncertain decision → `NEEDS_REVIEW`; accuracy tests on the demo set (Phase 8). |
| `PARTIAL` confused with missing data | Wrong status | Explicit-statement rule (§4); dedicated demo cases. |
| AI invents names or positions | False data | Prompt forbids it; `null` for unstated values; evidence quotes verified against the email text. |
| Email from an unknown address at an invited organization | Wrong association | Domain alone insufficient; alternative senders need extra evidence; otherwise manual review. |
| Prompt injection inside an email | Agent misled | Email is data only; no tools; backend decides all writes; suspicious content flagged. |
| Quoted earlier messages in a reply | Old text treated as new answer | Prompt uses only the newest reply; fingerprint keeps quoted text intact; demo case. |
| Correction mis-detected | Status changed wrongly | Status changes only via `CORRECTION` with explicit correction evidence; otherwise manual review. |
| Cyrillic names / transliteration | Same person not recognised | Representative identity by email, then name; differences flagged for review. |
| **Project OpenAI credentials not yet available** | Live AI accuracy unverified | Mocked tests; live verification reported separately once credentials are provided. |
| Personal data sent to OpenAI | Privacy | Only the email subject, body and minimal current-response context of one organization are sent (`store=False`, which does not guarantee non-retention — see ARCHITECTURE §9a); demo uses synthetic data; reviewed in Phase 10. |
| OpenAI / Google API outages, rate limits, cost | Processing stops | Errors logged; email can be re-run; retries in Phase 10. |
| Service account lacks access to the folder / sheet | Sync fails | Setup documented; clear Azerbaijani error. |
| Manual edits in Google Sheets overwritten by sync | Lost edits | SQLite is the source of truth; edits made in the dashboard. |
| Synthetic emails cleaner than real ones | Over-optimistic accuracy | Realistic edge cases; re-evaluate after Gmail integration. |
| Attachments not read | Data missed | Out of scope; text referring to an attachment → manual review flag. |
| SQLite is single-user | No concurrent use | Acceptable for a single-operator MVP. |
