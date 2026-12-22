"""Mapping engine tests: rules loading, compatibility plan, report (Spec §13)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from portad.adapters.notion import NotionAdapter
from portad.mapping import MappingNotFound, build_plan, load_mapping
from portad.model import CompatibilityClass, Manifest, ManifestOrigin, Producer
from portad.storage import PackageWriter, load_entities


def test_load_notion_huly_rules() -> None:
    mapping = load_mapping("notion", "huly")
    assert mapping.source == "notion"
    assert mapping.target == "huly"
    assert mapping.entity_map["database_record"] == "issue"
    assert mapping.status_map["Doing"] == "In Progress"
    assert mapping.default_issue_status == "Backlog"
    assert mapping.unsupported_property_types == ["rollup", "button"]
    assert "custom:owner" in mapping.assignee_relations


def test_unknown_pair_falls_back_to_target_defaults() -> None:
    mapping = load_mapping("jira", "huly")
    assert mapping.source == "jira"
    assert mapping.target == "huly"
    assert mapping.entity_map["database_record"] == "issue"
    assert mapping.default_issue_status == "Backlog"


def test_unknown_target_still_raises() -> None:
    with pytest.raises(MappingNotFound, match="notion -> jira"):
        load_mapping("notion", "jira")


def _package_with(root: Path, entities: list[dict]) -> list[tuple[str, dict]]:
    writer = PackageWriter(root)
    writer.create()
    writer.write_json("entities.json", entities)
    writer.write_manifest(
        Manifest(
            version="0.1",
            created_at=datetime(2026, 9, 28, tzinfo=UTC),
            producer=Producer(tool="portad", version="0.1.0"),
            source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
            objects={},
        )
    )
    writer.write_checksums()
    return load_entities(root).entities


def _base(entity_type: str, entity_id: str, **extra) -> dict:
    data = {
        "id": entity_id,
        "type": entity_type,
        "title": extra.pop("title", "T"),
        "created_at": "2026-09-24T10:00:00.000Z",
        "updated_at": "2026-09-24T12:00:00.000Z",
        "source": {"provider": "notion", "source_id": "x"},
    }
    data.update(extra)
    return data


def test_unsupported_status_value_is_classified(tmp_path: Path) -> None:
    record = _base(
        "database_record",
        "database_record_01K3Z8Q9M4T2W7X0B5N6VJH1YA",
        title="Blocked row",
        database_id="database_01K3Z8Q9M4T2W7X0B5N6VJH1YB",
        custom_fields=[{"name": "Status", "type": "select", "value": "Blocked"}],
    )
    entities = _package_with(tmp_path / "p.portad", [record])
    plan = build_plan(entities, load_mapping("notion", "huly"))

    outcome = plan.outcomes[0]
    assert outcome.compat is CompatibilityClass.UNSUPPORTED
    assert "no Huly equivalent" in outcome.reason
    fields = plan.issue_fields[record["id"]]
    assert fields.status == "Backlog"  # falls back to the documented default
    assert any("Blocked" in warning for warning in plan.warnings)


def test_mapped_status_is_transformed_and_identity_preserved(tmp_path: Path) -> None:
    doing = _base(
        "database_record",
        "database_record_01K3Z8Q9M4T2W7X0B5N6VJH1YC",
        title="Doing row",
        database_id="database_01K3Z8Q9M4T2W7X0B5N6VJH1YB",
        custom_fields=[{"name": "Status", "type": "select", "value": "Doing"}],
    )
    backlog = _base(
        "database_record",
        "database_record_01K3Z8Q9M4T2W7X0B5N6VJH1YD",
        title="Backlog row",
        database_id="database_01K3Z8Q9M4T2W7X0B5N6VJH1YB",
        custom_fields=[{"name": "Status", "type": "select", "value": "Backlog"}],
    )
    entities = _package_with(tmp_path / "p.portad", [doing, backlog])
    plan = build_plan(entities, load_mapping("notion", "huly"))

    doing_fields = plan.issue_fields[doing["id"]]
    assert doing_fields.status == "In Progress"
    assert doing_fields.status_compat is CompatibilityClass.TRANSFORMED
    backlog_fields = plan.issue_fields[backlog["id"]]
    assert backlog_fields.status == "Backlog"
    assert backlog_fields.status_compat is CompatibilityClass.PRESERVED


def test_assignee_resolved_from_owner_relation(tmp_path: Path) -> None:
    user = _base("user", "user_01K3Z8Q9M4T2W7X0B5N6VJH1YE", title="Alice Smith")
    record = _base(
        "database_record",
        "database_record_01K3Z8Q9M4T2W7X0B5N6VJH1YF",
        title="Assigned row",
        database_id="database_01K3Z8Q9M4T2W7X0B5N6VJH1YB",
        custom_fields=[],
    )
    relation = _base(
        "relation",
        "relation_01K3Z8Q9M4T2W7X0B5N6VJH1YG",
        title="",
        **{
            "from": record["id"],
            "to": user["id"],
            "relation_type": "custom:owner",
        },
    )
    entities = _package_with(tmp_path / "p.portad", [user, record, relation])
    plan = build_plan(entities, load_mapping("notion", "huly"))

    fields = plan.issue_fields[record["id"]]
    assert fields.assignee == "Alice Smith"
    assert any("full name" in warning for warning in plan.warnings)


def test_report_shape(tmp_path: Path) -> None:
    page = _base("page", "page_01K3Z8Q9M4T2W7X0B5N6VJH1YH", parent_id=None)
    tag = _base("tag", "tag_01K3Z8Q9M4T2W7X0B5N6VJH1YI", title="Label")
    entities = _package_with(tmp_path / "p.portad", [page, tag])
    report = build_plan(entities, load_mapping("notion", "huly")).to_report()

    assert report["report_type"] == "migration_readiness"
    assert report["source"] == "notion"
    assert report["target"] == "huly"
    assert report["objects_total"] == 2
    assert report["classes"] == {
        "preserved": 1,
        "transformed": 0,
        "unsupported": 1,
        "failed": 0,
    }
    assert report["by_type"]["page"]["preserved"] == 1
    assert report["by_type"]["tag"]["unsupported"] == 1
    assert report["generated_at"].endswith("Z")
    assert any("labels" in warning for warning in report["warnings"])


def test_property_compatibility_requires_target_rule(tmp_path: Path) -> None:
    database = _base(
        "database",
        "database_01K3Z8Q9M4T2W7X0B5N6VJH1YK",
        metadata={
            "notion:unsupported_properties": {
                "Risk": {
                    "id": "rsk",
                    "type": "rollup",
                    "rollup": None,
                }
            }
        },
    )
    entities = _package_with(tmp_path / "p.portad", [database])

    mapping = load_mapping("notion", "huly")
    mapping.rules.pop("unsupported_property_types")

    plan = build_plan(entities, mapping)
    report = plan.to_report()

    assert report["property_compatibility"] == []
    assert not any("Risk" in warning for warning in report["warnings"])


def test_plan_matches_notion_fixture_export(notion_client, tmp_path: Path) -> None:
    writer = PackageWriter(tmp_path / "src.portad")
    writer.create()
    NotionAdapter(notion_client).export({"attachments": True}, writer)
    loaded = load_entities(tmp_path / "src.portad")
    assert not loaded.problems

    plan = build_plan(loaded.entities, load_mapping("notion", "huly"))
    classes = dict(plan.classes)
    # workspace + 2 pages + database preserved; record/users/attachment
    # transformed; tags + relations unsupported.
    assert classes["preserved"] == 4
    assert classes["transformed"] == 4
    assert classes["unsupported"] == 5
    assert classes["failed"] == 0
    report = plan.to_report()
    assert len(report["property_compatibility"]) == 1

    property_report = report["property_compatibility"][0]
    assert property_report["property"] == "Risk"
    assert property_report["property_type"] == "rollup"
    assert property_report["source"] == "notion"
    assert property_report["target"] == "huly"
    assert property_report["classification"] == "unsupported"
    assert property_report["source_definition"] == {
        "id": "rsk",
        "type": "rollup",
        "rollup": None,
    }
    assert "no supported huly equivalent" in property_report["reason"]
    assert any("Risk" in warning for warning in report["warnings"])
