"""Migration verification (Spec §15 level 5) and round-trip tests (Spec §37)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import yaml

from portad.adapters.huly import HulyAdapter, read_workspace
from portad.adapters.notion import NotionAdapter
from portad.core import diff_packages
from portad.model import Manifest, ManifestOrigin, Producer
from portad.storage import PackageWriter
from portad.validation import validate_package


def _pipeline(notion_client, tmp_path: Path) -> tuple[Path, Path]:
    package = tmp_path / "src.portad"
    writer = PackageWriter(package)
    writer.create()
    NotionAdapter(notion_client).export({"attachments": True}, writer)
    workspace = tmp_path / "workspace"
    HulyAdapter().import_data(package, workspace)
    return package, workspace


# --- verification -----------------------------------------------------------


def test_verify_passes_after_import(notion_client, tmp_path: Path) -> None:
    package, workspace = _pipeline(notion_client, tmp_path)
    result = HulyAdapter().verify(package, workspace)

    assert result["ok"], result["errors"]
    assert result["expected"] == 6  # workspace + project + 2 docs + issue + attachment
    assert result["present"] == 6
    assert any("artifacts present" in check for check in result["checks"])
    assert any("titles match" in check for check in result["checks"])
    assert any("checksums verified" in check for check in result["checks"])


def test_verify_requires_import_report(notion_client, tmp_path: Path) -> None:
    package, _ = _pipeline(notion_client, tmp_path)
    empty = tmp_path / "nothing"
    empty.mkdir()
    result = HulyAdapter().verify(package, empty)
    assert not result["ok"]
    assert any("import report not found" in error for error in result["errors"])


def test_verify_detects_deleted_artifact(notion_client, tmp_path: Path) -> None:
    package, workspace = _pipeline(notion_client, tmp_path)
    (workspace / "Tasks" / "1.Ship export.md").unlink()
    result = HulyAdapter().verify(package, workspace)
    assert not result["ok"]
    assert any("missing artifact" in error for error in result["errors"])


def test_verify_detects_tampered_attachment(notion_client, tmp_path: Path) -> None:
    package, workspace = _pipeline(notion_client, tmp_path)
    copied = workspace / "Notion Workspace" / "files" / "Roadmap.pdf"
    copied.write_bytes(copied.read_bytes() + b"tampered")
    result = HulyAdapter().verify(package, workspace)
    assert not result["ok"]
    assert any("checksum mismatch" in error for error in result["errors"])


def test_verify_detects_retitle(notion_client, tmp_path: Path) -> None:
    package, workspace = _pipeline(notion_client, tmp_path)
    issue = workspace / "Tasks" / "1.Ship export.md"
    text = issue.read_text(encoding="utf-8")
    issue.write_text(text.replace("title: Ship export", "title: Something else"), "utf-8")
    result = HulyAdapter().verify(package, workspace)
    assert not result["ok"]
    assert any("title mismatch" in error for error in result["errors"])


def test_verify_no_warnings_on_clean_pipeline(notion_client, tmp_path: Path) -> None:
    package, workspace = _pipeline(notion_client, tmp_path)
    result = HulyAdapter().verify(package, workspace)
    # No FAILED outcomes in the fixture pipeline → nothing skipped silently.
    assert result["warnings"] == []


# --- round trip -------------------------------------------------------------


def _roundtrip_package(entities: list[dict], root: Path) -> Path:
    counts: dict[str, int] = {}
    for entity in entities:
        counts[entity["type"]] = counts.get(entity["type"], 0) + 1
    writer = PackageWriter(root)
    writer.create()
    writer.write_json("entities.json", entities)
    writer.write_manifest(
        Manifest(
            version="0.1",
            created_at=datetime(2026, 9, 28, tzinfo=UTC),
            producer=Producer(tool="portad", version="0.1.0"),
            source=ManifestOrigin(provider="huly", adapter="huly@0.1.0"),
            objects=counts,
        )
    )
    writer.write_checksums()
    return root


def test_roundtrip_package_validates(notion_client, tmp_path: Path) -> None:
    package, workspace = _pipeline(notion_client, tmp_path)
    entities = read_workspace(workspace)
    roundtrip = _roundtrip_package(entities, tmp_path / "roundtrip.portad")

    report = validate_package(roundtrip)
    assert report.ok, [issue.message for issue in report.errors]

    types = {entity["type"] for entity in entities}
    assert {"workspace", "database", "database_record", "page", "attachment"} <= types


def test_roundtrip_diff_measures_portability(notion_client, tmp_path: Path) -> None:
    """Source -> PortaD -> Huly -> PortaD -> diff (Spec §37)."""
    package, workspace = _pipeline(notion_client, tmp_path)
    entities = read_workspace(workspace)
    roundtrip = _roundtrip_package(entities, tmp_path / "roundtrip.portad")

    result = diff_packages(package, roundtrip, match="title")

    # Nothing invented: every round-trip entity had a source counterpart.
    assert result.added == {}
    # Exactly what Huly's UIF cannot carry is gone: the extra user, labels,
    # and cross-link relations (mirrors the transform warnings).
    assert result.deleted == {"user": 1, "tag": 2, "relation": 2}
    # Everything that survived differs in provenance (different provider).
    assert result.unchanged == {}
    for entity_type in (
        "workspace",
        "database",
        "database_record",
        "page",
        "attachment",
        "user",
        "relation",
    ):
        assert entity_type in result.modified, entity_type


def test_roundtrip_preserves_titles_and_status(notion_client, tmp_path: Path) -> None:
    package, workspace = _pipeline(notion_client, tmp_path)
    entities = read_workspace(workspace)

    titles = {(e["type"], e["title"]) for e in entities}
    assert ("page", "Project Roadmap") in titles
    assert ("page", "Milestones") in titles
    assert ("database_record", "Ship export") in titles
    assert ("database", "Tasks") in titles

    record = next(e for e in entities if e["type"] == "database_record")
    status = next(
        field for field in record["custom_fields"] if field["name"] == "Status"
    )
    assert status["value"] == "Backlog"
    estimate = next(
        field for field in record["custom_fields"] if field["name"] == "Estimate"
    )
    assert estimate["value"] == 3

    # assignee came back as a relation + user
    relations = [e for e in entities if e["type"] == "relation"]
    assert len(relations) == 1
    assert relations[0]["relation_type"] == "custom:owner"
    user = next(e for e in entities if e["type"] == "user")
    assert user["title"] == "Alice"
    assert relations[0]["to"] == user["id"]

    # attachment bytes survived intact
    attachment = next(e for e in entities if e["type"] == "attachment")
    assert attachment["download_status"] == "present"
    assert attachment["size"] > 0
    # read_workspace() reads Huly files; it does not claim an acquisition into a PortaD package.
    assert attachment["source_reference"].startswith("Notion Workspace/files/")
    assert "storage_reference" not in attachment
    assert "acquisition_status" not in attachment
    assert "acquired_at" not in attachment


def test_roundtrip_hierarchy(notion_client, tmp_path: Path) -> None:
    _, workspace = _pipeline(notion_client, tmp_path)
    entities = read_workspace(workspace)
    by_id = {e["id"]: e for e in entities}

    nested = next(e for e in entities if e["title"] == "Milestones")
    parent = by_id[nested["parent_id"]]
    assert parent["title"] == "Project Roadmap"

    record = next(e for e in entities if e["type"] == "database_record")
    database = by_id[record["database_id"]]
    assert database["title"] == "Tasks"
    assert record["parent_id"] == database["id"]


def test_verify_cli_flow(notion_client, tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from portad.cli.main import app

    package, workspace = _pipeline(notion_client, tmp_path)
    runner = CliRunner()
    result = runner.invoke(
        app,
        ["verify", str(package), "--target", "huly", "--workspace", str(workspace)],
    )
    assert result.exit_code == 0, result.stdout
    assert "Verification PASSED" in result.stdout


def test_yaml_frontmatter_roundtrip_helper() -> None:
    # sanity: issue frontmatter between --- delimiters parses (same split as
    # the reader's _parse_md); the raw string is two YAML documents otherwise
    text = "---\nclass: tracker:class:Issue\ntitle: Tasks\nstatus: Backlog\n---\n\nBody.\n"
    header = yaml.safe_load(text.split("---", 2)[1])
    assert header["title"] == "Tasks"
    assert header["status"] == "Backlog"
