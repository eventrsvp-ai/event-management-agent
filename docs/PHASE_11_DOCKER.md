# Phase 11 — Docker and operator documentation (proposal)

References #33. Local-only packaging, not public production deployment.
The Docker target, authentication/exposure policy and phase numbering must
be approved by the Project Lead before merge. Phase 7–10 must be accepted
and container build repeated on the final integrated code.

## Start on a developer computer

Requirements: Docker Engine/Desktop with Compose v2 (supports up --wait).
Run from the repository root:

```sh
docker compose config --quiet
docker compose up --build -d
docker compose exec event-agent python -m app.bootstrap
```

Open http://127.0.0.1:8501. The bootstrap command is explicitly for the
synthetic demo only, never a real event DB. API listens on loopback inside
the container; only UI port 8501 is published on host loopback. API and UI
run as a non-root user, without additional Linux capabilities. Health
checks verify service availability, not model/Gmail authentication. The
named volume retains SQLite data after ordinary shutdown/restart.

```sh
docker compose ps
docker compose logs --tail=100 event-agent
docker compose down
```

Do not use down --volumes on valuable data. Do not publish the container
on a public server or bind its ports to all host interfaces. No approved
production identity/access policy exists yet.

## Credentials and real integrations

The default Compose file deliberately does not load .env or credential
files and does not run any live integration. After project approval, use
an ignored local Compose override named compose.override.yaml with an explicitly scoped env_file
and read-only mounts of protected credential files readable by UID 10001.
Do not pass keys as image build arguments, embed them in the Dockerfile,
commit the override or paste docker inspect/config output containing secrets.
Use an approved secret manager in a future deployment. Credentials, SQLite
files, expected_results.json and Git metadata are excluded from build context.

Backup/restore: use the approved Phase 10 backup tool after integration,
store protected backup outside the application data volume, verify restore
to a new file, and stop services before switching to that file. Do not
copy an active SQLite database without its WAL.

## Smoke test (disposable synthetic project)

Run `bash docker/smoke.sh` on a machine with Docker; host port 8501 must be
free. The script explicitly selects compose.yaml (ignoring local overrides) and uses a distinct Compose project, builds the image, checks
both services, bootstraps only synthetic organizations, verifies no
credentials/oracle, checks persistence, and removes only its own test
volume. Never replace the project name with a real deployment.

Troubleshooting: verify Docker is running, port 8501 is free, build can
download pinned requirements, and named volume is writable by the
container user. If health fails inspect local logs, redact them before
sharing. If OpenAI is not configured the dashboard may work but new
AI analysis cannot be verified. Do not bypass missing keys with fake
production responses.

## Acceptance record

Static offline tests cover the packaging contract. Actual clean Docker
build, service startup, restart persistence and live credentials must be
verified; no successful Docker run is claimed until evidence exists.
No new runtime dependency, schema change or public deployment in this PR.
