"""Closed vocabularies defined by PortaD Spec v0.1."""

from __future__ import annotations

from enum import StrEnum


class EntityType(StrEnum):
    """Entity type closed set (Spec §5.2). New types require a PDEP."""

    WORKSPACE = "workspace"
    USER = "user"
    TEAM = "team"
    FOLDER = "folder"
    PROJECT = "project"
    COLLECTION = "collection"
    PAGE = "page"
    DOCUMENT = "document"
    DATABASE = "database"
    DATABASE_RECORD = "database_record"
    TASK = "task"
    COMMENT = "comment"
    ATTACHMENT = "attachment"
    TAG = "tag"
    RELATION = "relation"
    CUSTOM_FIELD = "custom_field"
    ACTIVITY = "activity"
    PERMISSION = "permission"
    EXTERNAL_REFERENCE = "external_reference"


class CompatibilityClass(StrEnum):
    """Migration outcome classification (Spec §13)."""

    PRESERVED = "preserved"
    TRANSFORMED = "transformed"
    UNSUPPORTED = "unsupported"
    FAILED = "failed"


class DownloadStatus(StrEnum):
    """Attachment download status (Spec §9)."""

    PRESENT = "present"
    MISSING = "missing"
    SKIPPED = "skipped"
    FAILED = "failed"


class AttachmentAcquisitionStatus(StrEnum):
    """Attachment acquisition lifecycle, independent of legacy download status."""

    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    ACQUIRED = "ACQUIRED"
    FAILED = "FAILED"
    UNAVAILABLE = "UNAVAILABLE"


class RelationType(StrEnum):
    """Core relation vocabulary (Spec §6.1)."""

    BELONGS_TO = "belongs_to"
    CONTAINS = "contains"
    PARENT_OF = "parent_of"
    MEMBER_OF = "member_of"
    ASSIGNED_TO = "assigned_to"
    COMMENTS_ON = "comments_on"
    ATTACHED_TO = "attached_to"
    REFERENCES = "references"
    TAGS = "tags"
    MENTIONS = "mentions"


CUSTOM_RELATION_PREFIX = "custom:"


def is_valid_relation_type(value: str) -> bool:
    """Core vocabulary or a ``custom:``-prefixed extension (Spec §6.1)."""
    if value.startswith(CUSTOM_RELATION_PREFIX):
        return len(value) > len(CUSTOM_RELATION_PREFIX)
    return value in {member.value for member in RelationType}


class AdapterDirection(StrEnum):
    SOURCE = "source"
    TARGET = "target"
