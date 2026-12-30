"""Base entity shape and source provenance (Spec §4–§5.1)."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .ids import is_valid_id
from .timestamps import RFC3339UTC

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_ADAPTER_RE = re.compile(r"^[a-z0-9_-]+@\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")


class SourceRef(BaseModel):
    """Required provenance on every entity (Spec §4.2) — the traceability anchor."""

    provider: str
    source_id: str = Field(min_length=1)
    adapter: str | None = None
    exported_at: RFC3339UTC | None = None

    @field_validator("provider")
    @classmethod
    def _provider_slug(cls, value: str) -> str:
        if not _SLUG_RE.match(value):
            raise ValueError("provider must be a lowercase slug (e.g. 'notion')")
        return value

    @field_validator("source_id")
    @classmethod
    def _non_empty_source_id(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("source_id must be a non-empty provider identifier (Spec §4.2)")
        return value

    @field_validator("adapter")
    @classmethod
    def _adapter_version(cls, value: str | None) -> str | None:
        if value is not None and not _ADAPTER_RE.match(value):
            raise ValueError("adapter must look like 'name@semver' (e.g. 'notion@0.1.0')")
        return value

    @field_validator("exported_at", mode="before")
    @classmethod
    def _naive_exported_at_as_utc(cls, value: object) -> object:
        return _ensure_utc(value)


def _ensure_utc(value: object) -> object:
    """Naive datetimes are treated as UTC (writers MUST emit Z — Spec §7).

    Runs in ``mode="before"``, so it must pass non-datetime values through
    untouched for pydantic to parse them.
    """
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


class PortaDEntity(BaseModel):
    """Every entity in a PortaD package carries these fields (Spec §5.1)."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    title: str = ""
    created_at: RFC3339UTC
    updated_at: RFC3339UTC
    source: SourceRef
    parent_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    custom_fields: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def _naive_as_utc(cls, value: object) -> object:
        return _ensure_utc(value)

    @model_validator(mode="after")
    def _check_id_and_timestamps(self) -> PortaDEntity:
        entity_type = getattr(self, "type", None)
        if entity_type is not None:
            raw = entity_type.value if hasattr(entity_type, "value") else str(entity_type)
            if not is_valid_id(raw, self.id):
                raise ValueError(f"id must match '{raw}_<26-char ULID>' (Spec §4.1)")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at must be >= created_at (Spec §7)")
        return self
