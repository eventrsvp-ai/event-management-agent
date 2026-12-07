# Gemini native API repair

The earlier UI returned a generic 503 for provider failures. The exact original upstream error was not available. This revision routes Gemini requests directly to the Google Gemini Developer API `generateContent`, authenticates with `x-goog-api-key`, requests structured JSON, and applies the original strict local output validation and existing business rules. No simulated result is used in the live analyzer. The legacy Gemini compatible URL is automatically migrated in the analyzer; other providers are unchanged.

## Start and verify (Windows)

1. Stop the old local server with Ctrl+C; extract this private ZIP into a new folder.
2. Run `Start-EventRSVP.cmd` to install dependencies and start the app.
3. Open http://127.0.0.1:8501/workspace/#settings and click AI connection check.
4. Alternatively run `Check-Gemini.cmd` after installing dependencies. This makes one synthetic live request; provider quota may apply.
5. When the connection succeeds, run the accuracy evaluation (10 synthetic emails, isolated database, CSV export). Then run demo inbox processing in the main workspace.
6. If Google reports 401 or API_KEY_INVALID, rotate your previously exposed key in Google AI Studio and enter the new key using `Setup-Gemini.cmd`. If 429, check quota and billing; if 404, choose a model available to the account. Do not share the key or commit this ZIP. If the UI still shows the old provider label, stop the old server and start this folder, then refresh Ctrl+F5.

The configured private `.env` is retained from the user's earlier ZIP, with native settings. It is not a newly issued or validated key. The API key is never printed by the diagnostic command. For Google Sheets and Gmail, separate approved credentials are still required; the AI key cannot grant those permissions. Demo Inbox is allowed by the assignment.

## Verification

81 selected offline automated tests passed, including native HTTP request format, mocked upstream response validation, error code mappings, API error display, setup, SQLite migration, 200-organization import, 10-email test-double workflow and CSV export. JavaScript syntax check passed. No browser layout changes were made. Live Gemini could not be tested because the environment cannot resolve the Google API host. No claim is made about live model accuracy, full regression suite, Gmail or Sheets connections, or full WCAG certification.

References: https://ai.google.dev/gemini-api/docs/structured-output ; https://ai.google.dev/gemini-api/docs/api-key ; https://ai.google.dev/gemini-api/docs/models
