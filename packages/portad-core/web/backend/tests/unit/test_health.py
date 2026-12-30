from fastapi.testclient import TestClient

from portad_backend.database import (
    DatabaseConfigurationError,
    DatabaseUnavailableError,
)
from portad_backend.health import ReadinessError
from portad_backend.main import app

client = TestClient(app)


def patch_ready_checks(monkeypatch):
    monkeypatch.setattr(
        "portad_backend.main.check_database_connection",
        lambda: None,
    )
    monkeypatch.setattr(
        "portad_backend.main.check_firebase_configuration",
        lambda: None,
    )
    monkeypatch.setattr(
        "portad_backend.main.check_core_api",
        lambda: None,
    )


def test_health_endpoint():
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "portad-backend",
        "version": "0.1.0",
    }


def test_readiness_endpoint_checks_all_dependencies(monkeypatch):
    patch_ready_checks(monkeypatch)

    response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "service": "portad-backend",
        "checks": {
            "database": "ok",
            "firebase": "ok",
            "core_api": "ok",
        },
    }


def test_readiness_returns_503_when_database_is_not_configured(monkeypatch):
    patch_ready_checks(monkeypatch)

    def fail() -> None:
        raise DatabaseConfigurationError("missing database URL")

    monkeypatch.setattr("portad_backend.main.check_database_connection", fail)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_NOT_CONFIGURED"


def test_readiness_returns_503_when_database_is_unavailable(monkeypatch):
    patch_ready_checks(monkeypatch)

    def fail() -> None:
        raise DatabaseUnavailableError("database is down")

    monkeypatch.setattr("portad_backend.main.check_database_connection", fail)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"


def test_readiness_returns_503_when_firebase_is_unavailable(monkeypatch):
    patch_ready_checks(monkeypatch)

    def fail() -> None:
        raise ReadinessError(
            "FIREBASE_UNAVAILABLE",
            "Firebase authentication service is unavailable",
        )

    monkeypatch.setattr("portad_backend.main.check_firebase_configuration", fail)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "FIREBASE_UNAVAILABLE"


def test_readiness_returns_503_when_core_api_is_unavailable(monkeypatch):
    patch_ready_checks(monkeypatch)

    def fail() -> None:
        raise ReadinessError(
            "CORE_API_UNAVAILABLE",
            "PortaD Core API is unavailable",
        )

    monkeypatch.setattr("portad_backend.main.check_core_api", fail)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "CORE_API_UNAVAILABLE"
