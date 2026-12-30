import hashlib
import io
import json
import uuid
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.orm import sessionmaker

from portad_backend.api.v1 import jobs as jobs_api
from portad_backend.config.settings import settings
from portad_backend.database import Base, create_database_engine, get_db
from portad_backend.main import app
from portad_backend.models import Job, User, Workspace, WorkspaceMembership
from portad_backend.security.dependencies import get_current_user
from portad_backend.services.job_runner import (
    PackageValidationError,
    process_next_job,
    validate_package_bytes,
)


def make_package(manifest_override=None, checksum_override=None) -> bytes:
    manifest = {
        "format": "portad",
        "version": "0.1",
        "created_at": "2026-12-23T00:00:00Z",
        "producer": {"tool": "portad", "version": "0.1.0"},
        "source": {"provider": "fixtures", "adapter": "fixtures@0.1.0"},
        "objects": {},
    }
    if manifest_override:
        manifest.update(manifest_override)
    workspace = {
        "id": "workspace_01TEST",
        "name": "Test Workspace",
    }
    files = {
        "manifest.json": json.dumps(manifest).encode("utf-8"),
        "workspace.json": json.dumps(workspace).encode("utf-8"),
    }
    entries = [
        {
            "path": name,
            "sha256": hashlib.sha256(content).hexdigest(),
            "bytes": len(content),
        }
        for name, content in files.items()
    ]
    if checksum_override is not None:
        entries = checksum_override
    checksums = {"algorithm": "sha256", "entries": entries}
    files["checksums.json"] = json.dumps(checksums).encode("utf-8")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


@pytest.fixture
def job_env(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'jobs.db'}"
    engine = create_database_engine(database_url)

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    claims = {
        "uid": "firebase-job-user",
        "email": "job@example.com",
        "name": "Job User",
    }

    def override_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: claims
    client = TestClient(app)

    yield client, factory, claims

    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    engine.dispose()


def upload_job(client, package_data=None, filename="minimal.portad", **data):
    payload = {
        "source": data.get("source", "fixtures"),
        "target": data.get("target", "huly"),
    }
    return client.post(
        "/api/v1/jobs",
        data=payload,
        files={
            "file": (
                filename,
                package_data if package_data is not None else make_package(),
                "application/octet-stream",
            )
        },
    )


def test_create_job_requires_authentication(job_env):
    client, _, _ = job_env
    app.dependency_overrides.pop(get_current_user)

    response = upload_job(client)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_create_job_provisions_user_workspace_and_lists_job(job_env):
    client, factory, _ = job_env
    package = make_package()

    response = upload_job(client, package)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "queued"
    assert body["stage"] == "queued"
    assert body["attempts"] == 0
    assert body["attempts_exhausted"] is False
    assert body["package_size"] == len(package)
    assert body["package_sha256"] == hashlib.sha256(package).hexdigest()
    assert "package_data" not in body

    second = upload_job(client)
    assert second.status_code == 201
    assert second.json()["workspace_id"] == body["workspace_id"]

    with factory() as session:
        user = session.scalar(
            select(User).where(User.firebase_uid == "firebase-job-user")
        )
        workspace = session.scalar(
            select(Workspace).where(Workspace.id == uuid.UUID(body["workspace_id"]))
        )
        memberships = session.scalars(select(WorkspaceMembership)).all()
        assert user is not None
        assert workspace is not None
        assert workspace.workspace_type == "personal"
        assert len(memberships) == 1
        assert memberships[0].role == "owner"

    list_response = client.get("/api/v1/jobs")
    assert list_response.status_code == 200
    assert len(list_response.json()) == 2


def test_worker_validates_queued_job(job_env):
    client, factory, _ = job_env
    created = upload_job(client)
    assert created.status_code == 201
    job_id = created.json()["id"]

    assert process_next_job(factory) is True
    assert process_next_job(factory) is False

    detail = client.get(f"/api/v1/jobs/{job_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["status"] == "succeeded"
    assert body["stage"] == "imported"
    assert body["progress"] == 100
    assert body["attempts"] == 1
    assert body["attempts_exhausted"] is False
    assert body["result"]["format"] == "portad"
    assert body["result"]["source"] == "fixtures"
    assert body["result"]["workspace_name"] == "Test Workspace"
    assert body["result"]["verified_files"] == 2
    import_summary = body["result"]["workspace_import"]
    assert import_summary["target"] == "huly"
    assert import_summary["files_written"] >= 1
    assert import_summary["artifact"]["name"] == "huly-workspace.zip"
    assert body["artifact_name"] == "huly-workspace.zip"
    assert body["artifact_sha256"] == import_summary["artifact"]["sha256"]
    assert body["artifact_size"] > 0
    assert body["error"] is None
    assert "package_data" not in body
    assert "artifact_data" not in body

    artifact = client.get(f"/api/v1/jobs/{job_id}/artifact")
    assert artifact.status_code == 200
    assert artifact.headers["content-type"] == "application/zip"
    assert artifact.headers["x-content-sha256"] == body["artifact_sha256"]
    with zipfile.ZipFile(io.BytesIO(artifact.content)) as archive:
        assert "Workspace.yaml" in archive.namelist()


def test_worker_marks_invalid_package_failed(job_env):
    client, factory, _ = job_env
    created = upload_job(client, b"not a zip archive", filename="bad.portad")
    job_id = created.json()["id"]

    # Each failed attempt queues the next one until attempts are exhausted.
    assert process_next_job(factory) is True
    assert process_next_job(factory) is True
    assert process_next_job(factory) is True
    assert process_next_job(factory) is False

    detail = client.get(f"/api/v1/jobs/{job_id}")
    body = detail.json()
    assert body["status"] == "failed"
    assert body["stage"] == "validation_failed"
    assert body["progress"] == 100
    assert body["attempts"] == 3
    assert body["attempts_exhausted"] is True
    assert "valid ZIP archive" in body["error"]
    assert body["result"] is None


def test_job_upload_validation(job_env, monkeypatch):
    client, _, _ = job_env

    wrong_ext = upload_job(client, filename="notes.txt")
    assert wrong_ext.status_code == 422

    empty = upload_job(client, b"")
    assert empty.status_code == 422

    missing_field = client.post(
        "/api/v1/jobs",
        data={"source": "", "target": "huly"},
        files={"file": ("minimal.portad", make_package(), "application/octet-stream")},
    )
    assert missing_field.status_code == 422

    monkeypatch.setattr(jobs_api, "MAX_PACKAGE_BYTES", 10)
    too_large = upload_job(client, make_package())
    assert too_large.status_code == 413
    assert too_large.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_other_user_cannot_read_job(job_env):
    client, factory, claims = job_env
    created = upload_job(client)
    job_id = created.json()["id"]

    claims["uid"] = "another-firebase-user"
    claims["email"] = "other@example.com"

    assert client.get("/api/v1/jobs").json() == []
    response = client.get(f"/api/v1/jobs/{job_id}")
    assert response.status_code == 404
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Job)) == 1


def test_cancel_queued_job_and_block_invalid_cancels(job_env):
    client, factory, claims = job_env
    created = upload_job(client)
    job_id = created.json()["id"]

    cancelled = client.post(f"/api/v1/jobs/{job_id}/cancel")
    assert cancelled.status_code == 200
    body = cancelled.json()
    assert body["status"] == "failed"
    assert body["stage"] == "cancelled"
    assert body["progress"] == 100
    assert body["error"] == "Cancelled by the user"
    assert process_next_job(factory) is False

    again = client.post(f"/api/v1/jobs/{job_id}/cancel")
    assert again.status_code == 409

    claims["uid"] = "another-firebase-user"
    claims["email"] = "other@example.com"
    missing = client.post(f"/api/v1/jobs/{job_id}/cancel")
    assert missing.status_code == 404


def test_cancel_running_job(job_env):
    client, factory, _ = job_env
    created = upload_job(client)
    job_id = uuid.UUID(created.json()["id"])

    with factory() as session:
        job = session.get(Job, job_id)
        job.status = "running"
        session.commit()

    response = client.post(f"/api/v1/jobs/{job_id}/cancel")
    assert response.status_code == 200
    assert response.json()["stage"] == "cancelled"


def test_retry_cancelled_job_then_worker_succeeds(job_env):
    client, factory, _ = job_env
    created = upload_job(client)
    job_id = created.json()["id"]
    client.post(f"/api/v1/jobs/{job_id}/cancel")

    retried = client.post(f"/api/v1/jobs/{job_id}/retry")
    assert retried.status_code == 202
    body = retried.json()
    assert body["status"] == "queued"
    assert body["stage"] == "queued"
    assert body["progress"] == 0
    assert body["error"] is None
    assert body["attempts"] == 0

    assert process_next_job(factory) is True
    detail = client.get(f"/api/v1/jobs/{job_id}").json()
    assert detail["status"] == "succeeded"
    assert detail["attempts"] == 1


def test_retry_exhausted_job_returns_conflict(job_env):
    client, factory, _ = job_env
    created = upload_job(client, b"not a zip archive", filename="bad.portad")
    job_id = created.json()["id"]
    process_next_job(factory)
    process_next_job(factory)
    process_next_job(factory)

    response = client.post(f"/api/v1/jobs/{job_id}/retry")
    assert response.status_code == 409
    assert "3 attempts" in response.json()["error"]["message"]

    resumed = client.post(f"/api/v1/jobs/{job_id}/resume")
    assert resumed.status_code == 409


def test_resume_cancelled_job(job_env):
    client, factory, _ = job_env
    created = upload_job(client)
    job_id = created.json()["id"]

    not_cancelled = client.post(f"/api/v1/jobs/{job_id}/resume")
    assert not_cancelled.status_code == 409

    client.post(f"/api/v1/jobs/{job_id}/cancel")
    resumed = client.post(f"/api/v1/jobs/{job_id}/resume")
    assert resumed.status_code == 202
    body = resumed.json()
    assert body["status"] == "queued"
    assert body["stage"] == "queued"
    assert body["error"] is None

    assert process_next_job(factory) is True
    detail = client.get(f"/api/v1/jobs/{job_id}").json()
    assert detail["status"] == "succeeded"


def test_retry_succeeded_job_clears_old_artifact(job_env):
    client, factory, _ = job_env
    created = upload_job(client)
    job_id = created.json()["id"]
    process_next_job(factory)
    assert client.get(f"/api/v1/jobs/{job_id}/artifact").status_code == 200

    retried = client.post(f"/api/v1/jobs/{job_id}/retry")
    assert retried.status_code == 202
    body = retried.json()
    assert body["status"] == "queued"
    assert body["artifact_name"] is None
    assert body["artifact_size"] is None
    assert body["artifact_sha256"] is None
    assert body["result"] is None
    assert client.get(f"/api/v1/jobs/{job_id}/artifact").status_code == 404


def test_upload_rate_limit(job_env, monkeypatch):
    client, _, _ = job_env
    monkeypatch.setattr(settings, "job_upload_limit", 2)
    monkeypatch.setattr(settings, "job_upload_window_seconds", 600)

    assert upload_job(client).status_code == 201
    assert upload_job(client).status_code == 201
    blocked = upload_job(client)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"
    assert "Too many uploads" in blocked.json()["error"]["message"]


def test_worker_marks_unsupported_target_failed(job_env):
    client, factory, _ = job_env
    created = upload_job(client, target="notion")
    job_id = created.json()["id"]

    assert process_next_job(factory) is True
    assert process_next_job(factory) is True
    assert process_next_job(factory) is True
    body = client.get(f"/api/v1/jobs/{job_id}").json()
    assert body["status"] == "failed"
    assert body["stage"] == "import_failed"
    assert body["attempts"] == 3
    assert body["attempts_exhausted"] is True
    assert "workspace import" in body["error"]
    assert client.get(f"/api/v1/jobs/{job_id}/artifact").status_code == 404


def test_artifact_requires_ownership(job_env):
    client, factory, claims = job_env
    created = upload_job(client)
    job_id = created.json()["id"]
    process_next_job(factory)

    claims["uid"] = "another-firebase-user"
    claims["email"] = "other@example.com"
    response = client.get(f"/api/v1/jobs/{job_id}/artifact")
    assert response.status_code == 404


def test_validate_package_rejects_bad_manifest():
    package = make_package(manifest_override={"objects": {"pages": 1}})

    with pytest.raises(PackageValidationError, match="Package validation failed"):
        validate_package_bytes(package)


def test_validate_package_rejects_bad_checksum():
    package = make_package(
        checksum_override=[
            {
                "path": "manifest.json",
                "sha256": "0" * 64,
                "bytes": 1,
            }
        ]
    )

    with pytest.raises(PackageValidationError, match="size mismatch|Checksum mismatch"):
        validate_package_bytes(package)


def test_validate_package_rejects_unsafe_paths():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../evil.txt", "bad")
        archive.writestr("manifest.json", "{}")
        archive.writestr("workspace.json", "{}")
        archive.writestr("checksums.json", "{}")

    with pytest.raises(PackageValidationError, match="unsafe"):
        validate_package_bytes(buffer.getvalue())
