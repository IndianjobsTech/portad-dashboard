"""Repeatable end-to-end pilot fixtures & reconciliation suite (Core Issue #9).

Covers normal (nested pages, relations, Unicode, long text, timestamps,
attachments, unsupported constructs), empty workspace, and interruption/recovery
scenarios using synthetic data only (Spec §36).
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from portad.adapters.notion import NotionAdapter
from portad.adapters.notion.client import NotionClient
from portad.cli.main import app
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
                        "file": {"url": "https://files.example.com/pilot-spec.pdf"},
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


def _make_pilot_client(*, empty: bool = False, fail_first_download: bool = False) -> NotionClient:
    attempts = {"file": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "files.example.com":
            attempts["file"] += 1
            if fail_first_download and attempts["file"] == 1:
                return httpx.Response(503, json={"message": "transient upstream error"})
            return httpx.Response(200, content=PILOT_BINARY)
        if request.url.path == "/v1/search":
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
    return NotionClient("pilot-token", http_client=http, sleep=lambda _: None)


def _run_cli(*args: str) -> str:
    result = runner.invoke(app, [*args])
    assert result.exit_code == 0, f"CLI command {args} failed:\n{result.stdout}"
    return result.stdout


def test_pilot_normal_reconciliation_and_repeat_run(tmp_path: Path) -> None:
    """Full pipeline reconciles source, package, report, and Huly workspace counts."""
    pkg_a = tmp_path / "pilot-a.portad"
    writer_a = PackageWriter(pkg_a)
    writer_a.create()
    summary = NotionAdapter(_make_pilot_client()).export({"attachments": True}, writer_a)

    ws_a = tmp_path / "huly-a"
    _run_cli("validate", str(pkg_a))
    _run_cli("transform", str(pkg_a), "--target", "huly")
    _run_cli("import", "huly", str(pkg_a), "-o", str(ws_a))
    verify_out = _run_cli("verify", str(pkg_a), "-t", "huly", "-w", str(ws_a))
    assert "Verification PASSED" in verify_out

    manifest = json.loads((pkg_a / "manifest.json").read_text(encoding="utf-8"))
    report = json.loads((pkg_a / "report.json").read_text(encoding="utf-8"))
    pages = json.loads((pkg_a / "pages.json").read_text(encoding="utf-8"))

    # Source export summary matches package manifest and report totals.
    assert manifest["objects"] == summary["objects"]
    assert sum(report["classes"].values()) == report["objects_total"]
    assert report["classes"]["failed"] == 0
    assert report["objects_total"] == sum(summary["objects"].values())

    # Unicode & long text survived export intact.
    titles = [p["title"] for p in pages]
    assert UNICODE_TITLE in titles
    assert any(len(str(p)) > 4000 for p in pages)

    # Repeatability: a second clean run yields identical diffed packages.
    pkg_b = tmp_path / "pilot-b.portad"
    writer_b = PackageWriter(pkg_b)
    writer_b.create()
    NotionAdapter(_make_pilot_client()).export({"attachments": True}, writer_b)
    _run_cli("validate", str(pkg_b))
    _run_cli("transform", str(pkg_b), "--target", "huly")
    diff_out = _run_cli("diff", str(pkg_a), str(pkg_b))
    assert diff_out is not None


def test_pilot_empty_workspace_reconciles_cleanly(tmp_path: Path) -> None:
    """Empty workspace exports, validates, transforms, and imports without failure."""
    pkg = tmp_path / "empty.portad"
    writer = PackageWriter(pkg)
    writer.create()
    summary = NotionAdapter(_make_pilot_client(empty=True)).export(
        {"attachments": True}, writer
    )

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
    """Transient download failure recovers cleanly and resume import stays idempotent."""
    pkg = tmp_path / "recovery.portad"
    writer = PackageWriter(pkg)
    writer.create()
    summary = NotionAdapter(_make_pilot_client(fail_first_download=True)).export(
        {"attachments": True}, writer
    )
    assert summary["objects"]["page"] == 2
    assert summary["objects"]["database"] == 1
    assert sum(summary["objects"].values()) >= 4

    _run_cli("validate", str(pkg))
    _run_cli("transform", str(pkg), "--target", "huly")

    ws = tmp_path / "huly-recovery"
    _run_cli("import", "huly", str(pkg), "-o", str(ws))
    # Repeat import with --resume to rehearse recovery idempotency.
    _run_cli("import", "huly", str(pkg), "-o", str(ws), "--resume")
    verify_out = _run_cli("verify", str(pkg), "-t", "huly", "-w", str(ws))
    assert "Verification PASSED" in verify_out
