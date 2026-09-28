"""Manifest model (Spec §3) and spec-version gating (Spec §16.2)."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field, field_validator, model_validator

from .enums import EntityType
from .timestamps import RFC3339UTC

#: Highest spec version this build implements (Spec §16.2)
SUPPORTED_SPEC_VERSION = (0, 1)

_VERSION_RE = re.compile(r"^(\d+)\.(\d+)$")


def parse_spec_version(value: str) -> tuple[int, int] | None:
    match = _VERSION_RE.match(value)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


class Producer(BaseModel):
    tool: str = "portad"
    version: str | None = None


class ManifestOrigin(BaseModel):
    """Package-level origin (Spec §3.2): adapter is MUST here, unlike entity provenance."""

    provider: str
    adapter: str


class TargetRef(BaseModel):
    provider: str
    adapter: str | None = None


class Manifest(BaseModel):
    """``manifest.json`` — exactly one per package (Spec §3)."""

    format: str = "portad"
    version: str
    created_at: RFC3339UTC
    producer: Producer = Field(default_factory=Producer)
    source: ManifestOrigin
    target: TargetRef | None = None
    objects: dict[str, int] = Field(default_factory=dict)
    checksums: str = "checksums.json"
    spec_compatible: list[str] = Field(default_factory=list)

    @property
    def is_legacy(self) -> bool:
        """True for pre-rename ``openexit`` packages (Spec §16.3)."""
        return self.format == "openexit"

    @field_validator("format")
    @classmethod
    def _known_format(cls, value: str) -> str:
        if value not in ("portad", "openexit"):
            raise ValueError("format must be 'portad' (or 'openexit' during 0.x — Spec §16.3)")
        return value

    @field_validator("objects")
    @classmethod
    def _counts(cls, value: dict[str, int]) -> dict[str, int]:
        known = {member.value for member in EntityType}
        for key, count in value.items():
            if key not in known:
                raise ValueError(f"objects key '{key}' is not a Spec §5.2 entity type")
            if count < 0:
                raise ValueError(f"objects['{key}'] must be >= 0")
        return value

    @field_validator("spec_compatible")
    @classmethod
    def _versions(cls, value: list[str]) -> list[str]:
        for item in value:
            if parse_spec_version(item) is None:
                raise ValueError(f"spec_compatible entry '{item}' is not MAJOR.MINOR")
        return value

    @model_validator(mode="after")
    def _version_gate(self) -> Manifest:
        parsed = parse_spec_version(self.version)
        if parsed is None:
            raise ValueError("version must be MAJOR.MINOR (e.g. '0.1')")
        if parsed > SUPPORTED_SPEC_VERSION:
            raise ValueError(
                f"package targets PortaD spec {self.version}; this build supports "
                f"{SUPPORTED_SPEC_VERSION[0]}.{SUPPORTED_SPEC_VERSION[1]} (Spec §16.2)"
            )
        return self
