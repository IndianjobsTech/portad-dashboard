"""Validation tests for neutral entity model golden fixtures (Spec §5.2 & §8)."""

from __future__ import annotations

import json
from pathlib import Path

from portad.model import EntityType, parse_entity
from portad.validation.structural import check_references

FIXTURE_PATH = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "neutral"
    / "minimum-entity-model"
    / "entities.json"
)


def test_minimum_neutral_entity_fixture_parses_and_covers_all_types() -> None:
    raw_entities = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    assert isinstance(raw_entities, list)
    assert len(raw_entities) >= len(EntityType)

    parsed = [parse_entity(item) for item in raw_entities]
    present_types = {entity.type for entity in parsed}
    expected_types = {member.value for member in EntityType}

    assert present_types == expected_types
    ids = [item["id"] for item in raw_entities]
    assert len(ids) == len(set(ids))
    assert all(item["source"]["source_id"].strip() for item in raw_entities)
    assert [entity.source.source_id for entity in parsed] == [
        item["source"]["source_id"] for item in raw_entities
    ]

    standalone_comment = next(
        item for item in raw_entities if item["type"] == "comment"
    )
    assert "thread_id" not in standalone_comment

    checked_count, issues = check_references([("entities.json", item) for item in raw_entities])
    assert checked_count > 0
    assert issues == []
