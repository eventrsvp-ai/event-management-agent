"""Hosted deployment (Render): public host name accepted, local defaults unchanged."""

import pytest
from fastapi.testclient import TestClient

from app import hosting
from app.api.dependencies import get_settings
from app.api.main import create_app
from tests.conftest import make_settings

PUBLIC = "eventrsvp-ai.onrender.com"
WRITE = {"X-Event-Agent-Request": "1"}
CLEAN_ENV = ("RENDER", "RENDER_EXTERNAL_HOSTNAME", "PUBLIC_HOSTNAMES", "HOST", "PORT")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in CLEAN_ENV:
        monkeypatch.delenv(name, raising=False)


def test_local_defaults_are_unchanged():
    assert hosting.allowed_hosts() == ["127.0.0.1", "localhost"]
    assert hosting.public_origins() == frozenset()
    assert hosting.bind_address() == ("127.0.0.1", 8501)


def test_render_hostname_is_picked_up(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", PUBLIC)
    monkeypatch.setenv("PORT", "10000")
    assert hosting.allowed_hosts() == ["127.0.0.1", "localhost", PUBLIC]
    assert hosting.public_origins() == {f"https://{PUBLIC}"}
    assert hosting.bind_address() == ("0.0.0.0", 10000)


def test_public_hostnames_list_is_validated(monkeypatch):
    monkeypatch.setenv("PUBLIC_HOSTNAMES", " Demo.Example.org , demo.example.org ")
    assert hosting.public_hostnames() == ["demo.example.org"]
    for bad in ("*", "*.onrender.com", "https://x.example.org", "x.example.org:8080", "localhost/x"):
        monkeypatch.setenv("PUBLIC_HOSTNAMES", bad)
        with pytest.raises(ValueError):
            hosting.public_hostnames()


def test_explicit_host_and_bad_port(monkeypatch):
    monkeypatch.setenv("HOST", "127.0.0.1")
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", PUBLIC)
    assert hosting.bind_address() == ("127.0.0.1", 8501)
    monkeypatch.setenv("PORT", "70000")
    with pytest.raises(ValueError):
        hosting.bind_address()


def _client(api_db, base_url):
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: make_settings(api_db)
    return TestClient(app, base_url=base_url)


def test_public_host_is_rejected_without_configuration(api_db):
    response = _client(api_db, f"https://{PUBLIC}").get("/api/v1/health")
    assert response.status_code == 400


def test_public_host_and_same_origin_writes_work_on_render(api_db, monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", PUBLIC)
    client = _client(api_db, f"https://{PUBLIC}")
    assert client.get("/api/v1/health").status_code == 200

    body = {"retry_failed": False}
    same_origin = client.post("/api/v1/actions/process-demo-inbox", json=body,
                              headers={**WRITE, "Origin": f"https://{PUBLIC}"})
    assert same_origin.status_code != 403

    foreign = client.post("/api/v1/actions/process-demo-inbox", json=body,
                          headers={**WRITE, "Origin": "https://evil.example"})
    assert foreign.status_code == 403
    plain_http = client.post("/api/v1/actions/process-demo-inbox", json=body,
                             headers={**WRITE, "Origin": f"http://{PUBLIC}"})
    assert plain_http.status_code == 403
    no_header = client.post("/api/v1/actions/process-demo-inbox", json=body,
                            headers={"Origin": f"https://{PUBLIC}"})
    assert no_header.status_code == 403
