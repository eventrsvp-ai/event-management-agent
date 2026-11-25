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

## Technical decisions D1–D9 (approved in principle; refined; awaiting final approval)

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
