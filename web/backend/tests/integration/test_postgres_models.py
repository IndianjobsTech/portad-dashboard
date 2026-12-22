import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from portad_backend.config.settings import settings
from portad_backend.database import (
    create_database_engine,
    reset_database_state,
)
from portad_backend.models import User, Workspace, WorkspaceMembership

TEST_DATABASE_URL = os.getenv("PORTAD_TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="PORTAD_TEST_DATABASE_URL is not set",
)


def make_alembic_config() -> Config:
    backend_dir = Path(__file__).resolve().parents[2]
    config = Config(str(backend_dir / "alembic.ini"))
    config.set_main_option("script_location", str(backend_dir / "alembic"))
    return config


@pytest.fixture(scope="session")
def pg_engine():
    assert TEST_DATABASE_URL is not None
    original_database_url = settings.database_url
    settings.database_url = TEST_DATABASE_URL
    reset_database_state()

    engine = create_database_engine(TEST_DATABASE_URL)
    with engine.begin() as connection:
        connection.execute(
            text(
                "DROP TABLE IF EXISTS jobs, workspace_memberships, workspaces, "
                "users, alembic_version CASCADE"
            )
        )

    command.upgrade(make_alembic_config(), "head")

    yield engine

    engine.dispose()
    settings.database_url = original_database_url
    reset_database_state()


@pytest.fixture
def pg_session(pg_engine):
    with pg_engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE TABLE jobs, workspace_memberships, workspaces, users CASCADE"
            )
        )

    session_factory = sessionmaker(bind=pg_engine, expire_on_commit=False)
    session = session_factory()

    yield session

    session.close()


def make_user(session: Session, firebase_uid: str = "firebase-user-1") -> User:
    user = User(
        firebase_uid=firebase_uid,
        email=f"{firebase_uid}@example.com",
        display_name="Test User",
    )
    session.add(user)
    session.commit()
    return user


def make_workspace(
    session: Session,
    owner: User,
    slug: str,
    workspace_type: str = "organization",
) -> Workspace:
    workspace = Workspace(
        name=f"{slug} workspace",
        slug=slug,
        workspace_type=workspace_type,
        owner_user_id=owner.id,
    )
    session.add(workspace)
    session.commit()
    return workspace


def test_alembic_upgrade_creates_schema_and_matches_metadata(pg_engine):
    tables = set(inspect(pg_engine).get_table_names())
    assert {
        "alembic_version",
        "users",
        "workspaces",
        "workspace_memberships",
        "jobs",
    } <= tables

    with pg_engine.connect() as connection:
        index_defs = dict(
            connection.execute(
                text(
                    "SELECT indexname, indexdef FROM pg_indexes "
                    "WHERE tablename = 'workspaces'"
                )
            ).all()
        )

    assert "uq_workspaces_active_slug" in index_defs
    assert "WHERE (deleted_at IS NULL)" in index_defs["uq_workspaces_active_slug"]
    assert "uq_workspaces_active_personal_owner" in index_defs
    assert "workspace_type" in index_defs["uq_workspaces_active_personal_owner"]

    command.check(make_alembic_config())


def test_duplicate_firebase_uid_is_rejected(pg_session):
    make_user(pg_session, "duplicate-uid")
    pg_session.add(User(firebase_uid="duplicate-uid", email="other@example.com"))

    with pytest.raises(IntegrityError):
        pg_session.commit()
    pg_session.rollback()


def test_duplicate_membership_is_rejected(pg_session):
    user = make_user(pg_session)
    workspace = make_workspace(pg_session, user, "acme")
    pg_session.add(
        WorkspaceMembership(
            workspace_id=workspace.id,
            user_id=user.id,
            role="owner",
        )
    )
    pg_session.commit()

    pg_session.add(
        WorkspaceMembership(
            workspace_id=workspace.id,
            user_id=user.id,
            role="member",
        )
    )

    with pytest.raises(IntegrityError):
        pg_session.commit()
    pg_session.rollback()


def test_only_one_active_personal_workspace_per_user(pg_session):
    user = make_user(pg_session)
    first = make_workspace(pg_session, user, "personal-one", "personal")
    pg_session.add(
        Workspace(
            name="Second personal",
            slug="personal-two",
            workspace_type="personal",
            owner_user_id=user.id,
        )
    )

    with pytest.raises(IntegrityError):
        pg_session.commit()
    pg_session.rollback()

    first.deleted_at = datetime.now(UTC)
    pg_session.commit()

    replacement = Workspace(
        name="Replacement personal",
        slug="personal-three",
        workspace_type="personal",
        owner_user_id=user.id,
    )
    pg_session.add(replacement)
    pg_session.commit()

    assert replacement.id is not None


def test_multiple_organization_workspaces_and_roles(pg_session):
    owner = make_user(pg_session, "owner-uid")
    member = make_user(pg_session, "member-uid")
    first = make_workspace(pg_session, owner, "org-one")
    second = make_workspace(pg_session, owner, "org-two")
    pg_session.add_all(
        [
            WorkspaceMembership(
                workspace_id=first.id,
                user_id=member.id,
                role="admin",
            ),
            WorkspaceMembership(
                workspace_id=second.id,
                user_id=member.id,
                role="viewer",
            ),
        ]
    )
    pg_session.commit()

    roles = pg_session.execute(
        text(
            "SELECT role FROM workspace_memberships "
            "WHERE user_id = :user_id ORDER BY role"
        ),
        {"user_id": member.id},
    ).scalars()
    assert list(roles) == ["admin", "viewer"]


def test_invalid_workspace_type_and_role_are_rejected(pg_session):
    user = make_user(pg_session)
    pg_session.add(
        Workspace(
            name="Bad workspace",
            slug="bad-workspace",
            workspace_type="team",
            owner_user_id=user.id,
        )
    )

    with pytest.raises(IntegrityError):
        pg_session.commit()
    pg_session.rollback()

    workspace = make_workspace(pg_session, user, "valid-org")
    pg_session.add(
        WorkspaceMembership(
            workspace_id=workspace.id,
            user_id=user.id,
            role="superadmin",
        )
    )

    with pytest.raises(IntegrityError):
        pg_session.commit()
    pg_session.rollback()


def test_foreign_keys_and_delete_behavior(pg_session):
    user = make_user(pg_session)
    workspace = make_workspace(pg_session, user, "acme")
    membership = WorkspaceMembership(
        workspace_id=workspace.id,
        user_id=user.id,
        role="owner",
    )
    pg_session.add(membership)
    pg_session.commit()

    pg_session.add(
        WorkspaceMembership(
            workspace_id=workspace.id,
            user_id=uuid.UUID("00000000-0000-0000-0000-000000000000"),
            role="member",
        )
    )
    with pytest.raises(IntegrityError):
        pg_session.commit()
    pg_session.rollback()

    with pytest.raises(IntegrityError):
        pg_session.execute(
            text("DELETE FROM users WHERE id = :user_id"),
            {"user_id": user.id},
        )
    pg_session.rollback()

    pg_session.execute(
        text("DELETE FROM workspaces WHERE id = :workspace_id"),
        {"workspace_id": workspace.id},
    )
    pg_session.commit()
    remaining = pg_session.execute(
        text("SELECT COUNT(*) FROM workspace_memberships")
    ).scalar_one()
    assert remaining == 0


def test_alembic_upgrade_and_downgrade_on_empty_database(monkeypatch):
    assert TEST_DATABASE_URL is not None
    base_url = make_url(TEST_DATABASE_URL)
    temp_database = f"portad_migration_test_{uuid.uuid4().hex[:8]}"
    maintenance_url = base_url.set(
        drivername="postgresql",
        database="postgres",
    ).render_as_string(hide_password=False)
    temp_url = base_url.set(
        drivername="postgresql+psycopg",
        database=temp_database,
    ).render_as_string(hide_password=False)

    with psycopg.connect(maintenance_url, autocommit=True) as connection:
        connection.execute(f'CREATE DATABASE "{temp_database}"')

    try:
        monkeypatch.setattr(settings, "database_url", temp_url)
        reset_database_state()
        config = make_alembic_config()

        command.upgrade(config, "head")
        engine = create_database_engine(temp_url)
        tables = set(inspect(engine).get_table_names())
        assert {"users", "workspaces", "workspace_memberships", "jobs"} <= tables

        command.downgrade(config, "base")
        tables_after = set(inspect(engine).get_table_names())
        assert "users" not in tables_after
        assert "workspaces" not in tables_after
        assert "workspace_memberships" not in tables_after
        assert "jobs" not in tables_after
        engine.dispose()
        reset_database_state()
    finally:
        with psycopg.connect(maintenance_url, autocommit=True) as connection:
            connection.execute(
                f'DROP DATABASE IF EXISTS "{temp_database}" WITH (FORCE)'
            )
        reset_database_state()
