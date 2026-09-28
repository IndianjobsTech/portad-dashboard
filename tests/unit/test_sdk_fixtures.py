"""Adapter SDK fixtures framework (M8) — synthetic, deterministic, valid."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from portad.adapters.huly import HulyAdapter
from portad.adapters.sdk import (
    SyntheticWorkspace,
    assert_valid_package,
    load_ids,
    write_package,
)
from portad.model import EntityType, parse_entity
from portad.storage import PackageWriter


def test_write_package_produces_a_valid_package(tmp_path: Path) -> None:
    package = write_package(tmp_path / "demo.portad")

    report = assert_valid_package(package)
    assert "manifest object counts match files" in report.checks
    assert any("checksums verified" in check for check in report.checks)
    assert any("references resolved" in check for check in report.checks)
    assert len(load_ids(package)) == 11


def test_fixture_covers_every_relationship_level(tmp_path: Path) -> None:
    workspace = SyntheticWorkspace()
    counts = workspace.counts()

    # hierarchy (pages), database + records, tag, relation, attachment, users
    assert counts["workspace"] == 1
    assert counts["user"] == 2
    assert counts["database"] == 1
    assert counts["database_record"] == 2
    assert counts["page"] == 2
    assert counts["tag"] == 1
    assert counts["relation"] == 1
    assert counts["attachment"] == 1
    package = write_package(tmp_path / "demo.portad", workspace)
    payload = workspace.entity_id("attachment", "att-1")
    assert (package / "attachments" / f"{payload}.pdf").is_file()


def test_fixture_ids_are_deterministic_and_seed_scoped() -> None:
    same_seed = SyntheticWorkspace(seed="demo")
    other_seed = SyntheticWorkspace(seed="other")

    assert [e["id"] for e in same_seed.entities()] == [
        e["id"] for e in SyntheticWorkspace(seed="demo").entities()
    ]
    assert {e["id"] for e in same_seed.entities()}.isdisjoint(
        e["id"] for e in other_seed.entities()
    )


def test_every_fixture_entity_parses_to_a_spec_type() -> None:
    parsed = [parse_entity(raw) for raw in SyntheticWorkspace().entities()]

    assert {type(entity).__name__ for entity in parsed} >= {
        "Workspace",
        "User",
        "Database",
        "DatabaseRecord",
        "Page",
        "Tag",
        "Relation",
        "Attachment",
    }
    assert all(entity.source.source_id for entity in parsed)


def test_fixture_manifest_carries_the_provider(tmp_path: Path) -> None:
    package = write_package(tmp_path / "acme.portad", SyntheticWorkspace("acme"))

    manifest = json.loads((package / "manifest.json").read_text(encoding="utf-8"))

    assert manifest["source"] == {"provider": "acme", "adapter": "acme@0.1.0"}
    assert manifest["format"] == "portad"
    assert set(manifest["objects"]) <= {member.value for member in EntityType}


def test_assert_valid_package_explains_failures(tmp_path: Path) -> None:
    package = write_package(tmp_path / "demo.portad")
    entities = json.loads((package / "entities.json").read_text(encoding="utf-8"))
    entities[0]["title"] = "Renamed after checksums were written"
    PackageWriter(package).write_json("entities.json", entities)

    with pytest.raises(AssertionError) as excinfo:
        assert_valid_package(package)

    assert "INTEGRITY" in str(excinfo.value)


def test_fixture_accepts_a_custom_provider_slug() -> None:
    entities = SyntheticWorkspace("my-tool", seed="v1").entities()

    assert all(entity["source"]["provider"] == "my-tool" for entity in entities)
    assert all(entity["source"]["adapter"] == "my-tool@0.1.0" for entity in entities)


def test_fixture_package_imports_into_huly(tmp_path: Path) -> None:
    """DoD 6.5: the synthetic workspace migrates to a second system."""
    package = write_package(tmp_path / "fixture.portad")
    summary = HulyAdapter().import_data(package, tmp_path / "workspace")

    assert summary["files_written"] > 0
    report = json.loads(
        (tmp_path / "workspace" / "portad-import-report.json").read_text(encoding="utf-8")
    )
    assert report["report_type"] == "migration_import"
    assert report["source"] == "fixture"
    assert report["artifacts"], "artifacts must be recorded for verification"
    assert not any("payload missing" in warning for warning in summary["warnings"])
    assert list((tmp_path / "workspace").rglob("spec-preview.pdf")), (
        "the attachment payload must land in the target workspace"
    )
