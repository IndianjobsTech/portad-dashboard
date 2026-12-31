import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import event, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from portad_backend.config.settings import settings
from portad_backend.database import (
    Base,
    create_database_engine,
    reset_database_state,
)
from portad_backend.models import User, Workspace, WorkspaceMembership


@pytest.fixture
def db_session(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    engine = create_database_engine(database_url)

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = session_factory()

    yield session

    session.close()
    engine.dispose()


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


def test_user_workspace_and_membership_relationships(db_session):
    user = make_user(db_session)
    workspace = make_workspace(db_session, user, "acme", "personal")
    membership = WorkspaceMembership(
        workspace_id=workspace.id,
        user_id=user.id,
        role="owner",
        joined_at=datetime.now(UTC),
    )
    db_session.add(membership)
    db_session.commit()
    db_session.refresh(user)
    db_session.refresh(workspace)

    assert workspace.owner.id == user.id
    assert workspace.memberships == [membership]
    assert membership.user.id == user.id
    assert membership.workspace.id == workspace.id
    assert user.owned_workspaces == [workspace]
    assert user.memberships == [membership]


def test_duplicate_firebase_uid_is_rejected(db_session):
    make_user(db_session, "duplicate-uid")

    duplicate = User(firebase_uid="duplicate-uid", email="other@example.com")
    db_session.add(duplicate)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_duplicate_membership_is_rejected(db_session):
    user = make_user(db_session)
    workspace = make_workspace(db_session, user, "acme")
    db_session.add(
        WorkspaceMembership(
            workspace_id=workspace.id,
            user_id=user.id,
            role="owner",
        )
    )
    db_session.commit()

    db_session.add(
        WorkspaceMembership(
            workspace_id=workspace.id,
            user_id=user.id,
            role="member",
        )
    )

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_only_one_active_personal_workspace_per_user(db_session):
    user = make_user(db_session)
    first = make_workspace(db_session, user, "personal-one", "personal")

    second = Workspace(
        name="Second personal",
        slug="personal-two",
        workspace_type="personal",
        owner_user_id=user.id,
    )
    db_session.add(second)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    first.deleted_at = datetime.now(UTC)
    db_session.commit()

    replacement = Workspace(
        name="Replacement personal",
        slug="personal-three",
        workspace_type="personal",
        owner_user_id=user.id,
    )
    db_session.add(replacement)
    db_session.commit()

    assert replacement.id is not None


def test_multiple_organization_workspaces_and_roles(db_session):
    owner = make_user(db_session, "owner-uid")
    member = make_user(db_session, "member-uid")
    first = make_workspace(db_session, owner, "org-one")
    second = make_workspace(db_session, owner, "org-two")

    db_session.add_all(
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
    db_session.commit()

    roles = db_session.scalars(
        select(WorkspaceMembership.role).where(WorkspaceMembership.user_id == member.id)
    ).all()

    assert sorted(roles) == ["admin", "viewer"]


def test_duplicate_active_slug_is_rejected(db_session):
    first_owner = make_user(db_session, "slug-owner-1")
    second_owner = make_user(db_session, "slug-owner-2")
    make_workspace(db_session, first_owner, "shared-slug")

    db_session.add(
        Workspace(
            name="Duplicate slug",
            slug="shared-slug",
            workspace_type="organization",
            owner_user_id=second_owner.id,
        )
    )

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_invalid_workspace_type_and_role_are_rejected(db_session):
    user = make_user(db_session)
    bad_workspace = Workspace(
        name="Bad workspace",
        slug="bad-workspace",
        workspace_type="team",
        owner_user_id=user.id,
    )
    db_session.add(bad_workspace)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    workspace = make_workspace(db_session, user, "valid-org")
    db_session.add(
        WorkspaceMembership(
            workspace_id=workspace.id,
            user_id=user.id,
            role="superadmin",
        )
    )

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_membership_foreign_keys_are_enforced(db_session):
    user = make_user(db_session)
    workspace = make_workspace(db_session, user, "acme")

    db_session.add(
        WorkspaceMembership(
            workspace_id=workspace.id,
            user_id=uuid.UUID("00000000-0000-0000-0000-000000000000"),
            role="member",
        )
    )

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_deleting_workspace_cascades_memberships(db_session):
    user = make_user(db_session)
    workspace = make_workspace(db_session, user, "acme")
    membership = WorkspaceMembership(
        workspace_id=workspace.id,
        user_id=user.id,
        role="owner",
    )
    db_session.add(membership)
    db_session.commit()

    db_session.delete(workspace)
    db_session.commit()

    count = db_session.scalar(select(func.count()).select_from(WorkspaceMembership))
    assert count == 0


def test_alembic_upgrade_and_downgrade(monkeypatch, tmp_path):
    backend_dir = Path(__file__).resolve().parents[2]
    database_url = f"sqlite:///{tmp_path / 'migration.db'}"
    monkeypatch.setattr(settings, "database_url", database_url)
    reset_database_state()

    config = Config(str(backend_dir / "alembic.ini"))
    config.set_main_option("script_location", str(backend_dir / "alembic"))
    command.upgrade(config, "head")

    engine = create_database_engine(database_url)
    tables = set(inspect(engine).get_table_names())

    assert {"users", "workspaces", "workspace_memberships"} <= tables

    command.downgrade(config, "base")

    tables_after = set(inspect(engine).get_table_names())
    assert "users" not in tables_after
    assert "workspaces" not in tables_after
    assert "workspace_memberships" not in tables_after

    engine.dispose()
    reset_database_state()
