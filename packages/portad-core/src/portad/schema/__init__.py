"""JSON Schema exports derived from the Pydantic models (Spec §3, §5)."""

from __future__ import annotations

from typing import Any

from portad.model import Manifest

SCHEMA_ID = "https://portad.dev/schema/v0.1"


def manifest_schema() -> dict[str, Any]:
    """JSON Schema for ``manifest.json`` (Spec §3)."""
    schema = Manifest.model_json_schema(by_alias=True)
    schema["$id"] = f"{SCHEMA_ID}/manifest.json"
    return schema
