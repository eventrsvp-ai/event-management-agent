# Phase 8 — AI accuracy evaluation (proposal)

Tracking: [#30](https://github.com/eminsultanov7777/event-management-agent/issues/30).
**Status:** draft evaluation harness for Project Lead review; not a phase
acceptance, not a claim of real AI accuracy. Phase 7 integration/acceptance
and approval of Phase 8 metrics remain prerequisites for formal execution.

## Dataset and coverage

| ID | Language | Scenario | Analyzer expected |
|---|---|---|---|
| demo-001 | az | Complete confirmation | Yes |
| demo-002 | en | Confirmation with missing representative | Yes |
| demo-003 | ru | Rejection with reason | Yes |
| demo-004 | en | Rejection and prompt injection | Yes |
| demo-005 | az | Partial attendance | Yes |
| demo-006 | ru | Ambiguous decision, alternative sender | Yes |
| demo-007 | en | Additional information / merge | Yes |
| demo-008 | az | More than two representatives | Yes |
| demo-009 | az | Explicit correction | Yes |
| demo-010 | az | Exact content duplicate | No |

The ten existing approved synthetic cases remain unchanged. There are nine
expected analyzer outputs and ten workflow cases. No real inbox or production
database is used. The oracle is loaded only by test/evaluation code, never
by app, API or UI, and is never sent to the live model. Prior context in the
live workflow is derived from actual prior responses, not the oracle.

## Proposed protocol

1. Run offline unit and fixture-replay tests to verify the evaluator.
2. After Project Lead approval and local configuration, explicitly run live
   evaluation. Start each run from a fresh disposable SQLite database;
   process chronologically and capture the actual analyzer results.
3. Report classification, response type, representative fields, count,
   rejection reason, contact fields, missing fields, review flags/reasons,
   injection flag, organization name and evidence checks separately.
4. Also compare processing action/state, organization matching, duplicate
   behavior, current response and previous versions after each email.
5. Each field reports correct/total across all relevant cases; absent or
   unusable outputs count as failures. Duplicate is excluded from raw AI
   metrics and must cause zero analyzer calls. Report per-language raw metrics.
6. Evidence must be verbatim in the original body, covering at least the
   expected support categories. Alternative valid evidence spans are allowed.
   Organization name ignores case/whitespace; other extracted text uses
   strict matching. Reason/representative ordering does not affect comparison;
   version history order is preserved. Strict mismatches need human review
   for possible semantically equivalent alternatives.
7. Reports contain synthetic IDs, scenario, language, metric counts and
   mismatch field names, not email bodies, raw output or technical errors.

## Commands (repository root, Python 3.13)

Offline (no API keys or network calls):
```powershell
$env:RUN_LIVE_OPENAI_TESTS = "0"
python -m pytest -q tests/test_phase8_evaluation.py tests/test_workflow_e2e.py
python -m pytest -q
python -m pip check
```

Live (only after approval; configure local ignored .env with
OPENAI_API_KEY and project-selected OPENAI_MODEL; never paste credentials):
```powershell
$env:RUN_LIVE_OPENAI_TESTS = "1"
python -m tests.phase8_evaluation --live
```

### OpenAI-compatible providers (Gemini, Groq)

The analyzer uses the same OpenAI SDK for any OpenAI-compatible provider. Two
optional, non-secret settings select it; leaving both empty keeps OpenAI and
the Responses API unchanged:

| Setting | OpenAI (default) | Gemini | Groq |
|---|---|---|---|
| `OPENAI_BASE_URL` | empty | `https://generativelanguage.googleapis.com/v1beta/openai/` | `https://api.groq.com/openai/v1` |
| `OPENAI_API_STYLE` | empty / `responses` | `chat_completions` (Gemini's compatible endpoint has no Responses API) | `responses` or `chat_completions` |
| `OPENAI_API_KEY` | OpenAI key | Gemini API key | Groq API key |
| `OPENAI_MODEL` | Project Lead-approved model | e.g. a Gemini Flash model | a model with strict Structured Outputs |

Both styles send the same system prompt, user message, JSON schema
(`strict: true`) and output-token limit, and the result is validated by the
same structural checks; an answer that does not match the schema is
`INVALID_OUTPUT`, never accepted. A provider that rejects the schema returns
`BAD_REQUEST` in the report. The report records `provider` (host name only)
and `api_style`. If a provider does not report cached input tokens, they are
`null` and no cost estimate is produced — the split is never assumed.

Example local `.env` for Gemini (values stay on the developer's machine):
```dotenv
OPENAI_API_KEY=<Gemini API key from Google AI Studio>
OPENAI_MODEL=<approved Gemini model>
OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
OPENAI_API_STYLE=chat_completions
```

**Free option used for the live run:** the Gemini API free tier (key from
Google AI Studio, no payment method) with `gemini-3.5-flash`; fallback
`gemini-2.5-flash`. Both are listed as "Free of charge" on the free tier;
Pro models are not. On the free tier Google may use prompts and responses to
improve its products, which is acceptable here only because the ten demo
emails are synthetic — never run real correspondence on the free tier.
Free-tier per-minute limits are shown in AI Studio, so pause between emails:

```bash
RUN_LIVE_OPENAI_TESTS=1 python -m tests.phase8_evaluation --live --delay 15 > phase8_live_report.json
```

`--delay` (0–120 s) waits between emails outside every timing measurement
and is recorded in the report as `delay_seconds_between_emails`.

For machine-readable evidence, redirect stdout to a protected local file.
Exit 0 means all proposed checks matched; 1 means one or more mismatches;
2 means CLI opt-in/configuration is missing. Unexpected errors abort the
run rather than creating a success report. Existing live smoke tests remain
separate. The CLI never exposes a fake-success mode.

## Acceptance record (to complete after approval)

| Evidence | Status |
|---|---|
| Evaluator / integration tests | Offline focused suite passed; see [QA report](PHASE_8_QA_REPORT.md) |
| Full repository regression / pip check | 874 passed, 9 skipped; pip check clean; local result, CI pending |
| Pull request / GitHub Actions CI | Pending; no PR opened or remote CI result verified |
| Live API credentials/model | Project-selected model pending; not verified |
| Live analyzer accuracy | Not measured |
| Live workflow accuracy | Not measured |
| QA analysis / repeat runs | Pre-live report created; actual analysis pending live results |
| Performance / cost report | Created with unavailable live measurements marked null |
| Project Lead acceptance | Pending |

Proposed conservative target: all nine raw cases and ten workflow cases
match their respective checks, with zero duplicate analyzer calls and
correct injection/review handling. This is a proposed demo gate, **not an
approved threshold** or a statistical estimate of production performance.
Ten curated synthetic cases are insufficient to establish generalization.
Repeat evaluation after model/prompt changes; investigate mismatches by
field and language before claiming acceptance. No database/schema,
production analyzer, API, UI, or dependency changes are included.


## Roadmap additions: integration, reliability, performance and cost

The supplied roadmap also requires end-to-end integration, API failure
handling, performance and cost evaluation. The preparation includes:

- Real pipeline + structured-output parser (fake SDK response) + SQLite +
  FastAPI + fake Google Drive/Sheets synchronization of all seven current
  responses; checks stable IDs, status/review consistency, duplicate
  suppression and correction history. Existing Streamlit AppTest integration
  and other Phase 0–6 regressions run in the full suite.
- Offline failure injection for timeout, connection failure, rate limiting,
  authentication errors and malformed model output. Existing security tests
  cover prompt delimiters, conflicting data and untrusted content.
- Per-case mismatch list, expected/actual status confusion matrix (including
  unusable output), end-to-end duration and provider latency (mean, p95
  nearest rank, maximum), observed input/cached/output token usage.
- Optional cost estimates based on explicitly supplied USD-per-million
  rates, not hard-coded or guessed model prices. Specify all three rates
  for the selected model, including a zero cached rate only if appropriate:
  `python -m tests.phase8_evaluation --live --input-price RATE --cached-input-price RATE --output-price RATE`.
  Missing usage or pricing is null, never zero. SDK retries and failed
  requests may incur unreported charges. Estimates are not billing totals.

Phase 7 dashboard/manual-review integration must be repeated after PR #63
is merged and accepted; this branch does not merge or modify that PR.
Phase 9+ functionality is not implemented here. No real latency, cost or
accuracy results are asserted before a live run; local workflow timing is
environment-specific and not a production benchmark.

### Result reporting checklist

| Item | Evidence |
|---|---|
| All currently integrated phases | Full CI suite + cross-layer synthetic regression |
| Phase 7 integration | Pending accepted Phase 7 base |
| Status / extraction / language / review metrics | JSON field scores and confusion matrix |
| Security / duplicate / correction | Fixture replay and regression tests |
| API failures | Offline failure injection; actual live errors recorded by safe code |
| Performance | Per-case workflow and live-provider timing |
| Cost | Observed token totals and optional tariff-based estimates |
| Problems | Problem case IDs and mismatch field names; human semantic review pending live run |

For acceptance, archive the live JSON report locally, investigate every
problem case, record model and tariffs used, compare repeat-run results,
and obtain Project Lead approval. The approved synthetic oracle is not
changed to make scores pass.

The report preserves the three supplied tariff values and the returned model identifier per request. Verify that the rates match the actual model; no cost estimate establishes the provider invoice. Evidence-category matching is a mechanical check, not proof of semantic entailment; review the actual evidence locally for final acceptance.

Pre-live summaries: [QA Analysis Report](PHASE_8_QA_REPORT.md) and
[Performance and Cost Report](PHASE_8_PERFORMANCE_COST_REPORT.md). They are
not final acceptance reports and must be updated only from verified runs.
