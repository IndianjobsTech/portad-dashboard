"""Huly Unified Import Format generation tests (M6)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import yaml

from portad.adapters.huly import HulyAdapter, derive_identifier, sanitize
from portad.adapters.notion import NotionAdapter
from portad.storage import PackageWriter
from tests.conftest import FIXED_BINARY


def _export(notion_client, tmp_path: Path) -> Path:
    root = tmp_path / "src.portad"
    writer = PackageWriter(root)
    writer.create()
    NotionAdapter(notion_client).export({"attachments": True}, writer)
    return root


_MARKDOWN_LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")


def _link_targets(text: str, host: str) -> list[str]:
    targets: list[str] = []
    for href in _MARKDOWN_LINK.findall(text):
        parsed = urlsplit(href)
        if parsed.scheme == "https" and parsed.hostname == host:
            targets.append(href)
    return targets


def test_sanitize_windows_unsafe_names() -> None:
    assert sanitize('a<b>c:"d"\\e/f?') == "a_b_c__d__e_f_"
    assert sanitize("   ") == "Untitled"
    assert sanitize("x" * 200) == "x" * 80


def test_derive_identifier() -> None:
    used: set[str] = set()
    assert derive_identifier("Tasks", used) == "TASKS"
    assert derive_identifier("Alpha 2", used) == "ALPHA"  # alnum only, <=5
    assert derive_identifier("12345", used).startswith("P")  # must start with a letter
    assert derive_identifier("Tasks", used) != "TASKS"  # collision resolved


def test_find_binary_rejects_attachment_path_traversal(tmp_path: Path) -> None:
    package = tmp_path / "package"
    attachments = package / "attachments"
    attachments.mkdir(parents=True)
    secret = package / "secret.txt"
    secret.write_text("not an attachment", encoding="utf-8")

    assert HulyAdapter._find_binary(attachments, "missing-id", "../secret.txt") is None
    assert HulyAdapter._find_binary(attachments, "../secret", "") is None
def test_find_binary_rejects_symlinked_attachments_directory(
    tmp_path: Path,
) -> None:
    package = tmp_path / "package"
    package.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "file.pdf").write_bytes(b"outside")

    attachments = package / "attachments"

    try:
        attachments.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symbolic links are unavailable: {exc}")

    assert HulyAdapter._find_binary(attachments, "file", "file.pdf") is None


def test_find_binary_rejects_symlinked_attachment_file(
    tmp_path: Path,
) -> None:
    package = tmp_path / "package"
    attachments = package / "attachments"
    attachments.mkdir(parents=True)

    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"outside")

    try:
        (attachments / "file.pdf").symlink_to(outside)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symbolic links are unavailable: {exc}")

    assert HulyAdapter._find_binary(attachments, "missing-id", "file.pdf") is None

def test_import_generates_uif_workspace(notion_client, tmp_path: Path) -> None:
    package = _export(notion_client, tmp_path)
    output = tmp_path / "huly-workspace"
    summary = HulyAdapter().import_data(package, output)

    # --- space configs -----------------------------------------------------
    teamspace = yaml.safe_load((output / "Notion Workspace.yaml").read_text(encoding="utf-8"))
    assert teamspace == {"class": "document:class:Teamspace", "title": "Notion Workspace"}

    project = yaml.safe_load((output / "Tasks.yaml").read_text(encoding="utf-8"))
    assert project["class"] == "tracker:class:Project"
    assert project["identifier"] == "TASKS"
    assert project["defaultIssueStatus"] == "Backlog"

    # --- issue -------------------------------------------------------------
    issue_path = output / "Tasks" / "1.Ship export.md"
    assert issue_path.is_file(), sorted((output / "Tasks").glob("*"))
    issue_text = issue_path.read_text(encoding="utf-8")
    frontmatter = yaml.safe_load(issue_text.split("---")[1])
    assert frontmatter["class"] == "tracker:class:Issue"
    assert frontmatter["title"] == "Ship export"
    assert frontmatter["status"] == "Backlog"
    assert frontmatter["assignee"] == "Alice"
    assert frontmatter["estimation"] == 3
    body = "---".join(issue_text.split("---")[2:]).strip()
    assert "[x] Ship it" in body
    assert "Record body" in body

    # --- documents ---------------------------------------------------------
    doc_path = output / "Notion Workspace" / "Project Roadmap.md"
    assert doc_path.is_file()
    doc_text = doc_path.read_text(encoding="utf-8")
    doc_frontmatter = yaml.safe_load(doc_text.split("---")[1])
    assert doc_frontmatter == {"class": "document:class:Document", "title": "Project Roadmap"}
    assert "See the [**roadmap**](https://example.com/roadmap)" in doc_text
    assert "# Goals" in doc_text
    # nested page became a child document in the same-named folder
    child = output / "Notion Workspace" / "Project Roadmap" / "Milestones.md"
    assert child.is_file(), sorted((output / "Notion Workspace").rglob("*"))
    # child_page link rendered as an inline link to the exact Notion page
    assert _link_targets(doc_text, "www.notion.so") == [
        "https://www.notion.so/aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaa03"
    ]

    # --- attachment --------------------------------------------------------
    copied = output / "Notion Workspace" / "files" / "Roadmap.pdf"
    assert copied.is_file()
    assert copied.read_bytes() == FIXED_BINARY
    assert "](files/Roadmap.pdf)" in doc_text

    # --- report ------------------------------------------------------------
    report = json.loads((output / "portad-import-report.json").read_text(encoding="utf-8"))
    assert report["report_type"] == "migration_import"
    assert report["classes"]["failed"] == 0
    assert report["files_written"] == summary["files_written"]
    assert summary["projects"] == 1


def test_link_target_check_rejects_lookalike_host() -> None:
    lookalike = "[Milestones](https://www.notion.so.evil.example/abc)"
    plain_text = "https://www.notion.so/abc"
    assert _link_targets(lookalike, "www.notion.so") == []
    assert _link_targets(plain_text, "www.notion.so") == []


def test_subissue_numbering(notion_client, tmp_path: Path) -> None:
    from datetime import UTC, datetime

    from portad.model import Manifest, ManifestOrigin, Producer, new_id

    package = tmp_path / "src.portad"
    writer = PackageWriter(package)
    writer.create()
    page_id, child_id = new_id("page"), new_id("page")
    record_id, db_id = new_id("database_record"), new_id("database")
    field = {
        "id": new_id("custom_field"),
        "type": "custom_field",
        "title": "",
        "name": "Kind",
        "field_type": "text",
        "options": [],
        "created_at": "2026-09-24T08:00:00.000Z",
        "updated_at": "2026-09-24T08:00:00.000Z",
        "source": {"provider": "notion", "source_id": "d1:Kind"},
    }
    page = {
        "id": page_id,
        "type": "page",
        "title": "Parent task",
        "created_at": "2026-09-24T10:00:00.000Z",
        "updated_at": "2026-09-24T10:00:00.000Z",
        "source": {"provider": "notion", "source_id": "p1"},
        "parent_id": record_id,
        "content": {"format": "portad-richtext", "value": []},
    }
    record = {
        "id": record_id,
        "type": "database_record",
        "title": "Root issue",
        "created_at": "2026-09-24T09:00:00.000Z",
        "updated_at": "2026-09-24T09:00:00.000Z",
        "source": {"provider": "notion", "source_id": "r1"},
        "database_id": db_id,
        "custom_fields": [],
    }
    database = {
        "id": db_id,
        "type": "database",
        "title": "Work",
        "created_at": "2026-09-24T08:00:00.000Z",
        "updated_at": "2026-09-24T08:00:00.000Z",
        "source": {"provider": "notion", "source_id": "d1"},
        "schema": [field],
    }
    workspace = {
        "id": new_id("workspace"),
        "type": "workspace",
        "title": "WS",
        "created_at": "2026-09-24T08:00:00.000Z",
        "updated_at": "2026-09-24T08:00:00.000Z",
        "source": {"provider": "notion", "source_id": "workspace"},
    }
    child = dict(page, id=child_id, parent_id=page_id, title="Nested note")
    writer.write_json("bundle.json", [workspace, database, record, page, child])
    writer.write_manifest(
        Manifest(
            version="0.1",
            created_at=datetime(2026, 9, 28, tzinfo=UTC),
            producer=Producer(tool="portad", version="0.1.0"),
            source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
            objects={"workspace": 1, "database": 1, "database_record": 1, "page": 2},
        )
    )
    writer.write_checksums()

    output = tmp_path / "out"
    HulyAdapter().import_data(package, output)

    # page-under-record became a sub-issue; its child page a sub-sub-issue
    root_issue = output / "Work" / "1.Root issue.md"
    assert root_issue.is_file(), sorted((output / "Work").glob("*"))
    subissue = output / "Work" / "1.Root issue" / "2.Parent task.md"
    assert subissue.is_file(), sorted((output / "Work").rglob("*"))
    nested = output / "Work" / "1.Root issue" / "2.Parent task" / "3.Nested note.md"
    assert nested.is_file(), sorted((output / "Work").rglob("*"))
    frontmatter = yaml.safe_load(subissue.read_text(encoding="utf-8").split("---")[1])
    assert frontmatter["class"] == "tracker:class:Issue"
    assert frontmatter["status"] == "Backlog"
    # and NOT duplicated as documents in the teamspace
    assert not (output / "WS" / "Parent task.md").exists()


def test_validate_pre_flight(notion_client, tmp_path: Path) -> None:
    package = _export(notion_client, tmp_path)
    issues = HulyAdapter().validate(package)
    messages = [issue["message"] for issue in issues]
    assert any("labels" in message for message in messages)  # tags unsupported
    assert any("assignees match by full name" in message for message in messages)
    assert not any(issue["level"] == "error" for issue in issues)


def test_capabilities_shape() -> None:
    capabilities = HulyAdapter().capabilities()
    assert capabilities.supports["records"] is True
    assert capabilities.supports["comments"] is False
    assert capabilities.supports["relations"] is False
