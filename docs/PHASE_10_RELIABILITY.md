# Phase 10 — Production hardening & reliability (proposal)

References #32 and Roadmap Phase 10. Technical preparation only; Phase 7–9
acceptance and Project Lead approval remain required. No public deployment,
new database, queue, schema or authentication policy is enabled by this PR.

## Threat and reliability review

| Risk | Current mitigation / proposed gate |
|---|---|
| Public access to unauthenticated API/UI | Retain localhost-only exposure; no public deployment until approved authentication, authorization, TLS, session/CSRF and access logging design |
| Email prompt injection | Existing untrusted-text delimiters, validation and review queue; repeat Phase 8 injection tests |
| Provider outage, rate limit or timeout | Existing bounded SDK retries and safe FAILED state; explicit retry_failed on original rows, no unbounded background replay |
| Google Sheets partial write | Existing fingerprint approval and stable-ID reconciliation; rerun preview after unknown write outcome |
| Gmail pagination or duplicate replay | Phase 9 bounded read-only selection, existing deduplication; rerun combined tests after acceptance |
| Secret or PII leak | Ignored .env/credentials, safe error codes, no raw provider responses in diagnostics; authorize email transfer and retention |
| SQLite corruption or operator error | Consistent online snapshot, integrity and FK checks, non-overwriting restore-copy |
| Lost backup or unauthorized access | Protected local directory, OS access controls and encryption at rest; retention and off-machine backup policy need approval |

Authentication proposal: before remote exposure choose a project-approved
identity provider, require authenticated operator sessions, distinguish
read-only viewer from authorized reviewer/operator, deny by default,
apply authorization to API endpoints, and test unauthorized and cross-role
access. TLS and secret management must be enforced at the deployment
boundary. This is a design proposal, not an implemented authentication
system. Do not publish this application as-is.

## Operator commands (local Python 3.13)

```powershell
python -m app.ops_check
python -m app.backup create --output C:/protected/event-backup.sqlite
python -m app.backup restore-copy --input C:/protected/event-backup.sqlite --output C:/protected/restored.sqlite
```

Use an existing protected directory on a filesystem supporting hard links.
On Windows set directory ACLs explicitly; POSIX file mode is not a Windows
ACL. Never commit or upload backup files; they contain email and PII.
Restore-copy verifies the snapshot and creates a new file only. Stop services
and obtain operator approval before switching DATABASE_PATH to the verified
restored file. Do not overwrite the live database or its WAL files.

Preflight reports configuration presence, not live service connectivity.
Existing Phase 5 recovery remains explicit. No automatic resend or repeated
mutating call is added. A future retry policy must be approved and tested
for duplicate side effects. Record anonymized counts, latency and error
codes; do not collect message bodies, tokens or credentials in monitoring.

## Acceptance

Run full offline suite including failure injection, redaction, backup and
restore. Re-run combined suite on accepted Phase 7–9 code, perform controlled
live checks with local credentials, test operator restore, and obtain
security design and deployment target approval. Real production monitoring,
authentication, deployment and live recovery exercises remain unverified.

### Explicit recovery and local monitoring

Preflight includes aggregate processing state counts only. `python -m app.recover_failed` previews the FAILED count without writing. After inspecting the intended email ID through the local dashboard and obtaining permission to transfer its content to OpenAI, use `python -m app.recover_failed --email-id ID --apply --allow-openai`. This retries only one original FAILED row using the accepted Phase 5 policy; terminal successes are not replayed, missing credentials abort, and no background retry is added. Existing SDK retry behavior remains unchanged. Offline tests inject a timeout and verify successful recovery and duplicate prevention; real provider recovery still requires a controlled live test.
