# Gemini resilience update

- Configured primary: gemini-3.5-flash-lite. Alternate: gemini-3.1-flash-lite.
- 500/502/503/504: bounded retries (two requests per model), backoff with jitter.
- 404: alternate documented Flash-Lite model. Authentication and quota errors stop immediately.
- Native structured JSON requests no longer set candidateCount (unsupported on Gemini 3).
- Connection check and evaluation report the actual model. Evaluation now uses native Gemini without an OpenAI client. Token/cost metrics remain unknown for native calls.
- Existing local .env retained, including private key; never share or commit this archive. Rotate exposed credentials and use Setup-Gemini.cmd to replace them.
- Live check in the build environment returned a network ConnectError; no successful real API call or live accuracy is claimed. Provider outages, account access, and quota are external dependencies.
- Regression tests use mock HTTP responses, including transient 503, fallback success, all-model failure, and non-retried authentication errors.
- Additional older Phase 8 SDK tests cannot fully run here: missing openai/httpx2 libraries.
- Reference: https://ai.google.dev/gemini-api/docs/troubleshooting
