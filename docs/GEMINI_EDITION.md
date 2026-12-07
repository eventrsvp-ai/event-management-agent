# EventRSVP AI — Gemini Edition

This is the Verified Edition with Gemini-specific local defaults and a dedicated setup command. All existing UI, database and workflows remain unchanged.

## Windows startup
1. Extract the archive into a separate directory.
2. Get your API key from https://aistudio.google.com/apikey. Use an approved account and never share the key.
3. Run `Setup-Gemini.cmd`, press Enter to accept `gemini-3.1-flash-lite` or type an available Gemini model ID. Paste your key at the hidden prompt and press Enter. The setup saves it only to the local ignored `.env` without sending it anywhere.
4. Run `Start-EventRSVP.cmd` and visit http://127.0.0.1:8501/.
5. In Settings (`Tənzimləmələr`), check AI connectivity and run the live accuracy check (`Dəqiqliyi ölç`). The evaluation may incur API charges and is subject to quotas. Use the Demo inbox for synthetic mail. Google Sheets and Gmail OAuth require separate credentials.

The `OPENAI_*` names are retained for compatibility with the application's configuration interface. The native Gemini transport uses Google's generateContent endpoint and x-goog-api-key header, not the OpenAI client. If the model is unavailable to your account, rerun setup and use an enabled Gemini model. Official reference: https://ai.google.dev/gemini-api/docs/openai and https://aistudio.google.com/docs/models/gemini-3.1-flash-lite.

## Verification
12 selected configuration/setup tests passed; 2 tests deselected. These use synthetic values, not live credentials. The existing Verified Edition audit remains in `VERIFIED_EDITION.md`; its tests were not all rerun. The Gemini connection, live accuracy, Gmail, Sheets and complete WCAG audit are not verified by this revision. No key is bundled. No GitHub changes were made.
