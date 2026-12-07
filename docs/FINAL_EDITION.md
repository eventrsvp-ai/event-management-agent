# EventRSVP AI — Final Edition (local candidate)

## Start
Extract to a separate folder. Double-click `Start-EventRSVP.cmd` (Python 3.13 and internet for dependency installation). Open http://127.0.0.1:8501/. For a previous workspace, stop its server first. Do not expose this unauthenticated local MVP publicly.

On first start, a new database has the 200 synthetic invitations. Existing data is not replaced. Before upgrading an existing v1/v2 database the launcher creates a local SQLite backup. Schema v3 adds the immutable `organizations.initial_status` field (WAITING); versioned current responses stay authoritative. The API exposes the new field. Migration/API shape require team lead review before merging.

## Live AI and accuracy report
Edit the ignored local `.env` file. Set `OPENAI_API_KEY` and `OPENAI_MODEL` to a provider/model that you can use. `OPENAI_BASE_URL` and `OPENAI_API_STYLE=chat_completions` are optional for compatible providers; the selected model must support the required structured output. The default uses OpenAI Responses. Never paste a key into chat or commit it. Restart the server after changing the file.

Settings → AI provider → AI bağlantısını yoxla sends one synthetic message. Dəqiqliyi ölç → Testə başla runs the existing Phase 8 evaluator on ten official synthetic messages in a disposable database; the oracle is used only to score results, not to supply analyzer outputs. The UI allows downloading the actual JSON report. CLI alternative (PowerShell):

```
$env:RUN_LIVE_OPENAI_TESTS='1'
.\.venv\Scripts\python.exe -m tests.phase8_evaluation --live --delay 10 | Out-File -Encoding utf8 ai-evaluation.json
```

Live requests can use your provider quota/balance. The duplicate email is intentionally not sent to the model (nine expected model calls). Failed cases appear in the report. No live score was generated here because credentials/SDK were unavailable. No external AI request was made in this delivery.

## Read-only Gmail (test mailbox only)
The team Phase 9 branch could not be retrieved in this run. The local candidate includes an independent optional adapter for review, not a merge of PR #66. In Google Cloud, enable Gmail API, set up the OAuth consent screen and approved test user, create a Desktop OAuth client, save the downloaded client JSON outside the project or inside ignored `credentials/`. Create a custom event label in the **dedicated authorized test mailbox**, and apply it to synthetic event replies only. No real participant email should be used for the test.

In `.env`, set `GMAIL_TEST_EMAIL` to the approved test account, and `GMAIL_AUTHORIZED_USER_FILE` to an ignored local path such as `credentials/gmail-token.json`. From the extracted root run:

```
.\.venv\Scripts\python.exe -m app.web.gmail_setup --client credentials/client_secret.json
```

Choose the approved test account in the browser and allow only read-only access. The setup saves a refreshable authorized-user grant and prints custom label IDs. Put the chosen label ID in `GMAIL_LABEL_ID`; restart. Settings → Gmail → Gmail bağlantısını yoxla validates account binding, read-only grant and custom label. Inbox → Gmail cavablarını oxu requires explicit confirmation and configured AI. The label must contain at most 100 messages; mail is read as plain text, never sent/deleted/modified, and only new provider IDs are processed. Raw HTML-only messages are not analyzed as HTML. The configured external AI provider may receive test email text, so confirm permission and use synthetic data. Existing retry mechanism can retry failed emails individually. OAuth connection is not verified here; no test mailbox/token was available. The user must do the local consent step.

## Demo and UI
Overview → Demo iş axını creates an isolated temporary SQLite database and imports three independent synthetic rows, processes two sample replies and one duplicate via the actual pipeline using a narrowly scoped rule parser, exports CSV and removes the temporary database. This is an OFFLINE illustrative walkthrough, not a live AI accuracy result; the official 10-message demo remains available in Inbox with configured AI. It does not populate or alter your main workspace. The first-visit guide is dismissible and reopenable. Theme is stored locally and shared between landing and workspace. Statuses retain textual labels, keyboard focus is visible, and the mobile menu closes with Escape.

## MVP traceability
| Requirement | Implementation and evidence |
|---|---|
| 200 invitations, optional thread, persisted starting status | CSV importer, additive v3 migration, 200-row isolated pipeline test |
| Gmail or demo inbox, matching and quoted history | Existing demo, optional read-only OAuth adapter, sender/thread validation; explicit conflicting org ID in subject triggers review, never independently authorizes match |
| AI extraction, evidence, maximum two displayed representatives | Existing structured analyzer/validation, workflow and evaluation tests; live accuracy unverified. Extra representative data is retained for review, first two shown in main table |
| Automatic updates, duplicates, corrections, manual review | Existing versioned pipeline; selected tests including all ten official demo cases with a test double |
| Search, statistics, CSV export | Existing browser workspace + real CSV export test |

## Validation and limits
- 386 selected automated tests passed (see `qa-output/final-tests.txt`). They include the ten official emails with an injected test double, and 200 invitations through CSV import, pipeline and CSV export. This is not a live provider test.
- 112 viewport/page/theme reflow checks, initial onboarding, isolated demo, theme toggle and keyboard menu passed with Chromium. Browser networking is blocked in this environment, so QA uses a Python bridge to real FastAPI and SQLite and a test storage shim. Actual browser persistence after reload on Windows was not tested.
- 36 selected static color pairs passed (see `FINAL_CONTRAST_AUDIT.md`). This is not full WCAG 2.2 AA conformance. Full axe-core, screen-reader, all interactive states, focus order, zoom and assistive technology review remain outstanding. Chart color is redundant with text labels.
- Full regression suite not run: Streamlit and some other SDKs not installed here; external package installation was unavailable. No live Gmail/AI/Sheets verification. Google Sheets sync remains preview/explicit CLI write. All claims distinguish fixture, local and live.
- The proposed local schema and Gmail integration require Project Lead review, plus reconciliation with any newer team code. No remote commit, push, merge or deployment was performed.

## Changed files (relative to Studio)
`app/db.py`, `app/api/schemas/organizations.py`, `app/config.py`, `app/agent/matching.py`, `app/web/launch.py`, `app/web/workspace.py`, `app/web/gmail_local.py`, `app/web/gmail_setup.py`, `app/web/walkthrough.py`, workspace and landing HTML/CSS/JS, `.env.example`, `.gitignore`, requirements and launcher, `tests/test_final_edition.py`, updated organization and schema test expectations, `qa/final_browser.py`, `qa/final_contrast.py`, `README.md`, this report and QA output.

Suggested PR title: feat: add local MVP completion candidate, accessible themes and test integrations

Suggested PR body: Add persisted initial invitation status (backup + additive v3), opt-in read-only test Gmail adapter, live synthetic evaluation control, isolated offline walkthrough, onboarding and light/dark themes. 386 selected automated tests and 112 responsive checks passed; external verification, full accessibility audit and team schema/integration review remain. Reconcile with Phase 9 prior to merge.
