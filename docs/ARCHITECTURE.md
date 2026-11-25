# Architecture — Event Management Agent

Phase 0 document. Status: **proposal, awaiting approval**.

## 1. Data flow

```
email files (Phase 9: Gmail)
        │
        ▼
   ingest ──► analyzer (OpenAI, structured output) ──► validator
                                                         │
                                                         ▼
                                                   agent logic
                              (org matching, duplicates, updates, review flag)
                                                         │
                                                         ▼
                                                      SQLite
                                                   │         │
                                                   ▼         ▼
                                     Streamlit dashboard   Google Sheets sync
                                     (view, review, edit)  (upsert by participant id)
```

## 1a. Email processing workflow

1. **Ingest** — read the email; compute a content hash. If the message ID or
   hash is already stored → log `duplicate_email` and stop.
2. **Pre-check** — empty body or unreadable content → `NEEDS_REVIEW`.
3. **Analyze** — send the newest reply text (inside delimiters, marked as
   data) to OpenAI; receive structured JSON.
4. **Validate** — schema, allowed statuses, email format, required fields,
   evidence present and found in the email text, confidence threshold.
   Any failure → `NEEDS_REVIEW` with the reason recorded.
5. **Match organization** — by sender domain, then by normalized name against
   the organization dataset. No match → `NEEDS_REVIEW`.
6. **Duplicate / update check** — participant key = organization + normalized
   email.
   * not found → insert;
   * found, newer email → update and log the previous values;
   * found, older email → keep current record, log `superseded`.
7. **Store** — write participants and a processing-log entry.
8. **Review** — `NEEDS_REVIEW` records appear in the dashboard; the user
   approves or corrects them.
9. **Sync** — upsert participants into Google Sheets by participant ID.

## 2. Planned structure (created in Phase 1, not now)

```
app/
  config.py      settings from .env
  db.py          SQLite schema and queries
  analyzer.py    OpenAI call + JSON validation
  agent.py       processing workflow
  sheets.py      Google Sheets sync
  ui/            Streamlit pages
data/demo/       synthetic emails + expected results
docs/
tests/
```

## 3. Draft data model

**organizations** — id, name, normalized_name, email_domain

**emails** — id, external_message_id, thread_id, sender, subject, body,
received_at, content_hash (unique), processing_state

**participants** — id, organization_id, first_name, last_name, position,
email_normalized, status, rejection_reason, evidence, source_email_id,
needs_review, updated_at — unique (organization_id, email_normalized)

**processing_logs** — id, email_id, step, result, ai_output (redacted),
error, created_at

## 4. Analyzer output (draft schema)

```json
{
  "status": "CONFIRMED | REJECTED | PARTIAL | NEEDS_REVIEW",
  "organization": "string | null",
  "participants": [
    {
      "first_name": "string | null",
      "last_name": "string | null",
      "position": "string | null",
      "email": "string | null",
      "status": "CONFIRMED | REJECTED | NEEDS_REVIEW"
    }
  ],
  "rejection_reason": "string | null",
  "evidence": ["short quote from the email"],
  "confidence": 0.0,
  "review_reasons": ["string"],
  "contains_instructions": false
}
```

Final schema is fixed in Phase 4.

## 5. Safety boundaries

- Email text is passed to the model inside clear delimiters and described as
  data only.
- The model can only return the schema above; it cannot trigger actions.
- Our code, not the model, decides what is stored and synchronized.
- Secrets come from `.env` only.
