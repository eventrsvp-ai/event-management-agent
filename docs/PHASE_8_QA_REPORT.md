# Phase 8 — QA Analysis Report (pre-live)

**Status:** Incomplete; not a Phase 8 acceptance report.  
**Prepared:** 2026-12-05  
**Live AI evaluation:** Not run. Model choice and live execution require
Project Lead approval. No real accuracy claim is made.

## Verified offline results

| Check | Result |
|---|---|
| Full repository regression suite (main + Phase 8) | 1023 passed, 9 skipped (per reviewer feedback) |
| Skips | Live OpenAI tests; live requests were not enabled |
| Phase 8 evaluation, metrics, integration, and workflow E2E selectors | 80 passed |
| Dependency consistency (`python -m pip check`) | Passed; no broken requirements |
| Integration path | Synthetic analyzer → pipeline → temporary SQLite → FastAPI → fake Sheets |
| Provider failure coverage | Timeout, connection, rate-limit, authentication, and malformed output are tested with fakes |
| Network safety | Integration tests permit loopback only and reject non-loopback connections |
| Pull request / GitHub Actions CI | Passed: main + Phase 8, 1023 passed, 9 skipped (per reviewer feedback) |

These are offline test results, not AI accuracy results. Fixture-replay
outputs are test doubles and are not included as live model performance.

## Live evaluation results

| Measure | Result |
|---|---|
| Live model / returned model ID | Not selected / not measured |
| Live analyzer requests | Not run |
| Actual-vs-expected accuracy | Not measured |
| Per-language field scores | Not measured |
| Status confusion matrix | Not measured |
| Prompt-injection behavior | Covered offline with synthetic fixtures; live behavior not measured |
| Duplicate handling | Offline workflow checks pass; live analyzer call count not measured |
| Semantic evidence review | Pending actual outputs |

Do not interpret the proposed target in [PHASE_8_EVALUATION.md](PHASE_8_EVALUATION.md)
as a Project Lead-approved accuracy threshold or a population accuracy
estimate.

## Model recommendation and approval gate

**Recommendation for Project Lead review:** use `gpt-4.1-mini` as the first
evaluation candidate to balance extraction quality, latency, and cost for
short multilingual email inputs. This is a recommendation, not an approved
selection or a claim that the model passed this dataset. Before the run,
confirm current API availability and pricing, then explicitly approve the
model and evaluation threshold. Keep `OPENAI_MODEL` local; do not set a
repository default or commit credentials. If the lead prioritizes maximum
accuracy over cost, compare `gpt-4.1` using the same fixed protocol rather
than treating the mini model as an accuracy ceiling.

## Findings and recommendations

1. Phase 7 (#36–#42) is merged into `main` via PR #63; Phase 8 acceptance
   remains pending.
2. Obtain Project Lead approval for the model, allowed live test, and
   acceptance threshold. Configure the key only in the developer's ignored
   local `.env`; never include it in a report or chat.
3. Run the existing CLI on the fresh disposable database and retain its
   machine-readable output in protected local storage. Do not edit expected
   results to improve scores.
4. Review every mismatch by field and language, including actual evidence
   quotes, injection flags, review reasons, duplicate behavior, and correction
   history. Strict string mismatches may need human semantic review.
5. Repeat the run after any model or prompt change and expand the dataset
   before drawing conclusions beyond these ten curated synthetic cases.
6. Publish only verified measurements. Preserve failures and incomplete
   outputs as failures; do not filter them from denominators.

## Limitations

- Ten curated synthetic emails are not representative production data.
- Offline fakes validate plumbing and error handling, not provider behavior.
- No live model, response, latency, token usage, or cost was observed.
- A mechanical evidence substring check does not establish semantic support.
- Phase 7 is merged into `main` via PR #63; Project Lead acceptance of
  Phase 8 remains pending.
