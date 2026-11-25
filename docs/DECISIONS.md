# Technical Decisions — Event Management Agent

Phase 0 document. All decisions below are **proposed, awaiting approval**.

| # | Decision | Reason | Status |
|---|----------|--------|--------|
| D1 | Use Python's built-in `sqlite3`, no ORM. | Fewer dependencies, easy to understand. | Proposed |
| D2 | OpenAI Structured Outputs with a fixed JSON schema, plus our own validation. | Always valid JSON; no free-text parsing. | Proposed |
| D3 | OpenAI model is a configuration setting; chosen in Phase 4. | Compare accuracy and cost on the demo set first. | Proposed |
| D4 | Email duplicates: external message ID, falling back to content hash. Participant duplicates: organization + normalized email. | Prevents both kinds of duplicate. | Proposed |
| D5 | Newest email wins on update; previous values are written to the processing log. | Corrections apply automatically, history is kept. | Proposed |
| D6 | Google access via a service account; the sheet is shared with it. Alternative: OAuth. | Simplest setup for a single user. | Proposed — open question |
| D7 | Email text wrapped in delimiters, declared as data, model has no actions. | Prompt-injection protection. | Proposed |
| D8 | Each Sheets row stores the participant ID; sync upserts by that ID. | Updates rows in place, no duplicates. | Proposed |
| D9 | Prompts, schema and code in English; user-facing output and labels in Azerbaijani. | Matches the language rule. | Proposed |
| D10 | Python 3.13 (installed). | Python 3.10 reached end-of-life in October 2026; 3.13 is installed and supported. | Proposed — open question |

## Open questions

1. Create the GitHub repository in Phase 1?
2. One event only, or support several events in the database?
3. Is the `PARTIAL` definition in REQUIREMENTS.md correct?
4. Google access: service account (D6) or OAuth?
5. Python 3.13 (D10) acceptable?
