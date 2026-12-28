"""The 19 entity types of PortaD Spec v0.1 (§5.2) and the entity union."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, TypeAdapter, field_validator, model_validator

from .base import PortaDEntity
from .enums import EntityType, is_valid_relation_type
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
    mime_type: str
    size: int = Field(ge=0)
    sha256: str
    download_status: Literal["present", "missing", "skipped", "failed"] = "present"
    parent_id: str  # owning entity (Spec §9)

    @field_validator("sha256")
    @classmethod
    def _sha256_hex(cls, value: str) -> str:
        normalized = value.lower()
        if len(normalized) != 64 or any(c not in "0123456789abcdef" for c in normalized):
            raise ValueError("sha256 must be 64 lowercase hex characters (Spec §9)")
        return normalized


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
