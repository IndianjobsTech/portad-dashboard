"""Manifest tests (Spec §3, §16)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from portad.model import Manifest, ManifestOrigin
from tests.conftest import make_manifest


def test_manifest_round_trip() -> None:
    manifest = make_manifest()
    parsed = Manifest.model_validate_json(manifest.model_dump_json())
    assert parsed.format == "portad"
    assert parsed.version == "0.1"
    assert parsed.source.provider == "notion"
    assert parsed.checksums == "checksums.json"
    assert not parsed.is_legacy


def test_timestamps_serialized_as_utc_z() -> None:
    payload = json.loads(make_manifest().model_dump_json())
    assert payload["created_at"] == "2026-09-28T12:00:00.000Z"
    assert payload["format"] == "portad"


def test_future_spec_version_rejected() -> None:
    with pytest.raises(ValidationError, match="this build supports"):
        Manifest(
            version="0.2",
            created_at=datetime(2026, 9, 28, tzinfo=UTC),
            source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
        )


def test_bad_spec_version_rejected() -> None:
    with pytest.raises(ValidationError, match="MAJOR.MINOR"):
        Manifest(
            version="v0.1",
            created_at=datetime(2026, 9, 28, tzinfo=UTC),
            source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
        )


def test_legacy_openexit_format_parses_with_flag() -> None:
    manifest = make_manifest()
    data = json.loads(manifest.model_dump_json())
    data["format"] = "openexit"
    parsed = Manifest.model_validate(data)
    assert parsed.is_legacy


def test_unknown_format_rejected() -> None:
    data = json.loads(make_manifest().model_dump_json())
    data["format"] = "other"
    with pytest.raises(ValidationError, match="format"):
        Manifest.model_validate(data)


def test_objects_keys_must_be_entity_types() -> None:
    with pytest.raises(ValidationError, match="entity type"):
        Manifest(
            version="0.1",
            created_at=datetime(2026, 9, 28, tzinfo=UTC),
            source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
            objects={"unicorn": 1},
        )


def test_negative_counts_rejected() -> None:
    with pytest.raises(ValidationError, match="> 0"):
        Manifest(
            version="0.1",
            created_at=datetime(2026, 9, 28, tzinfo=UTC),
            source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
            objects={"page": -1},
        )


def test_zero_counts_rejected() -> None:
    with pytest.raises(ValidationError, match="> 0"):
        Manifest(
            version="0.1",
            created_at=datetime(2026, 9, 28, tzinfo=UTC),
            source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
            objects={"page": 0},
        )


def test_positive_counts_accepted() -> None:
    manifest = Manifest(
        version="0.1",
        created_at=datetime(2026, 9, 28, tzinfo=UTC),
        source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
        objects={"page": 1},
    )
    assert manifest.objects == {"page": 1}


def test_omitted_entity_types_are_valid() -> None:
    manifest = Manifest(
        version="0.1",
        created_at=datetime(2026, 9, 28, tzinfo=UTC),
        source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
    )
    assert manifest.objects == {}
