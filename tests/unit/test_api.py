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
