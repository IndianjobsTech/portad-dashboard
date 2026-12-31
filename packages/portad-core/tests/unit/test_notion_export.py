"""End-to-end Notion export → validate → inspect against golden fixtures (M3)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from portad.adapters.notion import NotionAdapter
from portad.adapters.notion.client import NotionClient
from portad.storage import PackageReader, PackageWriter
from portad.validation import validate_package
from tests.conftest import FIXED_BINARY


def _export(client: NotionClient, root: Path) -> dict:
    writer = PackageWriter(root)
    writer.create()
    return NotionAdapter(client).export({"attachments": True}, writer)


def _read(package: Path, name: str) -> list[dict]:
    return json.loads((package / name).read_text(encoding="utf-8"))


def test_export_produces_valid_package(notion_client: NotionClient, tmp_path: Path) -> None:
    package = tmp_path / "out.portad"
    result = _export(notion_client, package)

    report = validate_package(package)
    assert report.ok, [issue.message for issue in report.errors]
    assert "checksums verified" in " ".join(report.checks)

    manifest = PackageReader(package).load_manifest()
    assert manifest.format == "portad"
    assert manifest.source.adapter == "notion@0.1.0"
    assert manifest.objects == {
        "workspace": 1,
        "user": 2,
        "page": 2,
        "database": 1,
        "database_record": 1,
        "attachment": 1,
        "relation": 3,
        "tag": 2,
    }
    assert result["objects"] == manifest.objects


def test_export_structure_and_relations(notion_client: NotionClient, tmp_path: Path) -> None:
    package = tmp_path / "out.portad"
    _export(notion_client, package)

    pages = _read(package, "pages.json")
    assert {page["title"] for page in pages} == {"Project Roadmap", "Milestones"}
    nested = next(page for page in pages if page["title"] == "Milestones")
    roadmap = next(page for page in pages if page["title"] == "Project Roadmap")
    assert nested["parent_id"] == roadmap["id"]
    assert roadmap["parent_id"] is None
    assert roadmap["content"]["format"] == "portad-richtext"
    block_types = [block["type"] for block in roadmap["content"]["value"]]
    assert block_types == ["paragraph", "heading", "image", "paragraph"]

    # Records live under records/ as JSONL (Spec §2.2)
    record_files = sorted((package / "records").glob("records-*.jsonl"))
    assert len(record_files) == 1
    records = [json.loads(line) for line in record_files[0].read_text().splitlines()]
    assert len(records) == 1
    record = records[0]
    assert record["title"] == "Ship export"
    assert record["database_id"].startswith("database_")
    assert any(
        field["name"] == "Estimate" and field["value"] == 3 for field in record["custom_fields"]
    )

    relations = _read(package, "relations.json")
    by_type = {rel["relation_type"] for rel in relations}
    assert by_type == {"tags", "custom:related", "custom:owner"}
    tags = _read(package, "tags.json")
    assert {tag["title"] for tag in tags} == {"Backlog", "Doing"}
    database = _read(package, "databases.json")[0]
    assert database["title"] == "Tasks"
    assert len(database["schema"]) == 6  # Risk is retained as an unsupported field
    risk_field = next(field for field in database["schema"] if field["name"] == "Risk")
    assert risk_field["type"] == "unsupported_custom_field"
    assert risk_field["source_provider"] == "notion"
    assert risk_field["source_type"] == "rollup"
    assert risk_field["source_definition"] == {
        "id": "rsk",
        "type": "rollup",
        "rollup": None,
    }
    assert database["metadata"]["notion:unsupported_properties"]["Risk"] == {
        "id": "rsk",
        "type": "rollup",
        "rollup": None,
    }
    assert record["metadata"]["notion:unsupported_properties"]["Risk"] == {
        "id": "rsk",
        "type": "rollup",
        "rollup": None,
    }


def test_attachment_downloaded_and_verified(notion_client: NotionClient, tmp_path: Path) -> None:
    package = tmp_path / "out.portad"
    _export(notion_client, package)

    attachment = _read(package, "attachments.json")[0]
    assert attachment["download_status"] == "present"
    assert attachment["mime_type"] == "application/pdf"
    assert attachment["filename"] == "Roadmap"
    assert attachment["size"] == len(FIXED_BINARY)
    assert attachment["sha256"] == hashlib.sha256(FIXED_BINARY).hexdigest()
    assert attachment["file_name"] == "Roadmap"
    assert attachment["media_type"] == "application/pdf"
    assert attachment["file_size"] == len(FIXED_BINARY)
    assert attachment["checksum"] == hashlib.sha256(FIXED_BINARY).hexdigest()
    assert attachment["source_reference"]
    assert attachment["source"]["source_id"] != attachment["source_reference"]
    assert attachment["original_url"]
    assert attachment["storage_reference"] == "attachments/" + attachment["id"] + ".pdf"
    assert attachment["acquisition_status"] == "ACQUIRED"
    assert "acquired_at" not in attachment

    files = list((package / "attachments").iterdir())
    assert len(files) == 1
    assert files[0].read_bytes() == FIXED_BINARY


def test_export_warns_about_unsupported_blocks(notion_client: NotionClient, tmp_path: Path) -> None:
    result = _export(notion_client, tmp_path / "out.portad")
    assert any("unsupported block type: table" in w for w in result["warnings"])
    assert any("unsupported property type: rollup" in w for w in result["warnings"])


def test_export_is_deterministic(notion_client: NotionClient, tmp_path: Path) -> None:
    first = tmp_path / "one.portad"
    second = tmp_path / "two.portad"
    _export(notion_client, first)
    _export(notion_client, second)
    assert _read(first, "pages.json") == _read(second, "pages.json")


def test_export_without_attachments(notion_client: NotionClient, tmp_path: Path) -> None:
    package = tmp_path / "out.portad"
    writer = PackageWriter(package)
    writer.create()
    NotionAdapter(notion_client).export({"attachments": False}, writer)

    attachment = _read(package, "attachments.json")[0]
    assert attachment["download_status"] == "skipped"
    assert attachment["acquisition_status"] == "UNAVAILABLE"
    assert attachment["source_reference"]
    assert attachment["source"]["source_id"] != attachment["source_reference"]
    assert "storage_reference" not in attachment
    assert "acquired_at" not in attachment
    assert not (package / "attachments").exists()
    assert validate_package(package).ok


def test_inspect_counts_and_readiness(notion_client: NotionClient) -> None:
    result = NotionAdapter(notion_client).inspect({})
    assert result["provider"] == "notion"
    assert result["counts"] == {"databases": 1, "pages": 2, "records": 1, "users": 2}
    # Documented rule (review §13): 5 of 7 relevant capabilities supported.
    assert result["compatibility"]["preserved_pct"] == 71
    assert result["compatibility"]["unsupported"] == ["comments", "permissions"]
    assert result["readiness"] == "REVIEW REQUIRED"
    assert len(result["warnings"]) == 2
