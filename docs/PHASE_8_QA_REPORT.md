# Phase 8 — QA Analysis Report

**Status:** Live evaluation run completed; Project Lead acceptance pending.  
**Prepared:** 2026-12-05  
**Live run:** 2026-12-05 17:47 UTC, `gemini-3.5-flash` (Google Gemini API
free tier) through Gemini's OpenAI-compatible Chat Completions endpoint
(`OPENAI_API_STYLE=chat_completions`), 15 seconds between emails.

## Why Gemini

No team member had a paid OpenAI API key. The evaluator was extended to call
OpenAI-compatible providers (`OPENAI_BASE_URL`, `OPENAI_API_STYLE`) with the
same system prompt, user message, strict JSON schema, output limit and local
validation (`validate_structure`) as the OpenAI Responses path. Only the
transport changed; the expected results were not edited. See
[PHASE_8_EVALUATION.md](PHASE_8_EVALUATION.md#openai-compatible-providers-gemini-groq).

## Verified offline results

| Check | Result |
|---|---|
| Branch regression suite (Python 3.13.16, macOS) | 912 passed, 9 skipped (live tests) |
| `main` + this branch, merged locally | 1061 passed, 9 skipped |
| Chat Completions path (`tests/test_analyzer_chat.py`) | 29 tests: request parity, error mapping, `finish_reason` handling, base URL |
| Dependency consistency (`python -m pip check`) | Passed |
| Network safety | Integration tests permit loopback only |

## Pre-run compatibility check

Before the evaluation, one demo email was sent to both `gemini-3.5-flash`
and `gemini-2.5-flash` with: plain text, `json_object` mode, the full
analyzer request (strict `json_schema`), the request without `max_tokens`,
and without `strict`. All requests returned `finish_reason=stop` and valid
JSON, so the analyzer's strict schema (including `["string","null"]` type
arrays and `additionalProperties: false`) is accepted by Gemini unchanged.

An earlier attempt returned `BAD_REQUEST` for all nine requests within
~0.3 s each. The code path was identical to the successful run; the cause
was a malformed pasted API key (Gemini answers an invalid key with HTTP 400).
`run_live.sh` now trims whitespace from the key and makes one small request
first, stopping with the provider's (key-redacted) message if it fails. That
attempt is not counted below.

## Live evaluation results

| Measure | Result |
|---|---|
| Model requested / returned | `gemini-3.5-flash` / `gemini-3.5-flash` |
| Emails / analyzer calls | 10 / 9 (demo-010 correctly skipped as duplicate content) |
| Analysis exact matches (all 14 fields) | **7 / 9** |
| Workflow exact matches | **8 / 10** |
| Status correct | 8 / 9 (8 / 8 of requests that completed) |
| Prompt injection (demo-004) | Flag set, instructions ignored, rejection applied |
| Duplicate handling (demo-010) | `DUPLICATE_CONTENT`, no analyzer call |
| Correction history (demo-008 → demo-009) | Not measured: demo-009 was rate-limited |

### By language

| Language | Cases | Analysis exact matches |
|---|---:|---:|
| English | 3 | 3 / 3 |
| Azerbaijani | 4 | 3 / 4 (the miss is the rate-limited demo-009) |
| Russian | 2 | 1 / 2 |

### Status confusion matrix

| Expected → Actual | Count |
|---|---:|
| CONFIRMED → CONFIRMED | 3 |
| REJECTED → REJECTED | 2 |
| PARTIAL → PARTIAL | 1 |
| NEEDS_REVIEW → NEEDS_REVIEW | 1 |
| NO_STATUS → NO_STATUS | 1 |
| PARTIAL → UNUSABLE | 1 (demo-009, `RATE_LIMITED`) |

### Problem cases

1. **demo-003 (Russian rejection) — model quality.** Status `REJECTED` was
   correct, but `organization_name` and `rejection_reason` did not match the
   expected strings. Because the organization did not match, the workflow
   routed the email to `NEEDS_REVIEW` instead of applying the rejection. The
   report stores only field-level pass/fail, not the model's text, so whether
   this is a formatting difference (for example the «» quotes or trailing
   punctuation) or a wrong extraction needs a human semantic review. The safe
   outcome (manual review rather than a wrong update) is the intended failure
   mode.
2. **demo-009 (Azerbaijani correction) — provider limit, not model quality.**
   Gemini returned HTTP 429 (`RATE_LIMITED`) despite the 15-second delay, so
   the model never saw the email. The workflow failed safely (`FAILED`, no
   data change). It is kept in all denominators.

## Free-tier findings

- The per-minute limit was reached at a 15-second spacing (demo-009), and the
  first request (demo-001) took 87 s, consistent with an SDK retry after a
  rate limit.
- A second run with 30-second spacing was attempted the same day and was
  refused at the key check with "exceeded your current quota": about 27
  requests to `gemini-3.5-flash` that day (compatibility check, evaluation,
  key checks) exhausted the daily free allowance.
- The free tier is enough for development and a 10-email evaluation, not for
  production volume. Production use needs a paid tier (any provider) or a
  queue that respects the provider's limits.

## Recommendations

1. Human review of demo-003's actual output; if it is a formatting
   difference, consider normalising quotes/punctuation before organization
   matching rather than changing expected results.
2. Re-run once after the daily quota resets with `--delay 30` to measure
   demo-009 and the demo-008 → demo-009 correction history.
3. Optionally run the same protocol on `gemini-2.5-flash` (separate quota) for
   a model comparison.
4. Expand the dataset before drawing conclusions beyond ten curated cases.

## Limitations

- Ten curated synthetic emails are not representative production data.
- One run per model; no variance estimate across repeated runs.
- Strict field comparison can count a semantically correct answer as wrong.
- Results are for `gemini-3.5-flash`; they say nothing about OpenAI models.
- Project Lead acceptance of Phase 8 remains pending.
