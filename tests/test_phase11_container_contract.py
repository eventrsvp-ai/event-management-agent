"""Static safety checks; actual container smoke is docker/smoke.sh."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_docker_image_does_not_copy_oracle_or_whole_repository():
    text = (ROOT / "Dockerfile").read_text()
    assert "COPY . " not in text
    assert "expected_results.json" not in text
    assert "USER 10001:10001" in text
    assert "data/demo/organizations.csv data/demo/emails.json" in text


def test_compose_is_loopback_only_and_does_not_mount_secrets():
    text = (ROOT / "compose.yaml").read_text()
    assert '"127.0.0.1:8501:8501"' in text
    assert "8000:8000" not in text
    assert "env_file:" not in text
    assert "credentials:" not in text
    assert "event-data:/var/lib/event-agent" in text
    assert "no-new-privileges:true" in text


def test_runtime_api_is_internal_and_ui_has_no_telemetry():
    text = (ROOT / "docker" / "local_runtime.py").read_text()
    assert '"--host", "127.0.0.1"' in text
    assert "--browser.gatherUsageStats=false" in text
    assert "child.terminate()" in text
    assert "child.kill()" in text
