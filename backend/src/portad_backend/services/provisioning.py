from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from portad_backend.models import User, Workspace, WorkspaceMembership


def _personal_slug(firebase_uid: str) -> str:
    prefix = "".join(char for char in firebase_uid.lower() if char.isalnum())[:12]
    suffix = datetime.now(UTC).strftime("%y%m%d%H%M%S%f")
    return f"personal-{prefix or 'user'}-{suffix}"[:120]


def ensure_user_and_personal_workspace(
    session: Session,
    claims: dict,
) -> tuple[User, Workspace]:
    firebase_uid = str(claims.get("uid") or "").strip()
    if not firebase_uid:
        raise ValueError("Authenticated user is missing a uid")

    user = session.scalar(select(User).where(User.firebase_uid == firebase_uid))
    if user is None:
        user = User(
            firebase_uid=firebase_uid,
            email=claims.get("email") or None,
            display_name=claims.get("name") or None,
            avatar_url=claims.get("picture") or None,
        )
        session.add(user)
        session.flush()

    workspace = session.scalar(
        select(Workspace).where(
            Workspace.owner_user_id == user.id,
            Workspace.workspace_type == "personal",
            Workspace.deleted_at.is_(None),
        )
    )
    if workspace is None:
        workspace = Workspace(
            name="Personal workspace",
            slug=_personal_slug(firebase_uid),
            workspace_type="personal",
            owner_user_id=user.id,
        )
        session.add(workspace)
        session.flush()
        session.add(
            WorkspaceMembership(
                workspace_id=workspace.id,
                user_id=user.id,
                role="owner",
                status="active",
                joined_at=datetime.now(UTC),
            )
        )
        session.flush()

    return user, workspace
