"""Repeatable end-to-end pilot fixtures & reconciliation suite (Core Issue #9).

Covers normal (nested pages, relations, Unicode, long text, timestamps,
attachments, unsupported constructs), empty workspace, and interruption/recovery
scenarios using synthetic data only (Spec §36).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from portad.adapters.notion import NotionAdapter
from portad.adapters.notion.client import NotionClient
from portad.cli.main import app
from portad.core.checkpoint import CheckpointStore
from portad.storage import PackageWriter

pytestmark = pytest.mark.e2e

runner = CliRunner()

PILOT_DB = "dddddddd-dddd-4ddd-8ddd-dddddddddd11"
PILOT_PARENT = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa11"
PILOT_CHILD = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa12"
PILOT_RECORD = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa13"
PILOT_USER = "11111111-1111-4111-8111-111111111111"

LONG_PARAGRAPH = "PortaD deterministic migration verification block. " * 90  # >4,400 chars
UNICODE_TITLE = "Édition日本語 🚀 — café & résumé"
PILOT_BINARY = b"%PDF-1.4\n%PortaD-pilot-synthetic-attachment\n"


def _pilot_search_page() -> dict:
    return {
        "object": "list",
        "has_more": False,
        "next_cursor": None,
        "results": [
            {
                "object": "database",
                "id": PILOT_DB,
                "created_time": "2026-10-01T08:00:00.000Z",
                "last_edited_time": "2026-10-15T12:30:00.000Z",
                "title": [{"plain_text": "Pilot Tasks"}],
                "properties": {
                    "Name": {"id": "title", "name": "Name", "type": "title", "title": {}},
                    "Status": {
                        "id": "status",
                        "name": "Status",
                        "type": "select",
                        "select": {"options": [{"name": "In Progress"}]},
                    },
                    "RollupEffort": {
                        "id": "rollup",
                        "name": "RollupEffort",
                        "type": "rollup",
                        "rollup": {"function": "count"},
                    },
                },
            },
            {
                "object": "page",
                "id": PILOT_PARENT,
                "created_time": "2026-10-02T09:15:00.000Z",
                "last_edited_time": "2026-10-16T14:00:00.000Z",
                "parent": {"type": "workspace", "workspace": True},
                "properties": {
                    "title": {
                        "id": "title",
                        "type": "title",
                        "title": [{"plain_text": UNICODE_TITLE}],
                    }
                },
            },
            {
                "object": "page",
                "id": PILOT_CHILD,
                "created_time": "2026-10-03T10:00:00.000Z",
                "last_edited_time": "2026-10-17T11:45:00.000Z",
                "parent": {"type": "page_id", "page_id": PILOT_PARENT},
                "properties": {
                    "title": {
                        "id": "title",
                        "type": "title",
                        "title": [{"plain_text": "Nested Child Specification"}],
                    }
                },
            },
            {
                "object": "page",
                "id": PILOT_RECORD,
                "created_time": "2026-10-04T11:20:00.000Z",
                "last_edited_time": "2026-10-18T16:10:00.000Z",
                "parent": {"type": "database_id", "database_id": PILOT_DB},
                "properties": {
                    "Name": {
                        "id": "title",
                        "type": "title",
                        "title": [{"plain_text": "Verify checksums"}],
                    },
                    "Status": {
                        "id": "status",
                        "type": "select",
                        "select": {"name": "In Progress"},
                    },
                    "RelatedPage": {
                        "id": "rel",
                        "type": "relation",
                        "relation": [{"id": PILOT_PARENT}],
                    },
                },
            },
        ],
    }


def _pilot_blocks(block_id: str) -> dict:
    if block_id == PILOT_PARENT:
        return {
            "object": "list",
            "has_more": False,
            "next_cursor": None,
            "results": [
                {
                    "object": "block",
                    "id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb01",
                    "type": "paragraph",
                    "has_children": False,
                    "paragraph": {
                        "rich_text": [{"plain_text": LONG_PARAGRAPH}],
                    },
                },
                {
                    "object": "block",
                    "id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb02",
                    "type": "file",
                    "has_children": False,
                    "file": {
                        "type": "file",
                        "file": {"url": "https://prod-files-secure.s3.us-west-2.amazonaws.com/pilot-spec.pdf"},
                        "name": "pilot-spec.pdf",
                    },
                },
                {
                    "object": "block",
                    "id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb03",
                    "type": "table",
                    "has_children": False,
                    "table": {"table_width": 2},
                },
            ],
        }
    return {"object": "list", "has_more": False, "next_cursor": None, "results": []}


def _make_pilot_client(
    *, empty: bool = False, fail_first_search: bool = False
) -> tuple[NotionClient, dict[str, int]]:
    attempts = {"search": 0, "file": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "prod-files-secure.s3.us-west-2.amazonaws.com":
            attempts["file"] += 1
            return httpx.Response(200, content=PILOT_BINARY)
        if request.url.path == "/v1/search":
            attempts["search"] += 1
            if fail_first_search and attempts["search"] == 1:
                return httpx.Response(
                    429,
                    headers={"Retry-After": "0"},
                    json={"message": "rate limited"},
                )
            if empty:
                return httpx.Response(
                    200, json={"object": "list", "has_more": False, "results": []}
                )
            return httpx.Response(200, json=_pilot_search_page())
        if request.url.path == "/v1/users":
            if empty:
                return httpx.Response(
                    200, json={"object": "list", "has_more": False, "results": []}
                )
            return httpx.Response(
                200,
                json={
                    "object": "list",
                    "has_more": False,
                    "results": [
                        {
                            "object": "user",
                            "id": PILOT_USER,
                            "type": "person",
                            "name": "Pilot Operator",
                            "person": {"email": "pilot@example.test"},
                        }
                    ],
                },
            )
        if request.url.path.startswith("/v1/blocks/") and request.url.path.endswith("/children"):
            block_id = request.url.path.split("/")[3]
            return httpx.Response(200, json=_pilot_blocks(block_id))
        return httpx.Response(404, json={"message": "not found"})

    http = httpx.Client(
        transport=httpx.MockTransport(handler), base_url="https://api.notion.com/v1"
    )
    return NotionClient("pilot-token", http_client=http, sleep=lambda _: None), attempts


def _run_cli(*args: str) -> str:
    result = runner.invoke(app, [*args])
    assert result.exit_code == 0, f"CLI command {args} failed:\n{result.stdout}"
    return result.stdout


def test_pilot_normal_reconciliation_and_repeat_run(tmp_path: Path) -> None:
    """Full pipeline reconciles source, package, report, and Huly workspace counts."""
    client_a, _ = _make_pilot_client()
    pkg_a = tmp_path / "pilot-a.portad"
    writer_a = PackageWriter(pkg_a)
    writer_a.create()
    summary = NotionAdapter(client_a).export({"attachments": True}, writer_a)

    ws_a = tmp_path / "huly-a"
    _run_cli("validate", str(pkg_a))
    _run_cli("transform", str(pkg_a), "--target", "huly")
    _run_cli("import", "huly", str(pkg_a), "-o", str(ws_a))
    verify_out = _run_cli("verify", str(pkg_a), "-t", "huly", "-w", str(ws_a))
    assert "Verification PASSED" in verify_out

    manifest_a = json.loads((pkg_a / "manifest.json").read_text(encoding="utf-8"))
    report_a = json.loads((pkg_a / "report.json").read_text(encoding="utf-8"))
    pages = json.loads((pkg_a / "pages.json").read_text(encoding="utf-8"))
    databases = json.loads((pkg_a / "databases.json").read_text(encoding="utf-8"))
    record_files = sorted((pkg_a / "records").glob("*.jsonl"))
    records = [
        json.loads(line)
        for f in record_files
        for line in f.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    relations = json.loads((pkg_a / "relations.json").read_text(encoding="utf-8"))

    # 1. Source export summary matches package manifest and report totals.
    assert manifest_a["objects"] == summary["objects"]
    assert sum(report_a["classes"].values()) == report_a["objects_total"]
    assert report_a["classes"]["failed"] == 0
    assert report_a["objects_total"] == sum(summary["objects"].values())

    # 2. Exact Unicode title, long-text paragraph content, and ISO-8601 UTC timestamps.
    parent_page = next(p for p in pages if p["source"]["source_id"] == PILOT_PARENT)
    child_page = next(p for p in pages if p["source"]["source_id"] == PILOT_CHILD)
    pilot_db = next(d for d in databases if d["source"]["source_id"] == PILOT_DB)

    assert parent_page["title"] == UNICODE_TITLE
    assert parent_page["created_at"] == "2026-10-02T09:15:00.000Z"
    assert parent_page["updated_at"] == "2026-10-16T14:00:00.000Z"
    assert child_page["created_at"] == "2026-10-03T10:00:00.000Z"
    assert child_page["updated_at"] == "2026-10-17T11:45:00.000Z"
    assert pilot_db["created_at"] == "2026-10-01T08:00:00.000Z"
    assert pilot_db["updated_at"] == "2026-10-15T12:30:00.000Z"

    paragraphs = [
        "".join(span["text"] for span in block.get("spans", []))
        for block in parent_page["content"]["value"]
        if block.get("type") == "paragraph"
    ]
    assert LONG_PARAGRAPH in paragraphs
    assert any(len(text) == len(LONG_PARAGRAPH) for text in paragraphs)

    # 3. Parent-child hierarchy (in package + Huly output) and database relation preservation.
    assert parent_page["parent_id"] is None
    assert child_page["parent_id"] == parent_page["id"]
    assert records[0]["parent_id"] == pilot_db["id"]
    assert (ws_a / "Notion Workspace" / UNICODE_TITLE / "Nested Child Specification.md").is_file()
    assert any(
        r["source"]["source_id"].startswith(PILOT_RECORD)
        for r in relations
    )

    # 4. Unsupported constructs & warnings are surfaced transparently in report.json.
    assert report_a["classes"]["unsupported"] == 3
    assert report_a["by_type"]["relation"]["unsupported"] == 2
    assert report_a["by_type"]["tag"]["unsupported"] == 1
    assert any("cross-links are not representable in Huly" in w for w in report_a["warnings"])
    assert any("label relations are not representable in Huly" in w for w in report_a["warnings"])
    assert any("Huly unified format has no labels" in w for w in report_a["warnings"])

    # 5. Repeatability: second clean run yields identical inventories, payloads, and diff counts.
    client_b, _ = _make_pilot_client()
    pkg_b = tmp_path / "pilot-b.portad"
    writer_b = PackageWriter(pkg_b)
    writer_b.create()
    NotionAdapter(client_b).export({"attachments": True}, writer_b)
    _run_cli("validate", str(pkg_b))
    _run_cli("transform", str(pkg_b), "--target", "huly")

    manifest_b = json.loads((pkg_b / "manifest.json").read_text(encoding="utf-8"))
    assert manifest_a["objects"] == manifest_b["objects"]
    for rel_file in (
        "pages.json",
        "databases.json",
        "attachments.json",
        "relations.json",
        "tags.json",
    ):
        assert (pkg_a / rel_file).read_text(encoding="utf-8") == (
            pkg_b / rel_file
        ).read_text(encoding="utf-8")

    diff_out = _run_cli("diff", str(pkg_a), str(pkg_b))
    assert "Unchanged" in diff_out
    for expected in (
        "1 attachment",
        "1 database",
        "1 database_record",
        "2 page",
        "2 relation",
        "1 tag",
    ):
        assert expected in diff_out


def test_pilot_empty_workspace_reconciles_cleanly(tmp_path: Path) -> None:
    """Empty workspace exports, validates, transforms, and imports without failure."""
    client, _ = _make_pilot_client(empty=True)
    pkg = tmp_path / "empty.portad"
    writer = PackageWriter(pkg)
    writer.create()
    summary = NotionAdapter(client).export({"attachments": True}, writer)

    assert summary["objects"] == {"workspace": 1}
    _run_cli("validate", str(pkg))
    _run_cli("transform", str(pkg), "--target", "huly")
    ws = tmp_path / "huly-empty"
    _run_cli("import", "huly", str(pkg), "-o", str(ws))
    verify_out = _run_cli("verify", str(pkg), "-t", "huly", "-w", str(ws))
    assert "Verification PASSED" in verify_out

    report = json.loads((pkg / "report.json").read_text(encoding="utf-8"))
    assert report["objects_total"] == 1
    assert report["classes"]["failed"] == 0


def test_pilot_interruption_retry_and_resume_reconciliation(tmp_path: Path) -> None:
    """Rate-limit 429 retries, attachment bytes/SHA-256 match, and interrupted import resumes."""
    client, attempts = _make_pilot_client(fail_first_search=True)
    pkg = tmp_path / "recovery.portad"
    writer = PackageWriter(pkg)
    writer.create()
    summary = NotionAdapter(client).export({"attachments": True}, writer)

    assert attempts["search"] == 2  # HTTP 429 on attempt 1, succeeded on retry 2
    assert attempts["file"] == 1
    assert summary["objects"]["page"] == 2
    assert summary["objects"]["database"] == 1
    assert sum(summary["objects"].values()) >= 4

    # Verify exported attachment binary bytes and SHA-256 checksum match PILOT_BINARY.
    attachment_files = [
        p for p in (pkg / "attachments").rglob("*") if p.is_file()
    ]
    assert len(attachment_files) == 1
    assert attachment_files[0].read_bytes() == PILOT_BINARY
    expected_sha = hashlib.sha256(PILOT_BINARY).hexdigest()
    assert expected_sha in (pkg / "checksums.json").read_text(encoding="utf-8")

    _run_cli("validate", str(pkg))
    _run_cli("transform", str(pkg), "--target", "huly")

    ws = tmp_path / "huly-recovery"
    _run_cli("import", "huly", str(pkg), "-o", str(ws))

    # Simulate partial mid-run interruption: remove downstream database artifacts & report,
    # and revert the checkpoint to an incomplete state so --resume reuses existing files
    # while regenerating the missing artifacts.
    missing_targets = [
        ws / "Pilot Tasks.yaml",
        ws / "Pilot Tasks" / "1.Verify checksums.md",
        ws / "portad-import-report.json",
    ]
    for target in missing_targets:
        assert target.exists()
        target.unlink()
        assert not target.exists()

    store = CheckpointStore.create("import", "huly", ws, detail=pkg)
    store.reset()
    store.mark("plan")

    resume_out = _run_cli("import", "huly", str(pkg), "-o", str(ws), "--resume")
    assert "resuming" in resume_out
    assert "Reused:" in resume_out
    for target in missing_targets:
        assert target.exists()
    verify_out = _run_cli("verify", str(pkg), "-t", "huly", "-w", str(ws))
    assert "Verification PASSED" in verify_out
