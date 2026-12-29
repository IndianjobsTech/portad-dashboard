"""The 19 entity types of PortaD Spec v0.1 (§5.2) and the entity union."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, TypeAdapter, field_validator, model_validator

from .base import PortaDEntity
from .enums import (
    AttachmentAcquisitionStatus,
    DownloadStatus,
    EntityType,
    is_valid_relation_type,
)
from .richtext import PortableContent
from .timestamps import RFC3339UTC


def _naive_utc(value: object) -> object:
    """Naive timestamps are treated as UTC (Spec §7).

    ``mode="before"`` hook: strings pass through for pydantic to parse.
    """
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


class CustomField(PortaDEntity):
    type: Literal["custom_field"] = "custom_field"
    name: str
    field_type: Literal[
        "text",
        "number",
        "select",
        "multi_select",
        "checkbox",
        "date",
        "url",
        "email",
        "person",
        "relation",
        "formula",
    ]
    options: list[str] = Field(default_factory=list)


class UnsupportedCustomField(BaseModel):
    """Preserves a source property that has no neutral field mapping."""

    type: Literal["unsupported_custom_field"] = "unsupported_custom_field"
    name: str
    source_provider: str
    source_type: str | None = None
    source_definition: dict[str, Any]


class Workspace(PortaDEntity):
    type: Literal["workspace"] = "workspace"

    @model_validator(mode="after")
    def _root(self) -> Workspace:
        if self.parent_id is not None:
            raise ValueError("workspace MUST have parent_id = null (Spec §5.3)")
        return self


class User(PortaDEntity):
    type: Literal["user"] = "user"
    email: str | None = None  # SHOULD be present unless the source redacts it


class Team(PortaDEntity):
    type: Literal["team"] = "team"
    member_ids: list[str] = Field(default_factory=list)


class Folder(PortaDEntity):
    type: Literal["folder"] = "folder"


class Project(PortaDEntity):
    type: Literal["project"] = "project"


class Collection(PortaDEntity):
    type: Literal["collection"] = "collection"


class Document(PortaDEntity):
    type: Literal["document"] = "document"
    content: PortableContent | None = None


class Page(PortaDEntity):
    type: Literal["page"] = "page"
    content: PortableContent | None = None


class Database(PortaDEntity):
    type: Literal["database"] = "database"
    # Serialized as "schema" via alias (BaseModel.schema shadows the builtin name).
    # Required by Spec §5.3 — present even when empty; holds the database's
    # custom fields.
    schema_: list[CustomField | UnsupportedCustomField] = Field(alias="schema")


class DatabaseRecord(PortaDEntity):
    type: Literal["database_record"] = "database_record"
    database_id: str
    # Record pages carry block content in Notion; Spec §5.1 allows type-specific
    # additions.
    content: PortableContent | None = None


class Task(PortaDEntity):
    type: Literal["task"] = "task"
    status: str | None = None
    assignee_ids: list[str] = Field(default_factory=list)
    due_at: RFC3339UTC | None = None

    @field_validator("due_at", mode="before")
    @classmethod
    def _naive_due(cls, value: object) -> object:
        return _naive_utc(value)


class Comment(PortaDEntity):
    type: Literal["comment"] = "comment"
    parent_id: str  # MUST point at the commented-on object (Spec §5.3)
    thread_id: str | None = None


class Attachment(PortaDEntity):
    type: Literal["attachment"] = "attachment"
    filename: str
    file_name: str | None = None
    mime_type: str | None = None
    media_type: str | None = None
    size: int | None = Field(default=None, ge=0)
    file_size: int | None = Field(default=None, ge=0)
    sha256: str | None = None
    checksum: str | None = None
    source_reference: str | None = None
    original_url: str | None = None
    storage_reference: str | None = None
    acquired_at: RFC3339UTC | None = None
    # Optional so legacy package attachments without Issue #122 metadata remain readable.
    # Newly constructed/adapted records must populate one of the five enum values.
    acquisition_status: AttachmentAcquisitionStatus | None = None
    download_status: DownloadStatus = DownloadStatus.PRESENT
    parent_id: str  # owning entity (Spec §9)

    @model_validator(mode="before")
    @classmethod
    def _compatibility_fields(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        data = dict(value)

        if "file_name" not in data and "filename" in data:
            data["file_name"] = data["filename"]
        if "filename" not in data and "file_name" in data:
            data["filename"] = data["file_name"]
        if "media_type" not in data and "mime_type" in data:
            data["media_type"] = data["mime_type"]
        if "mime_type" not in data and "media_type" in data:
            data["mime_type"] = data["media_type"]
        if "file_size" not in data and "size" in data:
            data["file_size"] = data["size"]
        if "size" not in data and "file_size" in data:
            data["size"] = data["file_size"]
        if "checksum" not in data and "sha256" in data:
            data["checksum"] = data["sha256"]
        if "sha256" not in data and "checksum" in data:
            data["sha256"] = data["checksum"]

        if "download_status" not in data:
            if "acquisition_status" in data:
                data["download_status"] = {
                    "PENDING": "missing",
                    "IN_PROGRESS": "missing",
                    "ACQUIRED": "present",
                    "FAILED": "failed",
                    "UNAVAILABLE": "missing",
                }[str(data["acquisition_status"])]
            else:
                data["download_status"] = "present"

        return data

    @field_validator("filename", "file_name", "source_reference", "storage_reference")
    @classmethod
    def _required_text(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("must be a non-empty string")
        return value

    @field_validator("sha256", "checksum")
    @classmethod
    def _sha256_hex(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.lower()
        if len(normalized) != 64 or any(c not in "0123456789abcdef" for c in normalized):
            raise ValueError("sha256 must be 64 lowercase hex characters (Spec §9)")
        return normalized

    @field_validator("acquired_at", mode="before")
    @classmethod
    def _naive_acquired(cls, value: object) -> object:
        return _naive_utc(value)

    @model_validator(mode="after")
    def _check_attachment_metadata(self) -> Attachment:
        if not self.filename.strip():
            raise ValueError("filename must be a non-empty string")
        if self.file_name is not None and self.file_name != self.filename:
            raise ValueError("file_name and filename must match")
        if (
            self.media_type is not None
            and self.mime_type is not None
            and self.media_type != self.mime_type
        ):
            raise ValueError("media_type and mime_type must match")
        if self.file_size is not None and self.size is not None and self.file_size != self.size:
            raise ValueError("file_size and size must match")
        if self.checksum is not None and self.sha256 is not None and self.checksum != self.sha256:
            raise ValueError("checksum and sha256 must match")

        if self.source.source_id is None or not self.source.source_id.strip():
            raise ValueError("source.source_id must be a non-empty original source identifier")
        if self.acquisition_status is not None:
            if self.source_reference is None or not self.source_reference.strip():
                raise ValueError("source_reference is required for acquisition_status")

        if self.acquisition_status == AttachmentAcquisitionStatus.ACQUIRED:
            if self.storage_reference is None or not self.storage_reference.strip():
                raise ValueError("ACQUIRED attachment must have a storage_reference")
        elif self.acquired_at is not None:
            raise ValueError("acquired_at is only valid for ACQUIRED attachments")

        if self.acquisition_status is not None:
            legacy = {
                AttachmentAcquisitionStatus.PENDING: {DownloadStatus.MISSING},
                AttachmentAcquisitionStatus.IN_PROGRESS: {DownloadStatus.MISSING},
                AttachmentAcquisitionStatus.ACQUIRED: {DownloadStatus.PRESENT},
                AttachmentAcquisitionStatus.FAILED: {DownloadStatus.FAILED},
                AttachmentAcquisitionStatus.UNAVAILABLE: {
                    DownloadStatus.MISSING,
                    DownloadStatus.SKIPPED,
                },
            }
            if self.download_status not in legacy[self.acquisition_status]:
                raise ValueError("acquisition_status and download_status are contradictory")

        return self


class Tag(PortaDEntity):
    type: Literal["tag"] = "tag"
    color: str | None = None


class Relation(PortaDEntity):
    type: Literal["relation"] = "relation"
    from_: str = Field(alias="from")
    to: str
    relation_type: str

    @field_validator("from_", "to")
    @classmethod
    def _non_empty_endpoints(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("relation endpoints must be non-empty entity IDs (Spec §6)")
        return value

    @field_validator("relation_type")
    @classmethod
    def _vocabulary(cls, value: str) -> str:
        if not is_valid_relation_type(value):
            raise ValueError("relation_type must be core vocabulary or 'custom:...' (Spec §6.1)")
        return value


class Activity(PortaDEntity):
    type: Literal["activity"] = "activity"
    actor_id: str
    target_id: str
    action: str


class Permission(PortaDEntity):
    type: Literal["permission"] = "permission"
    subject: str
    object: str
    role: str
    access: str


class ExternalReference(PortaDEntity):
    type: Literal["external_reference"] = "external_reference"
    url: str


AnyEntity = Annotated[
    Workspace
    | User
    | Team
    | Folder
    | Project
    | Collection
    | Page
    | Document
    | Database
    | DatabaseRecord
    | Task
    | Comment
    | Attachment
    | Tag
    | Relation
    | CustomField
    | Activity
    | Permission
    | ExternalReference,
    Field(discriminator="type"),
]

_entity_adapter: TypeAdapter[AnyEntity] = TypeAdapter(AnyEntity)


def parse_entity(data: dict[str, Any]) -> PortaDEntity:
    """Parse any Spec §5.2 entity from a plain dict (discriminated on ``type``)."""
    return _entity_adapter.validate_python(data)


__all__ = [
    "Activity",
    "AnyEntity",
    "Attachment",
    "Collection",
    "Comment",
    "CustomField",
    "UnsupportedCustomField",
    "Database",
    "DatabaseRecord",
    "Document",
    "EntityType",
    "ExternalReference",
    "Folder",
    "Page",
    "Permission",
    "PortaDEntity",
    "Project",
    "Relation",
    "Tag",
    "Task",
    "Team",
    "User",
    "Workspace",
    "parse_entity",
]
