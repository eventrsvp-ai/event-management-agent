# Phase 7 — Manual Review Workflow Design (P7.1, #35)

**Status:** Proposed for Project Lead review (P7.1), revision 2 (addresses the review on PR #61). Not approved yet.
**Owner:** Yunis (Phase 7, #35–#42).
**Scope:** Phase 7 only. Builds on the approved Phase 5 design (`docs/PHASE_5_WORKFLOW_DESIGN.md`, #8) and decisions D1–D13 in `docs/DECISIONS.md`.

**Dependencies before any Phase 7 implementation (#36–#42):**
1. PR #59 — Phase 5 P5.18 documentation and acceptance (#25) — merged into `main`.
2. PR #60 — Phase 6 Google Drive/Sheets synchronization — retargeted/rebased onto `main` after #59 merges, merged, and Phase 6 verification and acceptance completed.
3. This design (P7.1) approved.

## 1. Goal

Give the local operator a safe way to look at everything that needs a human decision and to record that decision, without editing history and without weakening the Phase 5 business rules.

A manual decision always produces a **new immutable record** (a manual response version, a write-once match, a resolution link, or a logged state change). Nothing that already exists is edited or deleted.

## 2. What already exists

| Capability | Where | Used for |
|---|---|---|
| Manual response versions: `source="manual"`, `response_type=None`, `source_email_id=None` | `db.create_response_version`, `response_versions` CHECK | approve / correct |
| `MANUAL` match method, write-once match, match logged by trigger | `db.assign_email_match`, `trg_emails_match_write_once`, `trg_emails_log_match` | manual match |
| Organization review state = current-version reasons + reasons of matched emails still in `NEEDS_REVIEW` | `db.refresh_response_review_state` | recompute after every decision |
| Review queue read models | `app/agent/review.py` | queue UI (Type A filter changes, §3) |
| Completeness rules (missing fields, more-than-two flag) | `app/agent/updates.py::completeness` | recompute data-derived reasons on manual versions |
| Transition guard | `app/agent/states.py::transition` | resolve an email (change in §5) |
| Loopback-only API, `TrustedHostMiddleware`, no CORS middleware | `app/api/main.py` | base for write protection (§10) |

What does **not** exist: a way to record that a specific email was resolved by a specific manual version. A manual version must have `source_email_id = NULL` (CHECK), and `processing_logs` has no column for a version reference. §7 proposes the smallest schema addition for this.

## 3. Review item types

Each reason is shown exactly once, under its own origin. Nothing is derived from the aggregated `responses.needs_manual_review` flag alone.

| Type | Defined by | Reason origin | Possible actions |
|---|---|---|---|
| **A. Organization response** | the **current version's own `review_reasons` is non-empty** (`version_review_reasons`) | `version` | Approve, Correct |
| **B. Pending matched email** | email in `NEEDS_REVIEW` **with** an organization match | `email` (with email ID) | Resolve (after an optional Correct on its org) |
| **C. Unmatched email** | email in `NEEDS_REVIEW` **without** a match (`ORGANIZATION_NOT_MATCHED`, `INVITATION_NOT_ESTABLISHED`) | `email` | Manual match, then Resolve; or Resolve as `NO_CHANGE` |
| (Failed) | email in `FAILED` | — | listed for information; retried only through P5.12 |

Consequences:
- An organization whose aggregated flag is set **only** because of a pending email does **not** appear as Type A; that email appears once as Type B.
- An organization with both its own version reasons and pending emails appears once as Type A (version reasons only), and each pending email appears once as Type B.
- The aggregated flag stays as today (it feeds the dashboard indicator and Phase 6 sync); it is no longer used to build Type A.
- The existing `get_organization_review_queue` (filters on `needs_manual_review = 1`) changes in #36/#39 to filter on non-empty current-version reasons.

Demo set after processing: Type A = ORG-002 (`MISSING_REQUIRED_FIELD`), ORG-004 (`SUSPICIOUS_INSTRUCTIONS`), ORG-006 (`AMBIGUOUS_DECISION`).

## 4. Actions

### 4.1 Approve an organization response (Type A)

The reviewer accepts the current data as correct.

- Requires `expected_version_id` = the current version.
- Allowed only when the current status is `CONFIRMED`, `REJECTED` or `PARTIAL`. A `NEEDS_REVIEW` status must be **corrected**.
- Saves a **new manual version** with the same data as the current version.
- Reasons of the new version:
  - **judgment reasons cleared** (a human decided): `AMBIGUOUS_DECISION`, `ORGANIZATION_UNCLEAR`, `CONFLICTING_INFORMATION`, `SENDER_RELATIONSHIP_UNCLEAR`, `REFERS_TO_ATTACHMENT`, `SUSPICIOUS_INSTRUCTIONS`, `OTHER`;
  - **data-derived reasons recomputed** with the existing completeness rules (`MISSING_REQUIRED_FIELD`, `MORE_THAN_TWO_REPRESENTATIVES`). They stay while the data is still incomplete (#35: do not clear reasons while the issue is unresolved). To clear them, use **Correct**.
- Org review state recomputed with `db.refresh_response_review_state`; pending-email reasons stay with their emails.

### 4.2 Correct an organization response (Type A)

- Requires `expected_version_id` = the current version.
- Editable: `status` (`CONFIRMED`, `REJECTED`, `PARTIAL`), `attending_count_stated`, `rejection_reason`, `contact_details` (name, position, phone, email), `representatives` (first name, last name, position, email).
- Server-side validation reuses the existing rules (ARCHITECTURE §5.4, D9): `PARTIAL` ≤ 1 representative and count `null`/1; `REJECTED` no representatives; `rejection_reason` only with `REJECTED`; `CONFIRMED` with count 1 refused; valid emails; text trimmed, empty → `null`; more than two representatives kept and flagged.
- Saves a **new manual version**; missing fields and data-derived reasons recomputed as in §4.1; judgment reasons not carried over.
- Evidence: the manual version keeps the evidence list of the version it replaces.

### 4.3 Manually match an unmatched email (Type C)

- Allowed only for an email in `NEEDS_REVIEW`, **without** a match, **not** a content duplicate.
- The reviewer picks an **existing invited organization**; no organization is ever created from email content.
- `db.assign_email_match(conn, email_id, organization_id, "MANUAL")`, write-once; a second attempt → `ALREADY_MATCHED`.
- The email becomes Type B. If its organization has a response row, its reasons join the org aggregate; if not, nothing else changes.
- No response changes; the stored AI proposal is **not** re-applied and the AI is **not** re-run.

### 4.4 Resolve a pending email (Types B and C)

| Outcome | Meaning | Required input | Validation (same transaction) |
|---|---|---|---|
| `NO_CHANGE` | reviewed; this email does not change the response | — | email in `NEEDS_REVIEW` |
| `APPLIED` | reviewed; its content was applied by **this specific** manual version | `manual_version_id` | see below |

`APPLIED` is accepted only if **all** hold, checked inside the write transaction:
1. the email is in `NEEDS_REVIEW` and **matched** to an organization;
2. `manual_version_id` exists and has `source = 'manual'`;
3. that version belongs to the **email's matched organization**;
4. that version is the organization's **current** version (the reviewer applies to the latest state; a stale ID → `409 STALE_VERSION`);
5. the version was created **after** the email entered `NEEDS_REVIEW` (the last `STATE_CHANGE` → `NEEDS_REVIEW` log of the email);
6. the email has **no existing resolution link** (§7).

On success, in one transaction: insert the resolution link (§7) → transition `NEEDS_REVIEW → APPLIED` (guard, `manual=True`) → `REVIEW` / `OK` log on the email → `refresh_response_review_state`.

An unrelated manual edit can no longer satisfy `APPLIED`: the reviewer must name the version, and the server records and validates the exact email ↔ version pair.

## 5. State transitions (change to the Phase 5 guard — needs approval)

| From | To | Who | Rule |
|---|---|---|---|
| `RECEIVED` | `ANALYZED` / `NEEDS_REVIEW` / `FAILED` | pipeline | unchanged |
| `ANALYZED` | `APPLIED` / `NO_CHANGE` / `NEEDS_REVIEW` / `FAILED` | pipeline | unchanged |
| `FAILED` | `RECEIVED` | retry only (`retry=True`) | unchanged |
| **`NEEDS_REVIEW`** | **`NO_CHANGE`** | **reviewer only (`manual=True`)** | **new** |
| **`NEEDS_REVIEW`** | **`APPLIED`** | **reviewer only (`manual=True`)** | **new**; only with a validated resolution link (§4.4) |
| `APPLIED`, `NO_CHANGE`, `DUPLICATE_CONTENT` | — | — | still terminal |

A transition from `NEEDS_REVIEW` without `manual=True` is still refused, so automated processing cannot use these rows.

```mermaid
flowchart TD
    Q[Review queue] -->|Type A: current-version reasons| A{Current status NEEDS_REVIEW?}
    A -->|no, data correct| AP[Approve: new manual version, same data]
    A -->|yes, or data wrong| CO[Correct: new manual version, validated data]
    Q -->|Type C: unmatched email| MM[Manual match: existing org, MANUAL, write-once]
    MM --> B[Type B: pending matched email]
    Q -->|Type B| B
    B --> D{Does the email change the response?}
    D -->|yes| CO2[Correct the org: manual version V] --> RA["Resolve APPLIED with manual_version_id = V (link validated and stored)"]
    D -->|no| RN[Resolve NO_CHANGE]
    AP --> RF[Recompute org review state]
    CO --> RF
    RA --> RF
    RN --> RF
```

## 6. Review-state aggregation after each action

No flag is written directly; every action ends with `db.refresh_response_review_state(organization_id)`.

| Action | Current-version reasons (Type A) | Pending-email reasons (Type B) | Aggregate flag |
|---|---|---|---|
| Approve | judgment cleared, data-derived recomputed | unchanged | recomputed |
| Correct | data-derived recomputed | unchanged | recomputed |
| Manual match | — | email's reasons join the org aggregate | recomputed |
| Resolve | — | that email leaves `NEEDS_REVIEW`, its reasons leave the aggregate | recomputed |

## 7. Audit and the one schema addition

No authentication, no reviewer identity, no free-text note (P7-4, approved).

| Action | Recorded by | New code or schema? |
|---|---|---|
| Approve / Correct | the new manual version (`source="manual"`, `created_at`; earlier versions kept) | no |
| Manual match | `MATCH` / `MANUAL` log (existing trigger) | no |
| Resolve `NO_CHANGE` | `REVIEW` / `OK` log + `STATE_CHANGE` log | no |
| Resolve `APPLIED` | **resolution link row** + `REVIEW` / `OK` + `STATE_CHANGE` | **one new table** |

### 7.1 Why a schema addition is needed

The existing schema cannot represent "email E was applied by manual version V":
- manual versions must have `source_email_id = NULL` (`response_versions` CHECK);
- `processing_logs` has no version column; storing a version ID in its `ai_output` JSON would misuse an AI-output field.

### 7.2 Smallest proposed change (needs approval, P7-8)

One new append-only table, schema version **1 → 2**:

```sql
CREATE TABLE IF NOT EXISTS manual_resolutions (
  id                  INTEGER PRIMARY KEY,
  email_id            INTEGER NOT NULL UNIQUE REFERENCES emails(id),
  response_version_id INTEGER NOT NULL REFERENCES response_versions(id),
  created_at          TEXT NOT NULL
) STRICT;
```

Triggers (same style as the existing ones):
- **insert check:** the version has `source = 'manual'`; the email is matched and its `matched_organization_id` equals the version's organization; the email is in `NEEDS_REVIEW` and not a duplicate;
- **no update, no delete** (append-only, like `response_versions` and `processing_logs`).

`email_id UNIQUE` makes a second resolution of the same email impossible at the database level; one manual version may resolve several emails.

Migration in `db.init_db`: accept `user_version` 0, 1 or 2; for 1 run the additive `CREATE TABLE` / `CREATE TRIGGER` statements and set `user_version = 2`; nothing is dropped or rewritten. `app.bootstrap` performs the upgrade; the API keeps refusing an unprepared database (`DATABASE_NOT_INITIALIZED`) until then. `NO_CHANGE` needs no link row.

## 8. Ordering after a manual version (P7-3, approved)

New emails are compared with the provider `received_at` of the **latest AI version's source email** in the organization's history (never processing order). A manual decision does not move this watermark. If the history has no AI version, later emails go to review (conservative). Implemented in `app/agent/pipeline.py` in #40 with tests.

## 9. Atomicity, stale data and repeat submissions

- **One short write transaction per action** (`db.transaction`): the version/match/link, the state change, the log row and the review-state refresh. Any error rolls back everything.
- **Stale protection:** Approve/Correct require `expected_version_id`; Resolve `APPLIED` requires `manual_version_id` = the current version. A mismatch → `409 STALE_VERSION`, nothing written.
- **Repeat submissions:** a second identical request fails the same checks (version changed; email no longer in `NEEDS_REVIEW`; `email_id UNIQUE` in `manual_resolutions`), so it cannot create a second version, link or state change. The UI also disables the button while a request runs.

## 10. API contract and write protection

Business logic lives in `app/agent/manual_review.py`; routes stay thin.

| Method | Path | Body | Success |
|---|---|---|---|
| `POST` | `/api/v1/review/responses/{organization_id}/approve` | `{"expected_version_id": int}` | `200`, new current response |
| `POST` | `/api/v1/review/responses/{organization_id}/correct` | `{"expected_version_id": int, "status": str, "attending_count_stated": int\|null, "rejection_reason": str\|null, "contact_details": {...}, "representatives": [...]}` | `200`, new current response |
| `POST` | `/api/v1/review/emails/{email_id}/match` | `{"organization_id": str}` | `200`, email detail |
| `POST` | `/api/v1/review/emails/{email_id}/resolve` | `{"outcome": "NO_CHANGE"}` or `{"outcome": "APPLIED", "manual_version_id": int}` | `200`, email detail |

### 10.1 Protection of write routes (revised P7-5)

Layered, applied to every `POST` under `/api/v1/review/`:
1. **Loopback binding** (`127.0.0.1`) — unchanged.
2. **`TrustedHostMiddleware`** (`127.0.0.1`, `localhost`) — unchanged; blocks DNS rebinding.
3. **Origin validation:** if the request has an `Origin` header, it must be `http://127.0.0.1:<port>` or `http://localhost:<port>` of the Streamlit app (configured, default `8501`); otherwise `403 ORIGIN_NOT_ALLOWED`. Browsers always send `Origin` on cross-site `POST`, so a request from another website is refused.
4. **Required custom header** `X-Event-Agent-Request: 1`. A cross-site page cannot add a custom header without a CORS preflight, and the preflight fails because…
5. **CORS stays disabled**: no `CORSMiddleware`, so no cross-origin access is ever granted.
6. **JSON-only body** (`application/json`); other content types → `415`/`422`.

The Streamlit client (`app/ui/api_client.py`) calls the API server-to-server and sets the custom header; it sends no `Origin`. Tests cover: foreign `Origin` → 403, missing custom header → 403, wrong `Host` → 400, form/`text/plain` body refused, valid request → 200.

### 10.2 Errors

Existing format `{"detail": {"code", "message"}}`, Azerbaijani messages:

| HTTP | Code | When |
|---|---|---|
| 403 | `ORIGIN_NOT_ALLOWED` / `MISSING_REQUEST_HEADER` | §10.1 checks fail |
| 404 | `ORGANIZATION_NOT_FOUND` / `RESPONSE_NOT_FOUND` / `EMAIL_NOT_FOUND` / `VERSION_NOT_FOUND` | unknown ID |
| 409 | `STALE_VERSION` | expected/manual version is not the current version |
| 409 | `ALREADY_MATCHED` / `ALREADY_RESOLVED` / `NOT_IN_REVIEW` / `DUPLICATE_EMAIL` | email state does not allow the action |
| 422 | `INVALID_DECISION` | approve on `NEEDS_REVIEW`; invalid fields; `APPLIED` link conditions (§4.4) not met |

Responses never include raw AI output, technical errors or email bodies (except the existing email detail endpoint).

## 11. Dashboard read side (P7.2–P7.5)

- **Search and filters** (#36): responses by org name/ID, status, Type A (non-empty version reasons); emails by sender, subject, provider ID, processing state, matched/unmatched, review reason. Parameterized SQL; deterministic order; no bodies in lists.
- **Organizations without a response** (#37): display label **"Cavab gözlənilir"** for "no response row" — **not a new status**; the four statuses are unchanged.
- **CSV export** (#37): `GET /api/v1/responses/export.csv`, one row per invited organization (including "Cavab gözlənilir"), UTF-8 with BOM.
  - **Formula-injection protection:** for each text cell, find the **first meaningful character** after skipping leading whitespace and control characters (Unicode categories `Zs`, `Cc`, `Cf`, including tab, CR, LF, NUL, zero-width space). If that character is `=`, `+`, `-` or `@`, **or** the cell starts with a tab or carriage return, prefix the cell with `'`. Other values unchanged. Tests include `"=1+1"`, `"  =1+1"`, `"\t=cmd"`, `"​@x"`, `"-5"`, and a normal Azerbaijani name.
- The UI keeps using `app/ui/api_client.py` only, `plain_text()` / `st.text` for email text, and Azerbaijani labels (new: "Təsdiqlə", "Düzəliş et", "Təşkilata bağla", "Baxıldı — dəyişiklik yoxdur", "Tətbiq edildi", "Cavab gözlənilir", "Əl ilə düzəliş").

## 12. Out of scope

Creating organizations from email content; editing or deleting versions, emails, logs or resolution links; re-running the AI instead of a human decision; sending emails or any external action; changing the local-only boundary; authentication.

## 13. Decisions

| # | Decision | Status |
|---|---|---|
| P7-1 | Manual exits from `NEEDS_REVIEW`: `→ NO_CHANGE`; `→ APPLIED` only with an explicit, validated email ↔ manual-version link (§4.4); reviewer-only guard flag (§5) | **revised — for approval** |
| P7-2 | Reuse existing audit/log codes; no new log codes | approved |
| P7-3 | Ordering watermark = latest AI source email's provider `received_at` | approved |
| P7-4 | No reviewer identity or note in the unauthenticated MVP | approved |
| P7-5 | Write protection: loopback + TrustedHost + **Origin validation + required custom header**, CORS disabled, JSON-only (§10.1) | **revised — for approval** |
| P7-6 | Approve: judgment reasons cleared, data-derived recomputed | intent approved |
| P7-7 | "Cavab gözlənilir" display label + CSV export with formula protection (§11) | intent approved; formula rule **revised** |
| P7-8 | **Schema v2:** one append-only `manual_resolutions` table for the `APPLIED` link (§7.2) | **new — for approval** |
| P7-9 | Type A defined by non-empty current-version reasons, not by the aggregated flag (§3) | **revised — for approval** |

## 14. Implementation mapping (after the dependencies in the header are met)

| Issue | Work | Main files | Tests |
|---|---|---|---|
| #36 P7.2 | search/filter params; Type A filter | `app/api/routes/processing.py`, `app/agent/review.py`, read helpers in `app/db.py` | `tests/test_api_filters.py` |
| #37 P7.3 | dashboard, org table, "Cavab gözlənilir", CSV export | `app/ui/pages/home.py`, `organizations.py`, export route | AppTest + API + CSV-injection tests |
| #38 P7.4 | email inbox + detail | `app/ui/pages/processing.py` | AppTest |
| #39 P7.5 | review queue (Types A/B/C, reason origin) | `app/ui/pages/review_queue.py` | AppTest |
| #40 P7.6 | service, write API, guard change, schema v2, watermark fix, write protection | `app/agent/manual_review.py`, `app/agent/states.py`, `app/agent/pipeline.py`, `app/db.py`, `app/api/routes/review_actions.py`, schemas | unit + FastAPI + migration + Origin/CSRF tests |
| #41 P7.7 | action forms, confirm step, refresh | `app/ui/pages/review_queue.py`, `app/ui/api_client.py` | AppTest |
| #42 P7.8 | end-to-end and acceptance report | `tests/test_phase7_e2e.py`, docs | full suite + report |

## 15. P7.1 acceptance checklist

- [ ] Approve, correct, manual-match and resolve are unambiguous, including the exact `APPLIED` link (§4).
- [ ] Review item types do not double-count reasons (§3).
- [ ] State transitions and reason resolution are tabled (§5, §6).
- [ ] Audit, schema addition, atomicity, stale and repeat-submission behaviour defined (§7, §9).
- [ ] Local-only API contract with layered write protection (§10).
- [ ] CSV formula-injection rule covers leading whitespace/control characters (§11).
- [ ] Dependencies (#59 → #60 → Phase 6 acceptance) stated correctly (header).
- [ ] Open decisions listed for Project Lead approval (§13).
