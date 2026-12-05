# Phase 8 — Performance and Cost Report

**Status:** Measured on one live run; Project Lead acceptance pending.  
**Prepared:** 2026-12-05  
**Model:** `gemini-3.5-flash`, Google Gemini API free tier, OpenAI-compatible
Chat Completions endpoint. 10 demo emails, 15 seconds between emails (the
pause is outside all timings).

## Live measurements

| Metric | Actual |
|---|---:|
| Logical analyzer requests | 9 (demo-010 skipped as duplicate) |
| Requests with reported usage | 8 (demo-009 was rate-limited) |
| Mean provider latency | 14.02 s |
| Median provider latency | 5.22 s |
| P95 provider latency (nearest rank) | 87.43 s |
| Maximum provider latency | 87.43 s (demo-001) |
| Total workflow time (10 emails) | 126.23 s |
| Input tokens | 14,673 (≈1,834 per completed request) |
| Cached input tokens | `null` (not reported by the provider) |
| Output tokens | 2,151 (≈269 per completed request) |
| Estimated API cost | $0 on the free tier; paid-rate estimate `null` |
| Cost coverage | Incomplete: no rates supplied, one request without usage |

### Per-email provider latency

| Email | Language | Seconds | Note |
|---|---|---:|---|
| demo-001 | az | 87.43 | First request; consistent with an SDK retry after a rate limit |
| demo-002 | en | 4.62 | |
| demo-003 | ru | 5.55 | |
| demo-004 | en | 5.09 | Prompt-injection case |
| demo-005 | az | 5.55 | |
| demo-006 | ru | 3.87 | |
| demo-007 | en | 5.22 | |
| demo-008 | az | 6.59 | Largest output (562 tokens) |
| demo-009 | az | 2.23 | HTTP 429 `RATE_LIMITED`, no usage |
| demo-010 | az | — | Duplicate content; no provider call (0.002 s workflow) |

**Reading the numbers:** a normal request took about 4–7 seconds. The mean
and P95 are dominated by the single 87-second outlier. With nine
observations, nearest-rank P95 is the ninth ordered value
(`ceil(0.95 × 9) = 9`), so it equals the maximum and gives no separate tail
signal at this sample size.

## Cost

The run used the free tier, so it cost nothing. A paid-tier estimate is left
`null` on purpose: no verified current rates were supplied, and the evaluator
does not guess prices. To estimate it, re-run with the provider's current
rates:

```bash
python -m tests.phase8_evaluation --live --delay 15 \
  --input-price RATE --cached-input-price RATE --output-price RATE
```

`RATE` is USD per one million tokens from the provider's pricing page. As a
size reference only: this workload is about 1.8K input and 0.3K output tokens
per email, so 1,000 emails would be about 1.8M input and 0.3M output tokens.

## Free-tier limits observed

| Limit | What happened |
|---|---|
| Per minute | Reached at 15-second spacing: demo-009 got HTTP 429 |
| Per day | A second run (30-second spacing) was refused with "exceeded your current quota" after about 27 requests that day |

These limits are fine for development and a small evaluation, not for
production volume.

## How the run was made

The API key was typed into a hidden prompt on the developer's machine, held
only in that shell's environment, and never written to a file, report, chat or
repository. Settings used:

```bash
OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
OPENAI_API_STYLE=chat_completions
OPENAI_MODEL=gemini-3.5-flash
RUN_LIVE_OPENAI_TESTS=1
python -m tests.phase8_evaluation --live --delay 15
```

SDK retries and unreported failed requests may incur cost on a paid tier that
the estimate does not show; it is not an invoice.

## Acceptance status

| Requirement | Status |
|---|---|
| Real per-email processing time and provider latency | Measured (above) |
| Average, P95 and maximum provider latency | Measured; P95 = max at n = 9 |
| Actual input, cached-input and output tokens | Measured; cached not reported by Gemini |
| Model-rate cost estimate | Free tier = $0; paid estimate pending verified rates |
| Project Lead acceptance | Pending |
