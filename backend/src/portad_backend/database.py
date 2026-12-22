from collections.abc import Generator
from typing import Any

from sqlalchemy import MetaData, create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from portad_backend.config.settings import settings

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class DatabaseConfigurationError(RuntimeError):
    """Raised when database settings are missing or invalid."""


class DatabaseUnavailableError(RuntimeError):
    """Raised when the configured database cannot be reached."""


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def create_database_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine from an explicit URL or backend settings."""
    url = database_url if database_url is not None else settings.database_url

    if url is None or not url.strip():
        raise DatabaseConfigurationError(
            "Database is not configured. Set PORTAD_DATABASE_URL to a "
            "PostgreSQL connection URL."
        )

    try:
        parsed_url = make_url(url.strip())
    except ArgumentError as exc:
        raise DatabaseConfigurationError(
            "PORTAD_DATABASE_URL is not a valid database URL."
        ) from exc

    if parsed_url.drivername in {"postgres", "postgresql"}:
        parsed_url = parsed_url.set(drivername="postgresql+psycopg")

    options: dict[str, Any] = {
        "pool_pre_ping": True,
        "pool_recycle": 1800,
    }

    if parsed_url.get_backend_name() != "sqlite":
        options["pool_size"] = settings.database_pool_size
        options["max_overflow"] = settings.database_max_overflow

    return create_engine(parsed_url, **options)


def get_engine() -> Engine:
    """Return the shared database engine, creating it on first use."""
    global _engine
    if _engine is None:
        _engine = create_database_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the shared session factory, creating it on first use."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            expire_on_commit=False,
        )
    return _session_factory


def get_db() -> Generator[Session]:
    """Yield a database session and always close it after the request."""
    session = get_session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_connection() -> None:
    """Run a lightweight query to confirm the database is reachable."""
    try:
        engine = get_engine()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except DatabaseConfigurationError:
        raise
    except SQLAlchemyError as exc:
        raise DatabaseUnavailableError(
            "Database connection failed. Check PORTAD_DATABASE_URL and "
            "database availability."
        ) from exc


def reset_database_state() -> None:
    """Dispose the shared engine and clear cached database state."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
