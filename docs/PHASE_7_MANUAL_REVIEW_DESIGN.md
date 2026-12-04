# Phase 7 — Manual Review Workflow Design (P7.1, #35)

**Status:** Proposed for Project Lead review (P7.1). Not approved yet.
**Owner:** Yunis (Phase 7).
**Scope:** Phase 7 only. Builds on the approved Phase 5 design (`docs/PHASE_5_WORKFLOW_DESIGN.md`, #8) and decisions D1–D13 in `docs/DECISIONS.md`. Implementation (#36–#42) starts only after this design is approved **and** Phase 6 is merged into `main`.

## 1. Goal

Give the local operator a safe way to look at everything that needs a human decision and to record that decision, without editing history and without weakening the Phase 5 business rules.

A manual decision always produces a **new immutable record** (a manual response version, a write-once match, or a logged state change). Nothing that already exists is edited or deleted.

## 2. What already exists (no change needed)

| Capability | Where | Used for |
|---|---|---|
| Manual response versions: `source="manual"`, `response_type=None`, `source_email_id=None` | `db.create_response_version`, `response_versions` CHECK | approve / correct |
| `MANUAL` match method, write-once match, match logged by trigger | `db.assign_email_match`, `trg_emails_match_write_once`, `trg_emails_log_match` | manual match |
| Organization review state = current version reasons + reasons of matched emails still in `NEEDS_REVIEW` | `db.refresh_response_review_state` | recompute after every decision |
| Review queue read models (orgs, pending emails, failed emails) | `app/agent/review.py` | queue UI |
| Completeness rules (missing fields, more-than-two flag) | `app/agent/updates.py::completeness` | recompute flags on manual versions |
| Transition guard | `app/agent/states.py::transition` | resolve an email (needs the change in §5) |
| Loopback-only API with Host restriction | `app/api/main.py` (`TrustedHostMiddleware`) | write endpoints |

## 3. Review item types

The queue shows three different kinds of items. The UI and API never merge them into one ambiguous label.

| Type | Source | Example (demo set) | Possible actions |
|---|---|---|---|
| **A. Organization response flagged** | `responses.needs_manual_review = 1`; reasons from the **current version** | ORG-002 `MISSING_REQUIRED_FIELD`, ORG-004 `SUSPICIOUS_INSTRUCTIONS`, ORG-006 `AMBIGUOUS_DECISION` | Approve, Correct |
| **B. Pending email (matched)** | email in `NEEDS_REVIEW` with an organization match; its reasons are added to the org's aggregate | a newer reply with `STATUS_CHANGE_WITHOUT_CORRECTION` | Resolve (after an optional Correct on its org) |
| **C. Unmatched email** | email in `NEEDS_REVIEW` with no match (`ORGANIZATION_NOT_MATCHED`, `INVITATION_NOT_ESTABLISHED`) | stranger sender | Manual match, then Resolve; or Resolve as no change |

Every reason shown carries its **origin**: `version` (current response version) or `email` (a pending email, with its ID).

## 4. Actions

### 4.1 Approve a flagged response (type A)

The reviewer accepts the current data as correct.

- Allowed only when the current status is `CONFIRMED`, `REJECTED` or `PARTIAL`. A `NEEDS_REVIEW` status cannot be approved; it must be **corrected** to a real decision.
- Saves a **new manual version** with the same data as the current version (status, representatives, counts, reason, contact details, evidence).
- Review reasons of the new version:
  - **judgment reasons are cleared** (the human has decided): `AMBIGUOUS_DECISION`, `ORGANIZATION_UNCLEAR`, `CONFLICTING_INFORMATION`, `SENDER_RELATIONSHIP_UNCLEAR`, `REFERS_TO_ATTACHMENT`, `SUSPICIOUS_INSTRUCTIONS`, `OTHER`;
  - **data-derived reasons are recomputed** with the existing completeness rules (`MISSING_REQUIRED_FIELD`, `MORE_THAN_TWO_REPRESENTATIVES`). They stay while the data is still incomplete, which follows #35: "do not clear review reasons while the underlying issue remains unresolved". To clear them, the reviewer uses **Correct** and fills the data.
- The organization flag is then recomputed with `db.refresh_response_review_state`. Reasons of other pending emails stay visible.

### 4.2 Correct a response (type A)

The reviewer enters the correct decision and details.

- Editable fields: `status` (`CONFIRMED`, `REJECTED`, `PARTIAL` only), `attending_count_stated`, `rejection_reason`, `contact_details` (name, position, phone, email), `representatives` (first name, last name, position, email).
- Server-side validation reuses the existing consistency rules (ARCHITECTURE §5.4 and D9):
  - `PARTIAL`: at most 1 representative, count `null` or 1;
  - `REJECTED`: no representatives;
  - `rejection_reason` only with `REJECTED`;
  - `CONFIRMED` with count 1 is refused;
  - emails must be valid; text fields trimmed; empty text becomes `null`;
  - at most the same representative limit the AI path allows (all kept; more than two raises `MORE_THAN_TWO_REPRESENTATIVES`).
- Saves a **new manual version**; missing fields and data-derived reasons are recomputed exactly as in §4.1; judgment reasons are not carried over.
- Evidence: a manual version keeps the evidence list of the version it replaces (the human did not quote new text). The UI shows "Əl ilə düzəliş" as the source.

### 4.3 Manually match an unmatched email (type C)

- Allowed only when the email is in `NEEDS_REVIEW`, has **no match**, and is **not a duplicate**.
- The reviewer picks an **existing invited organization** from a list. No organization is ever created from email content.
- Uses `db.assign_email_match(conn, email_id, organization_id, "MANUAL")`. It is write-once: a second match attempt is refused (`ALREADY_MATCHED`).
- After the match, the email's own reasons move into that organization's aggregate (existing behaviour), so the org shows up in the queue with the email as origin. If the organization has **no response row yet**, there is no aggregate to update (`refresh_response_review_state` leaves it unchanged); the email stays in the email queue until it is resolved.
- Matching **does not change any response**. If the email changes the response, the reviewer uses **Correct** on the organization, then **Resolve** on the email.
- The stored AI proposal is **not re-applied automatically** and the AI is **not re-run** (#35 out of scope).

### 4.4 Resolve an email (types B and C)

Phase 5 treats `NEEDS_REVIEW` as terminal for **automated** processing. Phase 7 adds an explicit **manual** exit (see §5):

| Outcome | Meaning | Condition |
|---|---|---|
| `NO_CHANGE` | "Reviewed; this email does not change the response" (dismissed, unrelated, already covered) | always allowed from `NEEDS_REVIEW` |
| `APPLIED` | "Reviewed; its content was applied by a manual version" | the email is matched **and** its organization has a manual version created **after** the email entered `NEEDS_REVIEW` |

- The transition goes through the Phase 5 guard with an explicit `manual=True` flag (like the existing `retry=True`); automated code can never use it.
- A `REVIEW` / `OK` log row is written for the email (existing codes, see §7).
- The organization flag is recomputed: the email's reasons drop out of the aggregate because it left `NEEDS_REVIEW`.

## 5. State transitions (change to Phase 5 guard — needs approval)

Current table (`app/agent/states.py`) plus the proposed **manual-only** rows:

| From | To | Who | Rule |
|---|---|---|---|
| `RECEIVED` | `ANALYZED` / `NEEDS_REVIEW` / `FAILED` | pipeline | unchanged |
| `ANALYZED` | `APPLIED` / `NO_CHANGE` / `NEEDS_REVIEW` / `FAILED` | pipeline | unchanged |
| `FAILED` | `RECEIVED` | retry only (`retry=True`) | unchanged |
| **`NEEDS_REVIEW`** | **`NO_CHANGE`** | **reviewer only (`manual=True`)** | **new** |
| **`NEEDS_REVIEW`** | **`APPLIED`** | **reviewer only (`manual=True`)** | **new**; condition in §4.4 |
| `APPLIED`, `NO_CHANGE`, `DUPLICATE_CONTENT` | — | — | still terminal |

Automated processing keeps `NEEDS_REVIEW` terminal: a call without `manual=True` from `NEEDS_REVIEW` is still refused.

```mermaid
flowchart TD
    Q[Review queue] -->|type A| A{Status is NEEDS_REVIEW?}
    A -->|no| AP[Approve: new manual version, same data]
    A -->|yes or data wrong| CO[Correct: new manual version, validated data]
    Q -->|type C unmatched| MM[Manual match: existing org, MANUAL, write-once]
    MM --> B[Email now type B, reasons in org aggregate]
    Q -->|type B pending| B
    B --> D{Email changes the response?}
    D -->|yes| CO2[Correct the org] --> RA[Resolve email: APPLIED]
    D -->|no| RN[Resolve email: NO_CHANGE]
    AP --> RF[Recompute org review state]
    CO --> RF
    RA --> RF
    RN --> RF
```

## 6. Review-state aggregation after each action

No flag is ever written directly; every action ends with `db.refresh_response_review_state(organization_id)`.

| Action | Version reasons | Pending-email reasons | Org flag |
|---|---|---|---|
| Approve | judgment cleared, data-derived recomputed | unchanged | recomputed |
| Correct | data-derived recomputed | unchanged | recomputed |
| Manual match | — | email's reasons join the org aggregate | recomputed |
| Resolve email | — | that email's reasons leave the aggregate | recomputed |

## 7. Audit (no schema change proposed)

There is no authentication and no reviewer identity (#35 item 8). Nothing invents a user.

| Action | What records it | New codes? |
|---|---|---|
| Approve / Correct | the new manual version itself (`source="manual"`, `created_at`, previous versions kept and readable) | no |
| Manual match | `MATCH` / `MANUAL` log written by the existing trigger | no |
| Resolve email | `REVIEW` / `OK` log + `STATE_CHANGE` log (trigger) | no |

Limits that follow from keeping the schema (accepted unless the Project Lead wants a migration):
- a manual version cannot point to the email it resolved (`source_email_id` must be `NULL` for manual versions); the link is visible through timing and the email's `REVIEW` log;
- there is no free-text note per decision (would need a column or table).

## 8. Effect on later automated processing (Phase 5 B5 — needs approval)

Today, after any manual version, the pipeline compares a new email with the **current version's source email time**. A manual version has none, so `current_received_at` is `None` and every later email goes to review as `OUT_OF_ORDER_CONFLICT` (`app/agent/pipeline.py`, documented as deferred to #40).

**Proposal:** compare with the `received_at` of the **most recent AI version's source email** in the history (provider time only, as Phase 5 requires "never processing order"). A manual decision does not move the provider-time watermark. Effects:
- a newer reply after a manual decision follows the normal §6 update rules against the manual version's data;
- an older reply is still `superseded` / `OUT_OF_ORDER_CONFLICT` as today;
- if the history has no AI version at all (manual only), later emails go to review (conservative, unchanged).

This is a small change in `pipeline.py` with its own tests, done in #40.

## 9. Atomicity, stale data and repeat submissions

- **One short write transaction per action** (`db.transaction`), covering the version or match, the state change, the log row and the review-state refresh. Any error rolls everything back.
- **Stale protection:** Approve and Correct require `expected_version_id`. If the current version changed since the page was opened, the server refuses with `409 STALE_VERSION` and writes nothing. Resolve and Manual match check the email's current state and match inside the transaction (`409 ALREADY_RESOLVED` / `409 ALREADY_MATCHED`).
- **Repeat submissions:** a second identical request after success fails the same checks (the version changed, or the email already left `NEEDS_REVIEW`), so it can never create a second version or a second state change. The UI also disables the button while a request runs.

## 10. API contract (local-only write endpoints)

Same boundary as today: bound to `127.0.0.1`, `TrustedHostMiddleware`, JSON bodies only (form and `text/plain` posts are refused), no authentication (local MVP, D12). Business logic lives in a service module (`app/agent/manual_review.py`); routes stay thin.

| Method | Path | Body | Success |
|---|---|---|---|
| `POST` | `/api/v1/review/responses/{organization_id}/approve` | `{"expected_version_id": int}` | `200` with the new current response |
| `POST` | `/api/v1/review/responses/{organization_id}/correct` | `{"expected_version_id": int, "status": str, "attending_count_stated": int\|null, "rejection_reason": str\|null, "contact_details": {...}, "representatives": [...]}` | `200` with the new current response |
| `POST` | `/api/v1/review/emails/{email_id}/match` | `{"organization_id": str}` | `200` with the email detail |
| `POST` | `/api/v1/review/emails/{email_id}/resolve` | `{"outcome": "NO_CHANGE" \| "APPLIED"}` | `200` with the email detail |

Errors use the existing format `{"detail": {"code", "message"}}` with Azerbaijani messages:

| HTTP | Code | When |
|---|---|---|
| 404 | `ORGANIZATION_NOT_FOUND` / `RESPONSE_NOT_FOUND` / `EMAIL_NOT_FOUND` | unknown ID |
| 409 | `STALE_VERSION` | `expected_version_id` is not the current version |
| 409 | `ALREADY_MATCHED` / `ALREADY_RESOLVED` / `NOT_IN_REVIEW` | email state does not allow the action |
| 409 | `DUPLICATE_EMAIL` | action on a content duplicate |
| 422 | `INVALID_DECISION` | approve on `NEEDS_REVIEW`, invalid status/fields, `APPLIED` without a later manual version |

Responses never include raw AI output, email bodies (except the existing email detail), or technical errors.

## 11. Dashboard read side (P7.2–P7.5)

- **Search and filters** (#36) on the existing read routes: responses by org name/ID, status, review flag; emails by sender, subject, provider ID, processing state, matched/unmatched, review reason. Parameterized SQL in the data/read layer; deterministic order; no bodies in lists.
- **Organizations without a response** (#37): shown with the **display label "Cavab gözlənilir"**. This is a UI/API label for "no response row", **not a new status**; the four statuses are unchanged.
- **CSV export** (#37): read-only `GET /api/v1/responses/export.csv`, one row per invited organization (including "Cavab gözlənilir"), UTF-8 with BOM so Azerbaijani letters open correctly in Excel, and cells starting with `=`, `+`, `-` or `@` prefixed with `'` so Excel can't run them as formulas.
- The UI keeps using `app/ui/api_client.py` only, `plain_text()` / `st.text` for email text, and Azerbaijani labels from `app/ui/labels.py` (new labels: "Təsdiqlə", "Düzəliş et", "Təşkilata bağla", "Baxıldı — dəyişiklik yoxdur", "Cavab gözlənilir", "Əl ilə düzəliş").

## 12. Out of scope (unchanged from #35)

Creating organizations from email content; editing or deleting versions, emails or logs; re-running the AI instead of a human decision; sending emails or any external action; changing the local-only security boundary; authentication.

## 13. Decisions for Project Lead approval

| # | Decision | Proposal |
|---|---|---|
| P7-1 | Manual exits from `NEEDS_REVIEW` | `→ NO_CHANGE` always, `→ APPLIED` only after a later manual version; reviewer-only flag in the guard (§5) |
| P7-2 | Audit codes / schema | Reuse existing log codes; **no schema migration** (§7) |
| P7-3 | Ordering after a manual version (B5) | Compare with the latest **AI** source email time (§8) |
| P7-4 | Reviewer identity / note | None in the MVP (no auth, no invented user) (§7) |
| P7-5 | Security for write endpoints | Loopback-only + Host restriction + JSON-only is enough for the local MVP (§10) |
| P7-6 | Approve semantics | Clears judgment reasons, recomputes data-derived ones (§4.1) |
| P7-7 | Brief: awaiting reply + export | "Cavab gözlənilir" display label (no new status) + CSV export in #37 (§11) |

## 14. Implementation mapping (after approval and Phase 6 merge)

| Issue | Work | Main files | Tests |
|---|---|---|---|
| #36 P7.2 | search/filter params | `app/api/routes/processing.py`, read helpers in `app/db.py` / `app/agent/review.py` | `tests/test_api_filters.py` |
| #37 P7.3 | dashboard + org table + "Cavab gözlənilir" + CSV export | `app/ui/pages/home.py`, `organizations.py`, `app/api/routes/processing.py` | AppTest + API tests |
| #38 P7.4 | email inbox + detail | `app/ui/pages/processing.py` | AppTest |
| #39 P7.5 | review queue (3 types, reason origin) | `app/ui/pages/review_queue.py` | AppTest |
| #40 P7.6 | service + write API + guard change + B5 fix | `app/agent/manual_review.py`, `app/agent/states.py`, `app/agent/pipeline.py`, `app/api/routes/review_actions.py`, schemas | unit + FastAPI tests (stale, repeat, rollback, isolation, cross-site) |
| #41 P7.7 | action forms + confirm + refresh | `app/ui/pages/review_queue.py`, `app/ui/api_client.py` | AppTest |
| #42 P7.8 | end-to-end + acceptance report | `tests/test_phase7_e2e.py`, docs | full suite + report |

## 15. P7.1 acceptance checklist

- [ ] Approve, correct, manual-match and resolve cases are unambiguous (§4).
- [ ] State transitions and reason resolution are tabled (§5, §6).
- [ ] Audit, atomicity, stale and repeat-submission behaviour defined (§7, §9).
- [ ] Local-only API contract proposed (§10).
- [ ] Schema policy stated: no migration proposed (§7).
- [ ] Open decisions listed for Project Lead approval (§13).
