# Instructions for AI coding assistants

## Configuration and project resources

- Before asking the Project Lead for an identifier, shared integration setting,
  or other configuration value, inspect `docs/PROJECT_RESOURCES.md` first.
  Treat it as the source of truth for shared non-sensitive project identifiers
  and record which required values are still marked pending.
- Inspect `app/config.py` and `.env.example` when changing or diagnosing
  configuration. Keep `.env.example` synchronized with every variable read by
  the application configuration module. Do not add a configuration framework
  without a concrete need.
- Distinguish shared project identifiers (recorded in the resource registry)
  from machine-specific values (kept in each developer's ignored `.env`). Copy
  supplied shared IDs into local `.env` only as needed; never invent them.
- Never ask for, print, paste into chat, commit, or copy into source code a
  Service Account JSON, OpenAI API key, password, access token, or other secret.
  Ask only for non-sensitive configuration needed by the task; when Google
  live verification is needed, ask for the local service-account file path and
  the missing shared resource IDs, never the JSON contents.
- To identify missing settings, report only whether each required value is
  configured. Do not display `.env` contents, secret values, credential file
  contents, or full `Settings` representations. Prefer presence checks that
  print only `set` / `missing` for variable names.
- Keep credential files in protected machine-local storage and their paths in
  each developer's ignored `.env`. Never commit those files or their paths as
  real configuration values.
- Google IDs in the registry are shared project configuration, not secrets;
  use placeholders until the Project Lead supplies the actual values. Do not
  claim a live Google integration was verified unless the real check was run.
