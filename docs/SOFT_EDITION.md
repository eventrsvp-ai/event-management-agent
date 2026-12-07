# Soft Edition — design refinement

## Scope
- Restrained lavender, warm neutral, sage, rose and peach accents; no playful illustrations or extra product features.
- Shared rounded outline icons for branding, navigation, metrics and integrations. Light sidebar, soft hero, semantic status colors, rounded cards and responsive layout.
- Existing local FastAPI/SQLite, CSV, demo inbox, review and reporting behavior retained. No schema changes or external deployment.

## Verification (this edition)
- Landing: 8 viewport widths; mobile menu, Escape/focus, FAQ, workspace and participant links passed.
- Workspace: 48 page/viewport combinations; real API-backed mobile menu, search, pagination, CSV preview/import, inbox details, missing AI warning passed.
- Real temporary SQLite and FastAPI: 200 seeded organizations, duplicate prevention, preview, import, CSV export, write origin protection and missing configuration response checks passed.
- 25 landing and 23 workspace selected static contrast pairs passed (see contrast reports). This is not full WCAG certification.
- No JavaScript page errors observed in these smoke tests.
- Browser network is restricted in the test environment; real API fetches used the existing HTTP bridge. Full backend suite and live external integrations were not rerun.

## Startup
Extract to a separate folder, run Start-EventRSVP.cmd, open http://127.0.0.1:8501/. Local Python 3.13 required. Existing .env is not overwritten. Live AI and Google Sheets need local credentials. Gmail remains pending. Do not expose the local MVP publicly without authentication and security review.
