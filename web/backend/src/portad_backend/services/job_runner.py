import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime
from threading import Event, Thread
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from portad_backend.database import get_session_factory
from portad_backend.models import Job

MAX_PACKAGE_BYTES = 25 * 1024 * 1024
REQUIRED_PACKAGE_FILES = {"manifest.json", "workspace.json", "checksums.json"}
MAX_ATTEMPTS = 3


class PackageValidationError(ValueError):
    """Raised when an uploaded package fails validation."""


def _validate_member_path(path: str) -> None:
    if (
        not path
        or path.startswith(("/", "\\"))
        or ".." in path.replace("\\", "/").split("/")
    ):
        raise PackageValidationError("Package contains an unsafe file path.")


def validate_package_bytes(package_data: bytes) -> dict[str, Any]:
    """Validate package structure, manifest, and SHA-256 checksums."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(package_data))
    except zipfile.BadZipFile as exc:
        raise PackageValidationError("Package is not a valid ZIP archive.") from exc

    with archive:
        names = set(archive.namelist())
        for name in names:
            _validate_member_path(name)

        missing = sorted(REQUIRED_PACKAGE_FILES - names)
        if missing:
            raise PackageValidationError(
                "Package is missing required files: " + ", ".join(missing)
            )

        try:
            manifest = json.loads(archive.read("manifest.json"))
            workspace = json.loads(archive.read("workspace.json"))
            checksums = json.loads(archive.read("checksums.json"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise PackageValidationError(
                "Package JSON files could not be parsed."
            ) from exc

        if not isinstance(manifest, dict) or manifest.get("format") != "portad":
            raise PackageValidationError("Package manifest format must be 'portad'.")
        version = manifest.get("version")
        if not isinstance(version, str) or not version.strip():
            raise PackageValidationError("Package manifest version is missing.")

        source_info = manifest.get("source")
        if not isinstance(source_info, dict):
            raise PackageValidationError("Package manifest source is missing.")
        provider = source_info.get("provider")
        if not isinstance(provider, str) or not provider.strip():
            raise PackageValidationError("Package manifest source provider is missing.")

        if not isinstance(workspace, dict):
            raise PackageValidationError("Package workspace metadata is invalid.")

        if (
            not isinstance(checksums, dict)
            or checksums.get("algorithm") != "sha256"
            or not isinstance(checksums.get("entries"), list)
            or not checksums["entries"]
        ):
            raise PackageValidationError(
                "Package checksums are missing or unsupported."
            )

        verified_files = 0
        for entry in checksums["entries"]:
            if not isinstance(entry, dict):
                raise PackageValidationError("Package checksum entry is invalid.")
            path = entry.get("path")
            expected_hash = entry.get("sha256")
            expected_bytes = entry.get("bytes")
            if (
                not isinstance(path, str)
                or not isinstance(expected_hash, str)
                or not isinstance(expected_bytes, int)
            ):
                raise PackageValidationError("Package checksum entry is invalid.")
            _validate_member_path(path)
            if path not in names:
                raise PackageValidationError(
                    f"Checksummed file is missing from package: {path}"
                )
            content = archive.read(path)
            if len(content) != expected_bytes:
                raise PackageValidationError(
                    f"File size mismatch for checksummed file: {path}"
                )
            actual_hash = hashlib.sha256(content).hexdigest()
            if actual_hash.lower() != expected_hash.lower():
                raise PackageValidationError(f"Checksum mismatch for file: {path}")
            verified_files += 1

        objects = manifest.get("objects")
        return {
            "format": "portad",
            "version": version.strip(),
            "source": provider.strip(),
            "workspace_name": str(workspace.get("name") or ""),
            "objects": objects if isinstance(objects, dict) else {},
            "verified_files": verified_files,
        }


def _mark_finished(
    session: Session,
    job: Job,
    *,
    status: str,
    stage: str,
    message: str,
    error: str | None = None,
    result: dict[str, Any] | None = None,
) -> None:
    job.status = status
    job.stage = stage
    job.progress = 100
    job.message = message
    job.error = error
    job.result = result
    job.finished_at = datetime.now(UTC)


def _run_job(
    session: Session,
    job_id: Any,
    *,
    stage: str,
    progress: int,
    message: str,
) -> bool:
    job = session.get(Job, job_id)
    if job is None:
        return False
    job.status = "running"
    job.stage = stage
    job.progress = progress
    job.message = message
    job.started_at = datetime.now(UTC)
    session.commit()
    return True


def process_next_job(
    session_factory: sessionmaker[Session] | None = None,
) -> bool:
    """Process the oldest queued job. Return True when a job was handled."""
    factory = session_factory or get_session_factory()
    session = factory()
    try:
        job = session.scalar(
            select(Job).where(Job.status == "queued").order_by(Job.created_at).limit(1)
        )
        if job is None:
            return False

        job_id = job.id
        attempts = (job.attempts or 0) + 1
        job.attempts = attempts
        if not _run_job(
            session,
            job_id,
            stage="validating",
            progress=10,
            message="Validating package",
        ):
            return True

        try:
            result = validate_package_bytes(job.package_data)
        except (PackageValidationError, RuntimeError, ValueError, OSError) as exc:
            session.rollback()
            failed_job = session.get(Job, job_id)
            if failed_job is None:
                return True
            _mark_finished(
                session,
                failed_job,
                status="failed",
                stage="validation_failed",
                message="Package validation failed",
                error=str(exc)[:500] or "Package validation failed.",
            )
            if attempts < MAX_ATTEMPTS:
                # Queue the next attempt automatically.
                failed_job.status = "queued"
                failed_job.stage = "queued"
                failed_job.progress = 0
                failed_job.message = f"Attempt {attempts} failed. Retrying."
                failed_job.error = None
                failed_job.finished_at = None
            else:
                failed_job.attempts_exhausted = True
            session.commit()
            return True

        return _run_success(session, job_id, result)
    finally:
        session.close()


def _run_success(
    session: Session,
    job_id: Any,
    result: dict[str, Any],
) -> bool:
    job = session.get(Job, job_id)
    if job is None:
        return False
    _mark_finished(
        session,
        job,
        status="succeeded",
        stage="validated",
        message="Package verified. Hosted workspace import is not enabled yet.",
        result=result,
    )
    session.commit()
    return True


def retry_job(
    session: Session,
    job_id: Any,
) -> Job | None:
    """Move a finished job back to queued, or return None when not allowed."""
    job = session.get(Job, job_id)
    if job is None:
        return None

    if job.status not in {"failed", "succeeded"}:
        return None
    if job.attempts >= MAX_ATTEMPTS:
        job.attempts_exhausted = True
        job.stage = "retry_exhausted"
        job.message = "Job failed after the maximum of 3 attempts."
        job.error = job.error or "Retry limit reached."
        return job

    return _requeue(session, job, message="Queued for a retry")


def resume_job(
    session: Session,
    job_id: Any,
) -> Job | None:
    """Move a cancelled job back to queued, or return None when not allowed."""
    job = session.get(Job, job_id)
    if job is None:
        return None

    if job.status != "failed" or job.stage != "cancelled":
        return None
    if job.attempts >= MAX_ATTEMPTS or job.attempts_exhausted:
        job.stage = "retry_exhausted"
        job.message = "Job failed after the maximum of 3 attempts."
        job.error = job.error or "Retry limit reached."
        return job

    return _requeue(session, job, message="Resumed after cancellation")


def _requeue(session: Session, job: Job, *, message: str) -> Job:
    job.status = "queued"
    job.stage = "queued"
    job.progress = 0
    job.message = message
    job.error = None
    job.finished_at = None
    job.attempts_exhausted = False
    session.commit()
    return job


class JobWorker:
    """Background worker that polls the jobs table."""

    def __init__(
        self,
        interval_seconds: float = 2.0,
        session_factory: sessionmaker[Session] | None = None,
    ) -> None:
        self.interval_seconds = interval_seconds
        self.session_factory = session_factory
        self._stop_event = Event()
        self._thread: Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                processed = process_next_job(self.session_factory)
            except Exception:  # noqa: BLE001 - keep the worker loop alive
                processed = False
            if not processed:
                self._stop_event.wait(self.interval_seconds)
