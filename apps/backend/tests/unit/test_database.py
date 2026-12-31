import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from portad_backend.config.settings import settings
from portad_backend.database import (
    DatabaseConfigurationError,
    DatabaseUnavailableError,
    check_database_connection,
    create_database_engine,
    get_db,
    get_engine,
    reset_database_state,
)
from portad_backend.errors.handlers import register_exception_handlers
from portad_backend.middleware.request_id import RequestIDMiddleware


@pytest.fixture(autouse=True)
def clean_database_state(monkeypatch):
    monkeypatch.setattr(settings, "database_url", None)
    reset_database_state()
    yield
    reset_database_state()


def test_missing_database_url_gives_actionable_error():
    with pytest.raises(DatabaseConfigurationError, match="PORTAD_DATABASE_URL"):
        create_database_engine()


def test_blank_database_url_is_rejected():
    with pytest.raises(DatabaseConfigurationError, match="PORTAD_DATABASE_URL"):
        create_database_engine("   ")


def test_invalid_database_url_is_rejected():
    with pytest.raises(DatabaseConfigurationError, match="not a valid"):
        create_database_engine("not a valid url")


def test_postgres_urls_use_psycopg_driver():
    for url in (
        "postgres://user:pass@localhost:5432/portad",
        "postgresql://user:pass@localhost:5432/portad",
        "postgresql+psycopg://user:pass@localhost:5432/portad",
    ):
        engine = create_database_engine(url)
        assert engine.url.drivername == "postgresql+psycopg"
        engine.dispose()


def test_engine_connects_and_runs_query(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    engine = create_database_engine(database_url)

    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1")).scalar_one()

    engine.dispose()

    assert result == 1


def test_get_db_rolls_back_and_closes_on_error(monkeypatch, tmp_path):
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setattr(settings, "database_url", database_url)
    reset_database_state()

    engine = get_engine()
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE items (id INTEGER PRIMARY KEY)"))

    generator = get_db()
    session = next(generator)
    session.execute(text("INSERT INTO items (id) VALUES (1)"))

    with pytest.raises(RuntimeError, match="boom"):
        generator.throw(RuntimeError("boom"))

    with engine.connect() as connection:
        count = connection.execute(text("SELECT COUNT(*) FROM items")).scalar_one()

    assert count == 0
    assert not session.in_transaction()


def test_check_database_connection_wraps_connection_failure(monkeypatch, tmp_path):
    missing_parent = tmp_path / "missing" / "test.db"
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{missing_parent}")
    reset_database_state()

    with pytest.raises(DatabaseUnavailableError, match="Database connection failed"):
        check_database_connection()


def test_check_database_connection_requires_configuration():
    with pytest.raises(DatabaseConfigurationError, match="PORTAD_DATABASE_URL"):
        check_database_connection()


def test_database_errors_use_standard_envelope():
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)
    register_exception_handlers(app)

    @app.get("/db-not-configured")
    async def db_not_configured():
        raise DatabaseConfigurationError("missing")

    @app.get("/db-unavailable")
    async def db_unavailable():
        raise DatabaseUnavailableError("down")

    @app.get("/db-error")
    async def db_error():
        raise SQLAlchemyError("query failed")

    client = TestClient(app)

    response = client.get(
        "/db-not-configured",
        headers={"X-Request-ID": "porta-db-config-test"},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_NOT_CONFIGURED"
    assert response.json()["error"]["request_id"] == "porta-db-config-test"

    response = client.get(
        "/db-unavailable",
        headers={"X-Request-ID": "porta-db-down-test"},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"

    response = client.get(
        "/db-error",
        headers={"X-Request-ID": "porta-db-error-test"},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert response.json()["error"]["request_id"] == "porta-db-error-test"
