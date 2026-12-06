"""API foundation: root, health, OpenAPI, Swagger/ReDoc, local-safety choices."""

from fastapi.testclient import TestClient

from app.api.dependencies import get_settings
from app.api.main import app
from tests.conftest import make_settings

FAKE_KEY = "sk-" + "apitest" + "0123456789abcdef"


def test_root_lists_documentation_links(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["docs"] == "/docs"
    assert response.json()["health"] == "/api/v1/health"


def test_health_with_bootstrapped_database(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == {"available": True, "organizations": 7}
    assert body["openai_configured"] is False


def test_health_reports_openai_configured_without_revealing_key(api_db):
    app.dependency_overrides[get_settings] = lambda: make_settings(api_db, key=FAKE_KEY, model="m")
    try:
        response = TestClient(app, base_url="http://127.0.0.1").get("/api/v1/health")
    finally:
        app.dependency_overrides.clear()
    assert response.json()["openai_configured"] is True
    assert FAKE_KEY not in response.text


def test_health_without_database_does_not_create_one(tmp_path):
    missing = tmp_path / "missing" / "none.db"
    app.dependency_overrides[get_settings] = lambda: make_settings(missing)
    try:
        response = TestClient(app, base_url="http://127.0.0.1").get("/api/v1/health")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()["database"] == {"available": False, "organizations": None}
    assert not missing.exists()


def test_openapi_document(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert spec["info"]["title"] == "Tədbir İdarəetmə Agenti API"
    expected = {
        "/api/v1/health": {"get"},
        "/api/v1/organizations": {"get"},
        "/api/v1/organizations/{organization_id}": {"get"},
        "/api/v1/demo/emails": {"get"},
        "/api/v1/demo/emails/{provider_message_id}": {"get"},
        "/api/v1/analyze": {"post"},
        "/api/v1/responses": {"get"},
        "/api/v1/responses/export.csv": {"get"},
        "/api/v1/responses/{organization_id}": {"get"},
        "/api/v1/emails": {"get"},
        "/api/v1/emails/{email_id}": {"get"},
        "/api/v1/review-queue": {"get"},
        "/api/v1/review/responses/{organization_id}/approve": {"post"},
        "/api/v1/review/responses/{organization_id}/correct": {"post"},
        "/api/v1/review/emails/{email_id}/match": {"post"},
        "/api/v1/review/emails/{email_id}/resolve": {"post"},
        "/api/v1/actions/import-organizations": {"post"},
        "/api/v1/actions/process-demo-inbox": {"post"},
    }
    assert {path: set(ops) for path, ops in spec["paths"].items()} == expected
    for path, operations in spec["paths"].items():
        for operation in operations.values():
            assert operation["summary"] and operation["description"], path
    analyze = spec["paths"]["/api/v1/analyze"]["post"]
    assert analyze["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "AnalyzeRequest")
    assert "422" in analyze["responses"]
    assert "examples" in spec["components"]["schemas"]["AnalyzeRequest"]
    assert {t["name"] for t in spec["tags"]} == {
        "Sistem", "Təşkilatlar", "Demo e-poçtlar", "Analiz", "Emal nəticələri", "Əl ilə baxış",
        "Əməliyyatlar",
    }


def test_swagger_and_redoc_pages(client):
    for path in ("/docs", "/redoc"):
        response = client.get(path)
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert "openapi.json" in response.text


def test_no_authentication_endpoints_and_no_wildcard_cors():
    paths = " ".join(app.openapi()["paths"]).lower()
    for word in ("login", "signup", "sign-up", "auth", "token", "register"):
        assert word not in paths
    assert not any("CORS" in str(m.cls) for m in app.user_middleware)


def test_untrusted_host_header_is_rejected(client):
    response = client.get("/api/v1/emails/1", headers={"host": "evil.example"})

    assert response.status_code == 400


def test_localhost_host_header_is_allowed(client):
    response = client.get("/api/v1/health", headers={"host": "localhost"})

    assert response.status_code == 200
