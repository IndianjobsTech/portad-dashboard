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
