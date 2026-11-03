from fastapi.testclient import TestClient

from portad.api import app

client = TestClient(app)


def test_root_reports_service_and_version() -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["service"] == "portad-api"
    assert body["version"]


def test_healthz_ok() -> None:
    resp = client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["version"]


def test_cors_allows_production_origin() -> None:
    resp = client.get("/healthz", headers={"Origin": "https://portad.vishmuka.in"})
    assert resp.headers.get("access-control-allow-origin") == "https://portad.vishmuka.in"


def test_cors_allows_preview_origin() -> None:
    resp = client.get(
        "/healthz",
        headers={"Origin": "https://porta-abc123-indianjobstechs-projects.vercel.app"},
    )
    assert resp.headers.get("access-control-allow-origin") == (
        "https://porta-abc123-indianjobstechs-projects.vercel.app"
    )


def test_cors_rejects_unknown_origin() -> None:
    resp = client.get("/healthz", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in resp.headers


def test_capabilities_returns_registered_providers():
    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200

    data = response.json()
    assert "providers" in data

    providers = {provider["name"]: provider for provider in data["providers"]}

    assert "notion" in providers
    assert "huly" in providers

    assert providers["notion"]["direction"] == "source"
    assert providers["huly"]["direction"] == "target"


def test_capabilities_includes_planned_providers():
    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200

    providers = {provider["name"]: provider for provider in response.json()["providers"]}

    assert providers["trello"]["status"] == "planned"
    assert providers["clickup"]["status"] == "planned"
    assert providers["asana"]["status"] == "planned"
