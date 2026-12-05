# Phase 7 Report — Dashboard and Manual Review (Issues #36–#42)

**Status:** implemented and tested on branch
`feature/phase-7-dashboard-manual-review`. The branch is pushed to GitHub and
PR #63 is open against `main` (not merged).
**Awaiting Project Lead review and acceptance.** This report is the evidence
for #42 (P7.8); it is not an acceptance decision.

Design: [PHASE_7_MANUAL_REVIEW_DESIGN.md](PHASE_7_MANUAL_REVIEW_DESIGN.md)
(approved, P7-1..P7-9). API: [API.md](API.md). Architecture:
[ARCHITECTURE.md §9c](ARCHITECTURE.md). Choices made inside the design:
[DECISIONS.md — Phase 7 implementation record](DECISIONS.md).

## 1. What was built

| Issue | Work | Main files |
|---|---|---|
| #36 P7.2 | Search and filters on `/responses` and `/emails`; Type A filter (`version_review`); `422 INVALID_FILTER` in Azerbaijani | `app/api/routes/processing.py`, `app/db.py`, `app/agent/review.py` |
| #37 P7.3 | Dashboard: status counts with "Cavab gözlənilir", search/status/review filters, participant table, CSV export with formula-injection protection | `app/ui/pages/organizations.py`, `app/export.py`, export route |
| #38 P7.4 | Email inbox: search, state, matched and review-reason filters; detail follows the filter | `app/ui/pages/processing.py` |
| #39 P7.5 | Review queue split into Type A / B / C, each reason shown once with its origin | `app/ui/pages/review_queue.py` |
| #40 P7.6 | Manual review service (approve, correct, manual match, resolve), schema v2 `manual_resolutions`, state-guard extension, ordering watermark fix, write routes with local-only protection | `app/agent/manual_review.py`, `app/agent/states.py`, `app/agent/pipeline.py`, `app/db.py`, `app/api/routes/review_actions.py`, `app/api/schemas/review.py` |
| #41 P7.7 | Decision forms with a confirm box, stale-version protection, refresh after success, API messages on error | `app/ui/pages/review_queue.py`, `app/ui/api_client.py` |
| #42 P7.8 | End-to-end test, docs, this report | `tests/test_phase7_e2e.py`, docs |

## 2. What did not change

- The four statuses and their Azerbaijani labels. "Cavab gözlənilir" is only a
  UI/CSV label for an invited organization without a response.
- Phase 5 ingestion, duplicate detection, matching, validation and update
  rules. The only pipeline change is the approved P7-3 watermark: ordering is
  compared with the latest **AI** source email, so a manual version no longer
  sends every later email to `OUT_OF_ORDER_CONFLICT`.
- Phase 6 Google Sheets mapping and the explicit sync CLI.
- Append-only history: every decision adds rows; triggers still refuse
  updates and deletes of history. Schema v2 only adds `manual_resolutions`.
- No authentication, no CORS, loopback only. Write protection (Origin check,
  `X-Event-Agent-Request: 1`, JSON-only) blocks cross-site form posts; it is
  not authentication.

## 3. Tests

New Phase 7 test files (collected tests):

| File | Tests | Covers |
|---|---|---|
| `tests/test_api_filters.py` | 33 | Filters, combinations, invalid values, repeated filters, Type A filter |
| `tests/test_export.py` | 21 | CSV rows/columns, BOM, "Cavab gözlənilir", formula injection incl. leading whitespace/control/format characters |
| `tests/test_manual_review.py` | 44 | Service rules, stale and repeat submissions, schema v2 triggers and migration, guard, watermark |
| `tests/test_api_review_actions.py` | 26 | Write routes, Origin/header/content-type protection, error codes, no CORS |
| `tests/test_ui_dashboard.py` | 7 | Status counts, filters, CSV built only on click, detail picker follows filters (UI → API → SQLite) |
| `tests/test_ui_inbox.py` | 2 | Inbox filters and plain-text detail |
| `tests/test_ui_review_actions.py` | 11 | Queue types, confirm box, approve/correct/match/resolve, stale page, item resolved elsewhere, stable picker, resolve right after match, API errors |
| `tests/test_phase7_e2e.py` | 2 | Full run below; replay after manual review |
| `tests/test_api_threads.py` | 2 | Request connection works across worker threads (manual QA bug 1) |
| **Total** | **148** | |

The service tests were mutation-checked during #40: five deliberate faults
were put into `app/agent/manual_review.py` one at a time and each made at
least one test fail; the faults were then removed.

**End-to-end (`tests/test_phase7_e2e.py`).** The ten demo emails run through
the real pipeline (fixture analyzer only). Then, using only the HTTP API:
ORG-002 corrected, ORG-004 approved, ORG-006 corrected; a matched pending
email of ORG-001 is applied to a new manual version; an unmatched email is
manually matched to ORG-003 and closed as `NO_CHANGE`. The queue ends empty,
every old version row is byte-for-byte unchanged, four manual versions were
added, the `needs_review` filter is empty and the CSV shows the corrected
data. Blocked writes (no header, foreign Origin, form body) and a stale
repeat write nothing. Replaying the demo set after manual review creates no
version and changes no current response.

**Full suite and checks:** see §5.

## 3a. Manual QA (live API + Streamlit, fictional demo data)

The app was run for real (Uvicorn on 127.0.0.1:8000, Streamlit on 8501) on a
temporary database: the ten demo emails processed with fixture output, plus
two fictional review emails carrying HTML/Markdown/formula text and a
prompt-injection line. Checked by hand with `curl` and the browser:

| Area | Result |
|---|---|
| Schema upgrade | A v1 database built by `main`'s code upgraded to v2 by `app.bootstrap`; all existing rows identical; second run is a no-op; decisions work on the upgraded DB |
| Filters | Valid, invalid (`422 INVALID_FILTER`), 201-char search, whitespace-only and SQL-like search all behave |
| CSV | BOM, 7 rows × 23 columns, Azerbaijani labels, `nosniff` + `no-store` + attachment |
| Write protection | No header, `0` header, foreign / `null` / wrong-port Origin, form and `text/plain` bodies, bad Host, CORS preflight, GET on a POST route: all refused, nothing written |
| Bad bodies | String id, extra field, broken / empty / non-UTF-8 JSON: `422 INVALID_DECISION` |
| Races | 10 parallel approves, 6 parallel matches to different organizations, 5 parallel resolves, 6 parallel corrections: exactly one 200, the rest 409, one write |
| Untrusted text in UI | `<script>`, `<img onerror>`, Markdown link and `=HYPERLINK` shown as literal text; no image, link or script in the DOM |
| Decision flows | Match, resolve `NO_CHANGE`, refused no-op approve (clear Azerbaijani message), confirm box required |
| Mobile 375 px | No horizontal overflow on Təşkilatlar, Emal vəziyyəti, Yoxlama növbəsi |

**Bugs found and fixed (each with a regression test):**

1. **HTTP 500 under concurrent requests (present in `main` too).** `get_db`
   opened the SQLite connection in one worker thread and FastAPI ran the route
   in another; `sqlite3` refuses that by default. 11 of 40 parallel GETs on
   `/responses` failed, and losing match/resolve races got 500 instead of
   409. Fix: `db.connect(..., any_thread=True)` for the API's per-request
   connection only (still one request at a time). After: 100/100 parallel
   GETs succeed; races give one 200 and 409s. Test: `tests/test_api_threads.py`.
2. **Non-UTF-8 body** got FastAPI's English `400` text instead of the shared
   Azerbaijani format; now `422 INVALID_DECISION` on review routes.
3. **Review page picker followed list positions, not items.** When another
   tab resolved an item, the picker jumped to a neighbour and a submit from
   the old page was dropped without a word; in the browser the picker could
   even keep the old label above another organization's form. Fix: stable
   item ids, an explicit "already resolved elsewhere — nothing was sent"
   message, and the picker value is always set on the server so the label
   matches the form. Tests in `tests/test_ui_review_actions.py`.

**Follow-up nits, now fixed:** on Təşkilatlar the "Cavabın təfərrüatları"
picker now follows the table search and filters; a repeated query parameter
(`?state=A&state=B`) on `/responses` and `/emails` is refused with
`422 INVALID_FILTER` instead of silently using the last value.

## 3c. Browser check (2026-12-05)

Run in the real browser against the live API and Streamlit on a fresh
temporary database: the ten demo emails (fixture output) plus three fictional
review emails. Desktop 1366×768 and mobile 375×812.

| Check | 1366 px | 375 px |
|---|---|---|
| Dashboard (Təşkilatlar): counts, filters, table, CSV | OK | OK, no horizontal overflow |
| Email inbox (Emal vəziyyəti): counts, filters, detail | OK | OK, no horizontal overflow |
| Review queue: Type A (responses), B (matched emails), C (unmatched) | OK | OK, no horizontal overflow |
| Approve — ORG-004 | New manual version; item left the queue | — |
| Correct — ORG-002 | Invalid data refused with the backend's Azerbaijani message; a valid correction created a manual version; data-based reasons stay until the data is fixed | — |
| Manual match — email #11 → ORG-003, #13 → ORG-001 | Linked; item moved from Type C to Type B | — |
| Resolve `NO_CHANGE` — #13, #11 | Item left the queue | OK (#11) |
| Confirm box | Submit without it is refused with a warning | Same |
| Untrusted text (HTML, Markdown link, script) | Shown as plain text | Same |

No server errors, no exceptions on any page. The `APPLIED` path (correct the
organization, then apply) is covered by `tests/test_phase7_e2e.py` and
`tests/test_ui_review_actions.py`; it was checked by hand on 2026-12-04.

**Bug found and fixed (4).** After a manual match, sending a decision for the
same email on the same page crashed the review page (`IndexError`) and the
decision was not saved. Cause: Streamlit's browser sends back the picker's
*label*, not its value, and the email's label contained its match status
("təşkilat tapılmadı" → "ORG-003"), so the label changed under the browser.
Fix: picker labels never change while an item is in the queue (the
organization is now shown in the email header instead), and an unknown picker
value no longer crashes the page. Regression test:
`test_resolve_right_after_match_in_the_same_page`, which sends the old label
as the browser does. Verified again in the browser after the fix.

Tooling note: in the 375 px emulation the test browser's taps did not tick
Streamlit's built-in checkbox, so the confirm box was set with the form tool
for that one step; the warning for an unticked box showed as expected.

## 3b. Performance

Measured on a fictional 500-organization database (997 emails) with the live
API and Streamlit. Before, the current-response list ran several queries per
organization (N+1); it now loads responses, versions with their source email,
and representatives in three batched queries. The CSV "last email date" is one
window query instead of one per organization. The CSV is built only when the
button is clicked, not on every page rerun.

| Path | Queries before → after | Time before → after |
|---|---|---|
| `GET /responses` | 4940 → 5 | 254 ms → 21 ms |
| `GET /responses/export.csv` | 5441 → 6 | 278 ms → 19 ms |
| `GET /responses?needs_review=true` | 776 → 5 | — |
| Təşkilatlar page rerun (UI) | — | 1067 ms → 129 ms |

Same output: the JSON of every read endpoint and the CSV were saved before the
change and compared after it — byte-for-byte identical. `/review-queue` and
`/emails?reason=` were left as they are: they scale with pending emails only
(~60 queries, ~7 ms on this database).

## 4. Known limits

- Single local operator. Decisions record no operator name or free-text
  reason (not in the approved design).
- The UI's allowed Origin assumes Streamlit on port 8501.
- Live OpenAI is still not verified; all processing in tests uses fixture
  analyzer output.
- Gmail (Phase 9) and later phases are out of scope.
- Google Sheets is not synced automatically after a manual decision; the
  explicit `app.sync_sheets` CLI is still the only sync path.

## 5. Verification record

| Check | Result |
|---|---|
| Full pytest suite | **999 passed, 9 skipped** with `RUN_LIVE_OPENAI_TESTS=0` after the browser-check fix (2026-12-05, Windows, Python 3.13); 998 after the performance commit, 992 after the manual-QA fixes, 986 before them. The 9 skips are the live OpenAI tests |
| `pip check` | Local venv has no pip (uv-managed): `uv pip check` — all 69 installed packages compatible. CI runs `pip check` on the PR. |
| `git diff --check` | Clean |
| Live OpenAI tests | Skipped (`RUN_LIVE_OPENAI_TESTS` not enabled, no credentials) |
| Live Google | Not run in Phase 7 (no Sheets code changed) |
| Dependency pin | First CI run failed (147 tests) because CI installed `opentelemetry-api` 1.46.0, an unpinned FastAPI dependency whose new `get_logger()` signature breaks FastAPI 0.165 on every request. `requirements.txt` now pins `opentelemetry-api==1.45.2`. Fresh venv from `requirements.txt`: 986 passed, 9 skipped; with 1.46.0 the failure reproduces. |

Commits on the branch (oldest first): `c4e354e` #36, `fc20db2` #40 service,
`3991ada` + `6d637d1` #40 API, `737d363` #37, `d4e6a00` #38, `e6a211e`
#39/#41, `665ab6d` #42, `3b39b07` dependency pin, `b6a8fb6` manual-QA fixes, `4aa6309` performance, then the browser-check fix and status docs.
