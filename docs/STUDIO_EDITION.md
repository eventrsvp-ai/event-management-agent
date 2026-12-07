# EventRSVP AI — Studio Edition

Local product refinement based on the Soft Edition and the supplied 4SİM × Holberton School Azerbaijan EventRSVP AI task brief. The original Streamlit application, API, SQLite schema and immutable response history are retained.

## Changes
- Warm editorial landing page, restrained sage/cream palette, human-oriented Azerbaijani copy, consistent line icons and accessible action states.
- Workspace refresh: real database metrics, status donut with text legend, calm visual hierarchy; existing participant search, date/status filters, CSV, inbox, review, reports and settings retained.
- Workspace CSV preview and import now accept optional domain and invitation thread ID (including omitted columns). Domain is derived from the email when missing. To preserve schema v2, absent threads are stored as deterministic reserved local identifiers, not provider IDs; they cannot establish a thread match. The UI displays them as unspecified. The original strict importer/API remains unchanged. If a real thread ID later becomes available, changing an existing organization is not supported by the immutable v2 importer and requires a reviewed update/migration design.

## MVP traceability
| Requirement | Implementation / verification | Limitation |
|---|---|---|
| 1. 200 synthetic invitations, CSV, initial pending status | Seeded 200 organizations; real dry-run, import, idempotence, optional fields verified. Pending is derived from the durable organization and absence of a response. | Separate persisted WAITING status and true nullable thread schema require Project Lead review; no schema change applied. |
| 2. Read and associate responses | Demo inbox and processing pipeline, sender/thread/domain matching, quoted reply handling; fixture tests. | Demo alternative satisfies source choice; Gmail PR #66 not merged in the baseline. Subject alone does not establish match, by approved security design. |
| 3. AI extraction | Existing analyzer contract, validation and four statuses; processing tests with synthetic analyzer outputs. | Actual provider quality and live calls not verified; valid local AI configuration and SDK required. |
| 4. Update register | Existing SQLite transaction/version/deduplication pipeline and manual review UI. Selected tests cover updates and corrections. | Not a new independent full manual-review browser E2E audit. |
| 5. Dashboard/export | Real register, search over name, status, position, rejection and date, date/status filters, counts, full and filtered CSV. | Live Sheets optional; not verified in this edition. |

## Verification
- 356 selected pytest tests passed, including optional CSV HTTP preview/import, idempotence, reserved thread matching, database, workflow, correction, API and demo cases. Full suite not executed: several modules depend on unavailable Streamlit; SDK/credentials for live external providers also unavailable.
- 8 landing viewport checks + 48 workspace page/viewport checks passed; no JS errors in smoke tests. Browser used HTTP bridge to actual local API due restricted browser networking. Mobile menu, FAQ, navigation, search/pagination, CSV dry-run/import and inbox detail exercised. This does not establish full WCAG 2.2 AA compliance.
- 48 selected static color contrast pairs passed (25 landing, 23 workspace). See contrast reports.
- No external writes, account credentials or GitHub pushes made.

## Run locally
Extract into a new folder, run `Start-EventRSVP.cmd`, visit http://127.0.0.1:8501/ . Python 3.13 required. For real AI, configure the ignored local `.env` with your authorized provider credentials. The default bind address is localhost. Public deployment requires authentication and a security review.
