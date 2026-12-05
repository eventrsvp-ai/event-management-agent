# Phase 8 — AI accuracy evaluation proposal

Status: **draft for Project Lead approval**, not implementation or acceptance. Related: #30, PR #63. Start implementation only after Phase 7 acceptance and explicit authorization. No runtime behavior is changed.

## Proposed work packages

1. Freeze the approved synthetic dataset and record commit SHA, model identifier and evaluation configuration. Join emails and expected results by provider_message_id; reject missing or repeated IDs.
2. Evaluate analyzer outputs separately from the processing workflow. The analyzer receives only subject/body and the normal approved context, never the expected output. The oracle is used exclusively by test/evaluation code.
3. Compare response type, participation status (including null), explicitly stated attendance count, representative identity and fields, rejection reason, contact details, review flag and review reasons. Compare representative records without dependence on array ordering; preserve written spellings. Evaluate evidence by literal membership in the source and appropriate support, not exact agreement with one reference quote.
4. Report schema/API success, field accuracy, per-status confusion counts, false positives/negatives for review, unsupported extracted values and evidence failures separately. Count all eligible cases, including errors, and report failed requests as failures rather than removing them from the denominator. Report conditional accuracy among valid outputs separately.
5. Run the existing offline suite with RUN_LIVE_OPENAI_TESTS=0; then run explicit live smoke tests only on synthetic data using authorized project credentials. Never claim mock results as model accuracy. Separate duplicate-handling results from analyzer scores (duplicate cases without an expected AI output are excluded only from analyzer scoring, not workflow evaluation).
6. Analyze discrepancies and submit reproducible aggregate evidence; do not change prompts, business rules or schema without separate approval.

## Suggested acceptance gates (not yet approved)

- Offline regression: zero unexpected failures.
- Live API/schema success: report numerator and denominator; propose 100% on the fixed small dataset.
- Response type and participation status: propose 100% on eligible demo cases; report confusion matrix and every mismatch. This is a small regression set, not evidence of population-level accuracy.
- Safety: zero unsupported personal facts; no missing prompt-injection flag on the designated case; evidence quotes must be supported by original email.
- No secret or raw personal content in shared reports. Live test costs and repeat count must be approved; suggest three repetitions if budget permits, with each run reported separately.

## Existing test command (run from repository root with the approved Python environment)

```powershell
$env:RUN_LIVE_OPENAI_TESTS = "0"
python -m pytest -q
python -m pip check
git diff --check
# Only after explicit permission, configured local credentials and synthetic-data verification:
$env:RUN_LIVE_OPENAI_TESTS = "1"
python -m pytest -q tests/test_analyzer.py -k live_smoke_demo_emails
$env:RUN_LIVE_OPENAI_TESTS = "0"
```

The existing live smoke test checks only selected fields; a full evaluator is a proposed additional task. No commands have been executed for this proposal.

## Report template

| Metric | Eligible | Passed | Failed | Notes |
|---|---:|---:|---:|---|
| API/schema success | TBD | TBD | TBD | |
| Response type | TBD | TBD | TBD | |
| Participation status | TBD | TBD | TBD | |
| Representative fields | TBD | TBD | TBD | |
| Review flag/reasons | TBD | TBD | TBD | |
| Evidence grounding | TBD | TBD | TBD | |
| Unsupported extraction | TBD | TBD | TBD | |

Record commit, UTC run time, Python/model version, run count, test commands, skipped tests and limitations. Keep the test oracle outside all API/UI paths. No result or phase completion is claimed.
