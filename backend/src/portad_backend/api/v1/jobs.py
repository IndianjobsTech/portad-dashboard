import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from portad_backend.config.settings import settings
from portad_backend.database import get_db
from portad_backend.models import Job, User
from portad_backend.security.dependencies import get_current_user
from portad_backend.services.job_runner import (
    MAX_ATTEMPTS,
    MAX_PACKAGE_BYTES,
    resume_job,
    retry_job,
)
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
    attempts: int
    attempts_exhausted: bool
    artifact_name: str | None
    artifact_size: int | None
    artifact_sha256: str | None
    result: dict | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


def _find_user(session: Session, claims: dict) -> User | None:
    firebase_uid = str(claims.get("uid") or "").strip()
    if not firebase_uid:
        return None
    return session.scalar(select(User).where(User.firebase_uid == firebase_uid))


def _owned_job(session: Session, user_id: uuid.UUID, job_id: uuid.UUID) -> Job | None:
    return session.scalar(
        select(Job)
        .options(defer(Job.package_data), defer(Job.artifact_data))
        .where(
            Job.id == job_id,
            Job.created_by_user_id == user_id,
        )
    )


def _job_not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Job not found",
    )


def _attempts_exhausted() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=f"Job failed after {MAX_ATTEMPTS} attempts",
    )


def _check_upload_rate(session: Session, user_id: uuid.UUID) -> None:
    limit = max(settings.job_upload_limit, 1)
    cutoff = datetime.now(UTC) - timedelta(
        seconds=max(settings.job_upload_window_seconds, 1)
    )
    recent = session.scalars(
        select(Job.created_at)
        .where(Job.created_by_user_id == user_id)
        .order_by(Job.created_at.desc())
        .limit(limit)
    ).all()
    count = 0
    for created_at in recent:
        if created_at is None:
            continue
        value = created_at if created_at.tzinfo else created_at.replace(tzinfo=UTC)
        if value >= cutoff:
            count += 1
    if count >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many uploads. Try again later.",
        )


def _upload_job(
    source: Annotated[str, Form()],
    target: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
) -> tuple[str, str, bytes, str]:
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

    return source_value, target_value, package_data, filename[:255]


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
def create_job(
    source: Annotated[str, Form()],
    target: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
    claims: Annotated[dict, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> Job:
    source_value, target_value, package_data, filename = _upload_job(
        source, target, file
    )

    user, workspace = ensure_user_and_personal_workspace(session, claims)
    _check_upload_rate(session, user.id)
    job = Job(
        workspace_id=workspace.id,
        created_by_user_id=user.id,
        source=source_value,
        target=target_value,
        package_name=filename,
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
        .options(defer(Job.package_data), defer(Job.artifact_data))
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
        raise _job_not_found()
    job = _owned_job(session, user.id, job_id)
    if job is None:
        raise _job_not_found()
    return job


@router.get("/{job_id}/artifact")
def download_job_artifact(
    job_id: uuid.UUID,
    claims: Annotated[dict, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> Response:
    user = _find_user(session, claims)
    if user is None:
        raise _job_not_found()
    job = session.scalar(
        select(Job)
        .options(defer(Job.package_data))
        .where(
            Job.id == job_id,
            Job.created_by_user_id == user.id,
        )
    )
    if job is None:
        raise _job_not_found()
    if not job.artifact_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job artifact is not ready",
        )
    filename = (job.artifact_name or "workspace.zip").replace('"', "")
    return Response(
        content=job.artifact_data,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-SHA256": job.artifact_sha256 or "",
        },
    )


@router.post("/{job_id}/cancel", response_model=JobResponse)
def cancel_job(
    job_id: uuid.UUID,
    claims: Annotated[dict, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> Job:
    user = _find_user(session, claims)
    if user is None:
        raise _job_not_found()
    job = _owned_job(session, user.id, job_id)
    if job is None:
        raise _job_not_found()

    if job.status not in {"queued", "running"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job is {job.status} and cannot be cancelled",
        )

    job.status = "failed"
    job.stage = "cancelled"
    job.progress = 100
    job.message = "Cancelled before the hosted run started"
    job.error = "Cancelled by the user"
    job.finished_at = datetime.now(UTC)
    session.commit()
    session.refresh(job)
    return job


@router.post("/{job_id}/retry", response_model=JobResponse, status_code=202)
def retry_job_endpoint(
    job_id: uuid.UUID,
    claims: Annotated[dict, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> Job:
    user = _find_user(session, claims)
    if user is None:
        raise _job_not_found()
    job = _owned_job(session, user.id, job_id)
    if job is None:
        raise _job_not_found()

    if job.attempts >= MAX_ATTEMPTS or job.attempts_exhausted:
        raise _attempts_exhausted()
    if job.status == "queued":
        return job

    updated = retry_job(session, job_id)
    if updated is None or updated.status != "queued":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job is {job.status} and cannot be retried",
        )
    session.refresh(updated)
    return updated


@router.post("/{job_id}/resume", response_model=JobResponse, status_code=202)
def resume_job_endpoint(
    job_id: uuid.UUID,
    claims: Annotated[dict, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_db)],
) -> Job:
    user = _find_user(session, claims)
    if user is None:
        raise _job_not_found()
    job = _owned_job(session, user.id, job_id)
    if job is None:
        raise _job_not_found()

    if job.status != "failed" or job.stage != "cancelled":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only cancelled jobs can be resumed",
        )
    if job.attempts >= MAX_ATTEMPTS or job.attempts_exhausted:
        raise _attempts_exhausted()

    updated = resume_job(session, job_id)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Job cannot be resumed",
        )
    session.refresh(updated)
    return updated
