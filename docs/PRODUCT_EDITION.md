# Product Edition — landing and workspace

## Changes
- `/` serves the Azerbaijani product landing page, not the API metadata JSON. The standalone API retains its original JSON root.
- `/workspace/` remains the actual application, including the existing six sections and all Professional Edition features.
- New local assets `/site/landing.css`, `/site/landing.js`, `/site/mark.svg`; no external fonts, analytics, CDNs, or marketing trackers.
- Shared visual identity, product preview explicitly labelled sample data, feature deep links, four-step workflow, integration status explanations, FAQ and accessible mobile menu.
- Added home navigation to the workspace. No database migration, API credential, external connection or deployment changes.

## Verification
- 12 targeted pytest tests (9 original API tests plus 3 landing tests): passed.
- Real FastAPI HTTP routes and static assets: passed; temporary SQLite database seeded with 200 invitations.
- Browser reflow: 8 widths (320, 375, 390, 768, 1024, 1366, 1440, 1920), no document horizontal overflow.
- Mobile menu, Escape/focus return, FAQ, CTA hrefs, real API-backed overview and participant route: passed, no JS page errors observed.
- Browser in this environment cannot navigate directly to loopback, so HTML/assets were obtained via real HTTP, then rendered in Chromium; workspace fetches were bridged to the actual server. Direct browser navigation was not tested in this environment. The normal test script supports direct navigation on a local machine.
- 18 selected landing contrast pairs passed; not a full WCAG audit.
- Prior Professional Edition backend remains intact apart from optional root registration; previous QA evidence is historical, not a fresh run of the whole suite.

## Startup
Windows: run `Start-EventRSVP.cmd` and visit `http://127.0.0.1:8501/`. The dashboard is under `/workspace/`.
This is a local MVP without authentication. Gmail integration remains pending; live AI and Google Sheets require valid local configuration and verification.
