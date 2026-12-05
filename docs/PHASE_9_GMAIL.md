# Phase 9 — Gmail read-only integration (proposal)

Tracking: [#31](https://github.com/eminsultanov7777/event-management-agent/issues/31).
This is isolated implementation preparation, not formal phase acceptance.
Phase 7/8 acceptance and Project Lead approval of Gmail authentication,
mailbox and label selection remain required before merge or live use.

## Scope and safety

Only Gmail `users.getProfile`, `users.messages.list` and
`users.messages.get(format=full)` are used. No send, reply, draft, label
mutation, attachment endpoint, or automatic scheduling. No new HTTP/UI
write endpoints. Gmail permissions: only `gmail.readonly`. Existing
Google Drive/Sheets service-account settings remain independent.

An approved single dedicated mailbox and custom event label are mandatory;
do not reuse a database with a different Gmail mailbox. A query further
restricts the label selection. Pagination is bounded and an oversized
selection aborts rather than partially processing newest-first results.
Fetch/validate all selected messages before local DB writes; processing
uses the Phase 5 pipeline in chronological Gmail internalDate order.
Equal timestamps use provider ID as deterministic tie-breaker; existing
business conflict rules still apply. Re-reading a message or exact content
uses existing duplicate handling; failed emails are not automatically
retried. Do not change the approved database schema.

Adapter maps Gmail id/threadId, From, Subject, Message-ID, internalDate
(epoch milliseconds, UTC), and decoded text to IncomingEmail. Prefer
plain text in multipart alternatives; HTML-only bodies become text
without executing scripts, loading links/images or rendering HTML.
Attachment parts and external attachment IDs are ignored, including
inline files. Empty body enters the existing validation/review flow.
No attachment contents are downloaded or submitted to AI. Malformed
metadata/MIME aborts the fetch; use narrower queries to isolate errors.
Exclude sent/draft/spam/trash/chat messages even if selected by label.

## Configuration

After approval, enable Gmail API in the project's Google Cloud project.
Create a desktop OAuth client and authorize the dedicated account with
only `https://www.googleapis.com/auth/gmail.readonly`. Use a locally
provisioned authorized-user JSON grant containing client_id, client_secret,
refresh_token and scopes (exactly the read-only scope). For example, a
project-approved local Google OAuth desktop setup may generate the file;
the app does not implement a login UI or add OAuth dependencies. Do not
reuse broad grants or service accounts. Keep the token file in protected
`credentials/` or outside the repository, never send it in chat, commit
it or log it. Refresh occurs in memory; no token file is rewritten.
The actual approved mailbox and custom label ID are pending in the resource
registry. Set these in local ignored .env:

```dotenv
GMAIL_TOKEN_FILE=
GMAIL_MAILBOX=
GMAIL_LABEL_ID=
```

GMAIL_LABEL_ID is a custom Gmail API label ID (Label_ followed by digits),
not its display name. Confirm project ownership and data-processing consent.
No real email should be sent to OpenAI without explicit approval of the
data-processing purpose and retention rules; the CLI requires a separate
consent flag. After Phase 8 integration, real Gmail processing is restricted
to the official OpenAI Responses API (empty OPENAI_BASE_URL or
https://api.openai.com/v1, OPENAI_API_STYLE=responses). Gemini, Groq and
other compatible endpoints are not authorized by --allow-openai; the CLI
rejects them before accessing Gmail. Preview and account checks remain available. Do not point it at a personal inbox or a production DB for QA.

## Commands

Use Python 3.13 and the existing pinned requirements. No new dependency.

```powershell
python -m app.process_gmail --check
python -m app.process_gmail --query "after:2026/12/01" --limit 50
python -m app.process_gmail --query "after:2026/12/01" --limit 50 --apply --allow-openai
```

The first command verifies only the configured account. The second fetches
the selected messages without writing to SQLite or making model calls,
and outputs counts only. The third explicitly authorizes local processing
and potential transfer of selected subject/body and current response
context to OpenAI. It requires approved organizations already present in
the database and configured model credentials. Use a disposable database
with approved synthetic organizations for live acceptance. Do not bootstrap
demo organizations into the real event database.

Exit 0: command completed (review cases can exist); 1: workflow FAILED
case(s); 2: configuration, fetch or unexpected error. Completed per-email
transactions remain durable if a later processing error occurs. Narrow
the query and use existing reprocessing policy for failures; repeated
reads alone do not retry failed rows.

## Evaluation and acceptance

Offline: `python -m pytest -q tests/test_gmail_phase9.py` then full pytest
and pip check. Fake Gmail API verifies scope selection, mailbox binding,
pagination, filtering, metadata and MIME conversion, errors, attachment
exclusion, duplicates and integration with the actual workflow. No
live calls from CI. Real mailbox access is **not verified**. After Phase
8 acceptance, project lead must approve grant/mailbox/label, verify read-only
scope and run a controlled live preview and processing on authorized test
messages; verify Gmail is unchanged and compare SQLite outcomes. Record
actual test results and obtain formal acceptance. Never claim live access
from mocks. No Phase 7/8 work is modified by this proposal.

API references: https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages
and https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list.

## Integration checkpoint — 2026-12-05

Phase 7 and Phase 8 commits are integrated into this PR branch without
replacing their configuration or tests. Added regression coverage for Gmail
configuration and rejection of unapproved AI providers. Fresh combined CI
results must be checked against the new head; the previous 873 passed / 9
skipped result is historical. Dedicated mailbox, event label, OAuth grant,
controlled live preview/processing and Project Lead acceptance remain pending.
