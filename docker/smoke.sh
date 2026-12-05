#!/usr/bin/env bash
# Isolated local smoke test; never run against an existing project/volume.
set -euo pipefail
project="event-agent-smoke-$(date +%s)-$$"
export COMPOSE_PROJECT_NAME="$project"
cleanup() { docker compose -f compose.yaml down --volumes --remove-orphans; }
trap cleanup EXIT
docker compose -f compose.yaml config --quiet
docker compose -f compose.yaml up --build --detach --wait --wait-timeout 120
docker compose -f compose.yaml exec -T event-agent python -m app.bootstrap
docker compose -f compose.yaml exec -T event-agent python - <<'PY'
import json, os
from pathlib import Path
from urllib.request import urlopen
assert os.getuid() != 0
assert not Path("data/demo/expected_results.json").exists()
assert not Path(".env").exists()
with urlopen("http://127.0.0.1:8000/api/v1/health", timeout=5) as response:
    health = json.load(response)
assert health["status"] == "ok"
assert health["database"]["available"] is True
assert health["database"]["organizations"] == 7
assert health["openai_configured"] is False
with urlopen("http://127.0.0.1:8501/_stcore/health", timeout=5) as response:
    assert response.status == 200
print("Local API/UI smoke passed; seven synthetic organizations, no API credentials.")
PY
curl --fail --silent http://127.0.0.1:8501/_stcore/health >/dev/null
docker compose -f compose.yaml restart event-agent
docker compose -f compose.yaml up -d --wait --wait-timeout 120
docker compose -f compose.yaml exec -T event-agent python -c 'from app import db; c=db.connect(); assert len(db.list_organizations(c))==7; c.close()'
