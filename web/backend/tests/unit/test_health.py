from fastapi.testclient import TestClient

from portad_backend.database import (
    DatabaseConfigurationError,
    DatabaseUnavailableError,
)
from portad_backend.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "portad-backend",
    }


def test_readiness_endpoint(monkeypatch):
    monkeypatch.setattr(
        "portad_backend.main.check_database_connection",
        lambda: None,
    )

    response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "service": "portad-backend",
    }


def test_readiness_returns_503_when_database_is_not_configured(monkeypatch):
    def fail() -> None:
        raise DatabaseConfigurationError("missing database URL")

    monkeypatch.setattr("portad_backend.main.check_database_connection", fail)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_NOT_CONFIGURED"


def test_readiness_returns_503_when_database_is_unavailable(monkeypatch):
    def fail() -> None:
        raise DatabaseUnavailableError("database is down")

    monkeypatch.setattr("portad_backend.main.check_database_connection", fail)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
