# EventRSVP AI — Harmony Edition

A low-glare redesign of Final Edition. No backend, migration, email-processing or external integration logic was changed.

- Light and dark modes have independent neutral slate surfaces and muted indigo accents; semantic statuses retain different hues and written labels.
- Theme preference is shared by landing and workspace, with SVG sun/moon controls and reduced-motion support. The landing preview now follows the dark theme as well.
- Dashboard chart legend links to the corresponding participant status filter, including zero-count statuses. This uses existing real data and filter logic.
- Start with `Start-EventRSVP.cmd`; open http://127.0.0.1:8501/. Existing database migrations and setup instructions remain in FINAL_EDITION.md.

## Verification in this revision

- 21 selected pytest tests passed (final edition, matching, CSV and landing).
- Real local FastAPI + temporary SQLite: 200 persisted WAITING statuses, isolated demo, missing-credential and foreign-origin guards passed.
- Playwright/Chromium using local HTTP bridge: 112 light/dark reflow combinations (320–1920 CSS px), onboarding, isolated demo, theme persistence, chart-to-participants drilldown, keyboard menu and no page JS errors.
- 62 selected color pairs pass 4.5:1 text or 3:1 non-text thresholds; see HARMONY_CONTRAST_AUDIT.md. This is not a full WCAG 2.2 AA conformance assessment.
- Full regression suite and live AI, Gmail and Sheets calls were not rerun. External connections still require authorized local credentials. Offline demo is not live AI. No production deployment or GitHub push performed.
