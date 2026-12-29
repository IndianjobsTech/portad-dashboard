"""Entity tests (Spec §4–§9)."""

from __future__ import annotations

import re

import pytest
from pydantic import ValidationError

from portad.model import new_id, parse_entity

_ULID = re.compile(r"[0-9A-HJKMNP-TV-Z]{26}")


def _base(entity_type: str) -> dict:
    return {
        "id": new_id(entity_type),
        "type": entity_type,
        "title": "Example",
        "created_at": "2026-09-24T10:00:00.000Z",
        "updated_at": "2026-09-24T12:00:00.000Z",
        "source": {"provider": "notion", "source_id": "abc123"},
    }


def test_new_id_shape() -> None:
    entity_id = new_id("page")
    prefix, body = entity_id.split("_", 1)
    assert prefix == "page"
    assert _ULID.fullmatch(body), body


def test_parse_page() -> None:
    page = parse_entity(_base("page"))
    assert page.type == "page"
    assert page.source.provider == "notion"
    assert page.source.source_id == "abc123"


def test_bad_id_rejected() -> None:
    data = _base("page")
    data["id"] = "page_123"
    with pytest.raises(ValidationError, match="ULID"):
        parse_entity(data)


def test_wrong_prefix_rejected() -> None:
    data = _base("page")
    data["id"] = new_id("task")
    with pytest.raises(ValidationError, match="ULID"):
        parse_entity(data)


def test_updated_before_created_rejected() -> None:
    data = _base("page")
    data["created_at"] = "2026-09-24T12:00:00.000Z"
    data["updated_at"] = "2026-09-24T10:00:00.000Z"
    with pytest.raises(ValidationError, match="updated_at"):
        parse_entity(data)


def test_missing_type_rejected() -> None:
    data = _base("page")
    del data["type"]
    with pytest.raises(ValidationError):
        parse_entity(data)


def test_relation_from_alias() -> None:
    data = _base("relation")
    data.pop("title")
    data.update({"from": new_id("task"), "to": new_id("project"), "relation_type": "belongs_to"})
    relation = parse_entity(data)
    assert relation.from_.startswith("task_")
    assert relation.to.startswith("project_")


def test_unknown_relation_type_rejected() -> None:
    data = _base("relation")
    data.pop("title")
    data.update({"from": new_id("task"), "to": new_id("project"), "relation_type": "teleports_to"})
    with pytest.raises(ValidationError, match="relation_type"):
        parse_entity(data)


def test_custom_relation_type_allowed() -> None:
    data = _base("relation")
    data.pop("title")
    data.update(
        {"from": new_id("task"), "to": new_id("project"), "relation_type": "custom:blocks"}
    )
    assert parse_entity(data).relation_type == "custom:blocks"


def test_workspace_must_be_root() -> None:
    data = _base("workspace")
    data["parent_id"] = new_id("workspace")
    with pytest.raises(ValidationError, match="parent_id"):
        parse_entity(data)


def test_attachment_sha256_enforced() -> None:
    data = _base("attachment")
    data.pop("title")
    data.update(
        {
            "filename": "roadmap.pdf",
            "mime_type": "application/pdf",
            "size": 482901,
            "sha256": "nope",
            "parent_id": new_id("page"),
            "source_reference": "notion://attachments/roadmap",
        }
    )
    with pytest.raises(ValidationError, match="sha256"):
        parse_entity(data)


def test_attachment_valid() -> None:
    data = _base("attachment")
    data.pop("title")
    data.update(
        {
            "filename": "roadmap.pdf",
            "mime_type": "application/pdf",
            "size": 482901,
            "sha256": "0" * 64,
            "parent_id": new_id("page"),
            "source_reference": "notion://attachments/roadmap",
        }
    )
    attachment = parse_entity(data)
    assert attachment.download_status == "present"
    assert attachment.acquisition_status is None
    assert attachment.storage_reference is None
    assert attachment.acquired_at is None


def test_pre_issue_122_attachment_structure_remains_readable() -> None:
    data = _base("attachment")
    data.pop("title")
    data.update(
        {
            "filename": "roadmap.pdf",
            "mime_type": "application/pdf",
            "size": 482901,
            "sha256": "0" * 64,
            "download_status": "present",
            "parent_id": new_id("page"),
        }
    )
    attachment = parse_entity(data)
    assert attachment.source_reference is None
    assert attachment.acquisition_status is None
    assert attachment.download_status == "present"


@pytest.mark.parametrize(
    ("provider", "source_id"),
    [
        ("notion", "record-123:Files:0"),
        ("huly", "Notion Workspace/files/Roadmap.pdf"),
    ],
)
def test_legacy_provider_attachment_does_not_infer_source_reference(
    provider: str,
    source_id: str,
) -> None:
    data = _base("attachment")
    data["source"] = {"provider": provider, "source_id": source_id}
    data.pop("title")
    data.update(
        {
            "filename": "Roadmap.pdf",
            "mime_type": "application/pdf",
            "size": 482901,
            "sha256": "0" * 64,
            "download_status": "present",
            "parent_id": new_id("page"),
        }
    )
    attachment = parse_entity(data)
    assert attachment.source.source_id == source_id
    assert attachment.source_reference is None


@pytest.mark.parametrize(
    ("status", "download_status"),
    [
        ("PENDING", "missing"),
        ("IN_PROGRESS", "missing"),
        ("ACQUIRED", "present"),
        ("FAILED", "failed"),
        ("UNAVAILABLE", "missing"),
    ],
)
def test_acquisition_status_requires_source_reference(
    status: str,
    download_status: str,
) -> None:
    data = _base("attachment")
    data.update(
        {
            "filename": "roadmap.pdf",
            "mime_type": "application/pdf",
            "size": 482901,
            "sha256": "0" * 64,
            "download_status": download_status,
            "acquisition_status": status,
            "parent_id": new_id("page"),
        }
    )
    if status == "ACQUIRED":
        data["storage_reference"] = "attachments/roadmap.pdf"
    with pytest.raises(ValidationError, match="source_reference"):
        parse_entity(data)


@pytest.mark.parametrize(
    ("status", "download_status"),
    [
        ("PENDING", "missing"),
        ("IN_PROGRESS", "missing"),
        ("ACQUIRED", "present"),
        ("FAILED", "failed"),
        ("UNAVAILABLE", "missing"),
    ],
)
def test_attachment_acquisition_statuses(status: str, download_status: str) -> None:
    data = _base("attachment")
    data.update(
        {
            "filename": "roadmap.pdf",
            "mime_type": "application/pdf",
            "size": 482901,
            "sha256": "0" * 64,
            "parent_id": new_id("page"),
            "source_reference": "notion://attachments/roadmap",
            "download_status": download_status,
            "acquisition_status": status,
        }
    )
    if status == "ACQUIRED":
        data["storage_reference"] = "attachments/roadmap.pdf"
    attachment = parse_entity(data)
    assert attachment.acquisition_status == status
    assert attachment.source_reference == "notion://attachments/roadmap"


def test_attachment_acquired_requires_storage_reference() -> None:
    data = _base("attachment")
    data.update(
        {
            "filename": "roadmap.pdf",
            "source_reference": "notion://attachments/roadmap",
            "acquisition_status": "ACQUIRED",
            "download_status": "present",
            "parent_id": new_id("page"),
        }
    )
    with pytest.raises(ValidationError, match="storage_reference"):
        parse_entity(data)


def test_attachment_source_reference_is_not_filled_from_source_id() -> None:
    data = _base("attachment")
    data.update(
        {
            "filename": "roadmap.pdf",
            "download_status": "present",
            "parent_id": new_id("page"),
        }
    )
    attachment = parse_entity(data)
    assert attachment.source.source_id == "abc123"
    assert attachment.source_reference is None


def test_attachment_failed_retains_source_provenance() -> None:
    data = _base("attachment")
    data.update(
        {
            "filename": "roadmap.pdf",
            "source_reference": "notion://attachments/roadmap",
            "acquisition_status": "FAILED",
            "download_status": "failed",
            "parent_id": new_id("page"),
        }
    )
    attachment = parse_entity(data)
    assert attachment.source.source_id == "abc123"
    assert attachment.source_reference == "notion://attachments/roadmap"


def test_attachment_optional_metadata_may_be_absent() -> None:
    data = _base("attachment")
    data.update(
        {
            "filename": "roadmap.pdf",
            "source_reference": "notion://attachments/roadmap",
            "acquisition_status": "PENDING",
            "download_status": "missing",
            "parent_id": new_id("page"),
        }
    )
    attachment = parse_entity(data)
    assert attachment.mime_type is None
    assert attachment.file_size is None
    assert attachment.checksum is None
    assert attachment.acquired_at is None


def test_attachment_new_metadata_fields_validate() -> None:
    data = _base("attachment")
    data.update(
        {
            "file_name": "roadmap.pdf",
            "media_type": "application/pdf",
            "file_size": 482901,
            "checksum": "A" * 64,
            "source_reference": "notion://attachments/roadmap",
            "original_url": "https://example.com/roadmap.pdf",
            "storage_reference": "attachments/roadmap.pdf",
            "acquired_at": "2026-09-24T12:00:00.000Z",
            "acquisition_status": "ACQUIRED",
            "download_status": "present",
            "parent_id": new_id("page"),
        }
    )
    attachment = parse_entity(data)
    assert attachment.filename == "roadmap.pdf"
    assert attachment.file_name == "roadmap.pdf"
    assert attachment.media_type == "application/pdf"
    assert attachment.file_size == 482901
    assert attachment.checksum == "a" * 64


@pytest.mark.parametrize(
    "extra",
    [
        {"file_name": ""},
        {"file_size": -1},
        {"checksum": "nope"},
        {"acquisition_status": "UNKNOWN"},
        {"acquired_at": "not-a-timestamp"},
    ],
)
def test_attachment_invalid_metadata(extra: dict) -> None:
    data = _base("attachment")
    data.update(
        {
            "filename": "roadmap.pdf",
            "source_reference": "notion://attachments/roadmap",
            "acquisition_status": "PENDING",
            "download_status": "missing",
            "parent_id": new_id("page"),
        }
    )
    data.update(extra)
    with pytest.raises(ValidationError):
        parse_entity(data)


def test_comment_requires_parent() -> None:
    data = _base("comment")
    data.pop("title")
    with pytest.raises(ValidationError):
        parse_entity(data)
