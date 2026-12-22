import hashlib
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from portad_backend.database import get_db
from portad_backend.models import Job, User
from portad_backend.security.dependencies import get_current_user
from portad_backend.services.job_runner import MAX_PACKAGE_BYTES
from portad_backend.services.provisioning import (
    ensure_user_and_personal_workspace,
)

router = APIRouter(prefix="/jobs")


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    source: str
    target: str
    package_name: str
    package_size: int
    package_sha256: str
    job_type: str
    status: str
    stage: str
    progress: int
    message: str | None
    error: str | None
    result: dict | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


def _find_user(session: Session, claims: dict) -> User | None:
    firebase_uid = str(claims.get("uid") or "").strip()
    if not firebase_uid:
        return None
    return session.scalar(select(User).where(User.firebase_uid == firebase_uid))


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
def create_job(
    source: Annotated[str, Form()],
    target: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
    claims: Annotated[dict, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> Job:
    source_value = source.strip().lower()
    target_value = target.strip().lower()
    if not source_value or not target_value:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Source and target are required",
        )
    if len(source_value) > 64 or len(target_value) > 64:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Source and target must be 64 characters or fewer",
        )

    filename = file.filename or ""
    if not filename.lower().endswith((".portad", ".zip")):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Upload a .portad or .zip package",
        )

    package_data = file.file.read(MAX_PACKAGE_BYTES + 1)
    if not package_data:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Package file is empty",
        )
    if len(package_data) > MAX_PACKAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Package exceeds the 25 MB hosted upload limit",
        )

    user, workspace = ensure_user_and_personal_workspace(session, claims)
    job = Job(
        workspace_id=workspace.id,
        created_by_user_id=user.id,
        source=source_value,
        target=target_value,
        package_name=filename[:255],
        package_size=len(package_data),
        package_sha256=hashlib.sha256(package_data).hexdigest(),
        package_data=package_data,
        status="queued",
        stage="queued",
        progress=0,
        message="Waiting for worker",
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


@router.get("", response_model=list[JobResponse])
def list_jobs(
    claims: Annotated[dict, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> list[Job]:
    user = _find_user(session, claims)
    if user is None:
        return []
    statement = (
        select(Job)
        .options(defer(Job.package_data))
        .where(Job.created_by_user_id == user.id)
        .order_by(Job.created_at.desc())
        .limit(50)
    )
    return list(session.scalars(statement).all())


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: uuid.UUID,
    claims: Annotated[dict, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> Job:
    user = _find_user(session, claims)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )
    job = session.scalar(
        select(Job)
        .options(defer(Job.package_data))
        .where(
            Job.id == job_id,
            Job.created_by_user_id == user.id,
        )
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )
    return job
