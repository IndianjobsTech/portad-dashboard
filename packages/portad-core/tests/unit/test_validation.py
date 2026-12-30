"""Validation level 1 (deep structural) and level 2 (referential) tests (Spec §15)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from portad.model import Manifest, ManifestOrigin, Producer, new_id
from portad.storage import PackageWriter
from portad.validation import validate_package


def _entity(entity_type: str, *, entity_id: str | None = None, **extra) -> dict:
    data = {
        "id": entity_id or new_id(entity_type),
        "type": entity_type,
        "title": extra.pop("title", "Example"),
        "created_at": "2026-09-24T10:00:00.000Z",
        "updated_at": "2026-09-24T12:00:00.000Z",
        "source": {"provider": "notion", "source_id": "abc"},
    }
    data.update(extra)
    return data


def _package(root: Path, files: dict[str, list[dict]], objects: dict[str, int]) -> Path:
    writer = PackageWriter(root)
    writer.create()
    for name, entities in files.items():
        writer.write_json(name, entities)
    manifest = Manifest(
        version="0.1",
        created_at=datetime(2026, 9, 28, tzinfo=UTC),
        producer=Producer(tool="portad", version="0.1.0"),
        source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
        objects=objects,
    )
    writer.write_manifest(manifest)
    writer.write_checksums()
    return root


def test_counts_mismatch_is_an_error(tmp_path: Path) -> None:
    page = _entity("page")
    root = _package(tmp_path / "p.portad", {"pages.json": [page]}, {"page": 5})
    report = validate_package(root)
    assert not report.ok
    assert any("manifest declares 5, files contain 1" in issue.message for issue in report.errors)


def test_undeclared_entities_are_an_error(tmp_path: Path) -> None:
    page = _entity("page")
    root = _package(tmp_path / "p.portad", {"pages.json": [page]}, {})
    report = validate_package(root)
    assert not report.ok
    assert any(issue.code == "UNDECLARED_TYPE" for issue in report.errors)


def test_malformed_entity_is_reported_not_crashing(tmp_path: Path) -> None:
    root = _package(tmp_path / "p.portad", {"pages.json": [{"id": "page_123"}]}, {"page": 1})
    report = validate_package(root)
    assert not report.ok
    assert any(issue.code == "INVALID_ENTITY" for issue in report.errors)


def test_duplicate_ids_are_an_error(tmp_path: Path) -> None:
    page = _entity("page")
    pages = [page, dict(page)]
    root = _package(tmp_path / "p.portad", {"pages.json": pages}, {"page": 2})
    report = validate_package(root)
    assert not report.ok
    assert any(issue.code == "DUPLICATE_ID" for issue in report.errors)


def test_duplicate_attachment_ids_are_an_error(tmp_path: Path) -> None:
    attachment = _entity(
        "attachment",
        title="",
        filename="x.pdf",
        source_reference="notion://attachments/x",
        parent_id=new_id("page"),
    )
    root = _package(
        tmp_path / "p.portad",
        {"attachments.json": [attachment, dict(attachment)]},
        {"attachment": 2},
    )
    report = validate_package(root)
    assert not report.ok
    assert any(issue.code == "DUPLICATE_ID" for issue in report.errors)


def test_legacy_attachment_package_loads(tmp_path: Path) -> None:
    page = _entity("page")
    attachment = _entity(
        "attachment",
        title="",
        filename="x.pdf",
        mime_type="application/pdf",
        size=4,
        sha256="0" * 64,
        download_status="present",
        parent_id=page["id"],
    )
    root = _package(
        tmp_path / "legacy.portad",
        {"pages.json": [page], "attachments.json": [attachment]},
        {"page": 1, "attachment": 1},
    )
    report = validate_package(root)
    assert report.ok, [issue.message for issue in report.errors]


def test_dangling_parent_is_an_error(tmp_path: Path) -> None:
    page = _entity("page", parent_id=new_id("page"))
    root = _package(tmp_path / "p.portad", {"pages.json": [page]}, {"page": 1})
    report = validate_package(root)
    assert not report.ok
    parent_issues = [
        issue
        for issue in report.errors
        if issue.code == "UNRESOLVED_REFERENCE" and "parent_id" in issue.message
    ]
    assert len(parent_issues) == 1
    assert len(report.errors) == 1


def test_dangling_relation_ends_are_an_error(tmp_path: Path) -> None:
    page = _entity("page")
    relation = _entity(
        "relation",
        title="",
        **{
            "from": page["id"],
            "to": new_id("project"),
            "relation_type": "belongs_to",
        },
    )
    root = _package(
        tmp_path / "p.portad",
        {"pages.json": [page], "relations.json": [relation]},
        {"page": 1, "relation": 1},
    )
    report = validate_package(root)
    assert not report.ok
    assert any("relation.to" in issue.message for issue in report.errors)
    assert not any("relation.from" in issue.message for issue in report.errors)


def test_dangling_database_id_is_an_error(tmp_path: Path) -> None:
    record = _entity("database_record", title="Row", database_id=new_id("database"))
    root = _package(tmp_path / "p.portad", {"records.json": [record]}, {"database_record": 1})
    report = validate_package(root)
    assert not report.ok
    assert any("database_id" in issue.message for issue in report.errors)


def test_dangling_image_attachment_ref_is_an_error(tmp_path: Path) -> None:
    page = _entity(
        "page",
        content={
            "format": "portad-richtext",
            "value": [{"type": "image", "attachment_id": new_id("attachment")}],
        },
    )
    root = _package(tmp_path / "p.portad", {"pages.json": [page]}, {"page": 1})
    report = validate_package(root)
    assert not report.ok
    assert any("attachment_id" in issue.message for issue in report.errors)


def test_resolved_package_passes_level_2(tmp_path: Path) -> None:
    parent = _entity("page")
    child = _entity("page", parent_id=parent["id"])
    attachment = _entity(
        "attachment",
        title="",
        filename="x.pdf",
        mime_type="application/pdf",
        size=4,
        sha256="0" * 64,
        parent_id=parent["id"],
        source_reference="notion://attachments/x",
    )
    page_with_image = _entity(
        "page",
        content={
            "format": "portad-richtext",
            "value": [{"type": "image", "attachment_id": attachment["id"]}],
        },
    )
    root = _package(
        tmp_path / "p.portad",
        {
            "pages.json": [parent, child, page_with_image],
            "attachments.json": [attachment],
        },
        {"page": 3, "attachment": 1},
    )
    report = validate_package(root)
    assert report.ok, [issue.message for issue in report.errors]
    assert any("references resolved" in check for check in report.checks)
    assert report.levels_run == ["structural", "referential", "integrity"]


def test_manifest_objects_still_checked_before_integrity(tmp_path: Path) -> None:
    # A tampered file must fail integrity AND keep counts consistent otherwise.
    root = _package(tmp_path / "p.portad", {"pages.json": []}, {})
    (root / "pages.json").write_text(json.dumps([{"id": "x"}]), encoding="utf-8")
    report = validate_package(root)
    assert not report.ok
    codes = {issue.code for issue in report.errors}
    assert "INTEGRITY" in codes


def test_self_referential_parent_id_is_an_error(tmp_path: Path) -> None:
    page_id = new_id("page")
    page = _entity("page", entity_id=page_id, parent_id=page_id)
    root = _package(tmp_path / "p.portad", {"pages.json": [page]}, {"page": 1})
    report = validate_package(root)
    assert not report.ok
    assert len(report.errors) == 1
    assert report.errors[0].code == "SELF_REFERENCE"


def test_dangling_relationship_fields_are_errors(tmp_path: Path) -> None:
    page = _entity("page")
    team = _entity("team", member_ids=[new_id("user")])
    task = _entity("task", assignee_ids=[new_id("user")])
    comment = _entity("comment", title="", parent_id=page["id"], thread_id=new_id("comment"))
    activity = _entity(
        "activity",
        title="",
        actor_id=new_id("user"),
        target_id=new_id("page"),
        action="created",
    )
    root = _package(
        tmp_path / "p.portad",
        {
            "pages.json": [page],
            "teams.json": [team],
            "tasks.json": [task],
            "comments.json": [comment],
            "activities.json": [activity],
        },
        {
            "page": 1,
            "team": 1,
            "task": 1,
            "comment": 1,
            "activity": 1,
        },
    )
    report = validate_package(root)
    assert not report.ok
    messages = "\n".join(issue.message for issue in report.errors)
    assert "member_ids[]" in messages
    assert "assignee_ids[]" in messages
    assert "thread_id" in messages
    assert "activity.actor_id" in messages
    assert "activity.target_id" in messages


def test_resolved_extended_relationships_pass(tmp_path: Path) -> None:
    user = _entity("user", title="Ada")
    page = _entity("page")
    thread_root = _entity("comment", title="", parent_id=page["id"])
    reply = _entity("comment", title="", parent_id=page["id"], thread_id=thread_root["id"])
    team = _entity("team", title="Eng", member_ids=[user["id"]])
    task = _entity("task", title="Ship", assignee_ids=[user["id"]])
    activity = _entity(
        "activity",
        title="",
        actor_id=user["id"],
        target_id=page["id"],
        action="commented",
    )
    relation = _entity(
        "relation",
        title="",
        **{"from": task["id"], "to": page["id"], "relation_type": "references"},
    )
    root = _package(
        tmp_path / "p.portad",
        {
            "users.json": [user],
            "pages.json": [page],
            "comments.json": [thread_root, reply],
            "teams.json": [team],
            "tasks.json": [task],
            "activities.json": [activity],
            "relations.json": [relation],
        },
        {
            "user": 1,
            "page": 1,
            "comment": 2,
            "team": 1,
            "task": 1,
            "activity": 1,
            "relation": 1,
        },
    )
    report = validate_package(root)
    assert report.ok, [issue.message for issue in report.errors]
