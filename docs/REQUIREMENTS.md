# Requirements — Event Management Agent

Phase 0 document. Status: **draft, awaiting approval**.

## 1. Goal

An AI agent that processes email replies from organizations invited to an
event, decides whether each organization confirms or rejects participation,
extracts participant data, stores it without duplicates, synchronizes it to
Google Sheets and lets a user review the results in a Streamlit dashboard.

## 2. Functional requirements

| ID | Requirement |
|----|-------------|
| FR-01 | Ingest emails. MVP: 10 synthetic demo emails from local files. Gmail only in Phase 9. |
| FR-02 | Classify each email as `CONFIRMED`, `REJECTED`, `PARTIAL` or `NEEDS_REVIEW`. |
| FR-03 | Extract per participant: first name, last name, organization, position, email address, status, rejection reason (if stated). One email may contain several participants. |
| FR-04 | Every classification includes evidence: a short quote from the email. |
| FR-05 | Validate AI output: schema, allowed status values, email format, required fields. Failure → `NEEDS_REVIEW`. |
| FR-06 | Never invent data. Missing values stay `null` and are flagged for review. |
| FR-07 | Store organizations, emails, participants and processing logs in SQLite. |
| FR-08 | Prevent duplicates: the same email processed twice, and the same participant recorded twice. |
| FR-09 | Handle corrections: a newer reply updates the existing record; the previous values are kept in the processing log. |
| FR-10 | Manual review: the user can approve or correct `NEEDS_REVIEW` records. |
| FR-11 | Synchronize participants to Google Sheets, updating existing rows instead of appending duplicates. |
| FR-12 | Streamlit dashboard: email list, participants table, review screen, search and filters. |

## 3. Non-functional requirements

| ID | Requirement |
|----|-------------|
| NFR-01 | All user-facing text (UI, messages, AI output shown to users, user docs) is in Azerbaijani. Code and developer docs may be in English. |
| NFR-02 | The analyzer understands Azerbaijani, English and Russian emails. |
| NFR-03 | Email content is untrusted data. Instructions inside an email are never followed. |
| NFR-04 | Secrets live only in `.env`; never committed, logged or shown in the UI. |
| NFR-05 | Processing is idempotent: re-running the same email creates no new records. |
| NFR-06 | Simple, understandable code; only the approved stack. |

## 4. Status definitions

| Code | Azerbaijani label | Meaning |
|------|-------------------|---------|
| `CONFIRMED` | İştirak təsdiqləndi | Participation clearly confirmed and required fields present. |
| `REJECTED` | İştirakdan imtina edildi | Participation clearly declined. Reason recorded only if stated. |
| `PARTIAL` | Qismən təsdiqləndi | Some invitees confirm and others do not, or confirmation is conditional ("only day 1", "if X"). *Definition awaiting approval.* |
| `NEEDS_REVIEW` | Yoxlama tələb olunur | Ambiguous reply, missing required field, failed validation, low confidence, conflicting duplicate, or suspicious embedded instructions. |

**Required fields** for `CONFIRMED` / `PARTIAL`: first name, last name,
organization, email address. Position is optional (flagged if missing, does
not block).

## 5. Scope

**In MVP (Phases 1–8):** demo emails from files, SQLite, OpenAI analyzer,
agent logic, Google Sheets sync, Streamlit dashboard, tests.

**Later (Phases 9–12):** Gmail API (read-only), production hardening,
Docker and documentation, presentation.

**Out of scope:** sending emails or auto-replies, multiple users / login,
other databases or queues, Gmail write access.

## 6. Demo dataset coverage (Phase 2)

Confirmation, rejection, partial confirmation, missing information, ambiguous
reply, duplicate email, updated reply, Azerbaijani, English and Russian
emails. Proposed addition: one prompt-injection email (safety test).

## 7. Data fields required from emails

**Email metadata** (read by code, not by the AI)

| Field | Required | Source |
|-------|----------|--------|
| message_id | yes (demo: file name) | email header / Gmail ID |
| thread_id | no (demo: empty) | Gmail thread |
| sender_email | yes | `From` header |
| subject | no | `Subject` header |
| received_at | yes | `Date` header |
| body | yes | email text |

**Participant data** (extracted by the AI, validated by code)

| Field | Required for CONFIRMED / PARTIAL | Rule |
|-------|----------------------------------|------|
| first_name | yes | Only if written in the email. |
| last_name | yes | Only if written in the email. |
| organization | yes | From the email text or signature; matched against the organization dataset. |
| position | no | Missing → flagged, does not block. |
| email | yes | Participant's address if written; else sender address **only if** the sender is clearly the participant. Must be a valid format. |
| status | yes | One of the four codes. |
| rejection_reason | no | Only for REJECTED, only if stated. Never guessed. |
| evidence | yes | Short quote(s) from the email supporting the status. |

## 8. Risks and limitations

| Risk | Impact | Mitigation |
|------|--------|------------|
| AI misclassifies an ambiguous reply | Wrong status | Evidence required; low confidence → NEEDS_REVIEW; accuracy tests on the demo set (Phase 8). |
| AI invents names or positions | False data | Prompt forbids it; `null` for missing values; code checks that evidence quotes appear in the email text. |
| Prompt injection inside an email | Agent misled | Email is data only; model has no actions; schema-only output; suspicious content → NEEDS_REVIEW. |
| Quoted earlier messages in a reply ("> On Monday you wrote…") | Old text treated as the new answer | Prompt tells the model to use only the newest reply; test case in the demo set. |
| Names in Cyrillic / transliteration differences | Duplicate people not detected | Duplicates keyed by email address, not by name; name differences flagged for review. |
| Sender is an assistant, not the participant | Wrong participant email | Sender email used for a participant only when clearly the same person; otherwise NEEDS_REVIEW. |
| Personal data sent to OpenAI | Privacy | Only the email text needed for analysis is sent; demo uses synthetic data only; noted for Phase 10. |
| OpenAI / Google API outages, rate limits, cost | Processing stops | Errors logged, email stays unprocessed and can be re-run; retries in Phase 10. |
| Manual edits in Google Sheets overwritten by sync | Lost edits | SQLite is the source of truth; documented in the user guide; edits are made in the dashboard. |
| Synthetic demo emails are cleaner than real ones | Over-optimistic accuracy | Include realistic edge cases; re-evaluate after Gmail integration (Phase 9). |
| Attachments are not read | Data in attachments missed | Out of scope for MVP; such emails → NEEDS_REVIEW if text refers to an attachment. |
| SQLite is single-user | No concurrent multi-user use | Acceptable for a single-operator MVP. |
