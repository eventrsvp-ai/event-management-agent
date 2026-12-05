# Phase 8 — Performance and Cost Report (pre-live)

**Status:** Not measured; this is a pre-live report, not a final result.  
**Prepared:** 2026-12-05  
**Model:** Pending Project Lead selection and approval.

## Actual live measurements

Unavailable measurements are `null`, not zero. No live OpenAI request has
been made, so the values below are intentionally unreported:

| Metric | Actual |
|---|---:|
| Live request count | `null` |
| Mean provider latency | `null` |
| P95 provider latency (nearest rank) | `null` |
| Maximum provider latency | `null` |
| Input tokens | `null` |
| Cached input tokens | `null` |
| Output tokens | `null` |
| Estimated API cost (USD) | `null` |
| Cost coverage | `null` |

The main + Phase 8 suite passed (1023 passed, 9 skipped, per reviewer
feedback). Its test-double
durations are not provider latency or a production performance benchmark and
are intentionally not presented as live measurements.

For nine latency observations, nearest-rank P95 is the ninth ordered value
(`ceil(0.95 × 9) = 9`), so it equals the sample maximum. This is correct, but
does not provide a separate tail-latency signal at this sample size.

## Measurement procedure

After Project Lead approval, use the approved model in the local ignored
`.env` and specify the selected model's verified current rates. Do not put an
API key or `.env` value in the command, report, or repository.

```powershell
$env:RUN_LIVE_OPENAI_TESTS = "1"
python -m tests.phase8_evaluation --live `
  --input-price RATE `
  --cached-input-price RATE `
  --output-price RATE
```

`RATE` means USD per one million tokens. Supply all three rates from the
provider's current pricing page; do not infer rates from examples or assume
cached input is free. The evaluator records per-case workflow/provider time,
logical requests, observed input/cached/output token usage, and an estimated
cost when usage and all rates are available. Missing usage or rates remain
`null`. SDK retries and unreported failed requests may incur costs not
reflected in the estimate, which is not an invoice.

Archive the JSON output only in protected local storage. Verify the returned
model ID matches the model whose rates were supplied before interpreting the
cost estimate.

## Acceptance status

| Requirement | Status |
|---|---|
| Real per-email processing time and provider latency | Pending approved live run |
| Average, P95, and maximum provider latency | Pending approved live run |
| Actual input, cached-input, and output tokens | Pending approved live run |
| Model-rate cost estimate | Pending approved model and rates |
| Project Lead acceptance | Pending |
