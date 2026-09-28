"""Entity tests (Spec §4–§9)."""

from __future__ import annotations

import re

import pytest
from pydantic import ValidationError

from portad.model import new_id, parse_entity

_ULID = re.compile(r"[0-9A-HJKMNP-TV-Z]{26}")


def _base(entity_type: str) -> dict:
    return {
        "id": new_id(entity_type),
        "type": entity_type,
        "title": "Example",
        "created_at": "2026-09-24T10:00:00.000Z",
        "updated_at": "2026-09-24T12:00:00.000Z",
        "source": {"provider": "notion", "source_id": "abc123"},
    }


def test_new_id_shape() -> None:
    entity_id = new_id("page")
    prefix, body = entity_id.split("_", 1)
    assert prefix == "page"
    assert _ULID.fullmatch(body), body


def test_parse_page() -> None:
    page = parse_entity(_base("page"))
    assert page.type == "page"
    assert page.source.provider == "notion"
    assert page.source.source_id == "abc123"


def test_bad_id_rejected() -> None:
    data = _base("page")
    data["id"] = "page_123"
    with pytest.raises(ValidationError, match="ULID"):
        parse_entity(data)


def test_wrong_prefix_rejected() -> None:
    data = _base("page")
    data["id"] = new_id("task")
    with pytest.raises(ValidationError, match="ULID"):
        parse_entity(data)


def test_updated_before_created_rejected() -> None:
    data = _base("page")
    data["created_at"] = "2026-09-24T12:00:00.000Z"
    data["updated_at"] = "2026-09-24T10:00:00.000Z"
    with pytest.raises(ValidationError, match="updated_at"):
        parse_entity(data)


def test_missing_type_rejected() -> None:
    data = _base("page")
    del data["type"]
    with pytest.raises(ValidationError):
        parse_entity(data)


def test_relation_from_alias() -> None:
    data = _base("relation")
    data.pop("title")
    data.update({"from": new_id("task"), "to": new_id("project"), "relation_type": "belongs_to"})
    relation = parse_entity(data)
    assert relation.from_.startswith("task_")
    assert relation.to.startswith("project_")


def test_unknown_relation_type_rejected() -> None:
    data = _base("relation")
    data.pop("title")
    data.update({"from": new_id("task"), "to": new_id("project"), "relation_type": "teleports_to"})
    with pytest.raises(ValidationError, match="relation_type"):
        parse_entity(data)


def test_custom_relation_type_allowed() -> None:
    data = _base("relation")
    data.pop("title")
    data.update(
        {"from": new_id("task"), "to": new_id("project"), "relation_type": "custom:blocks"}
    )
    assert parse_entity(data).relation_type == "custom:blocks"


def test_workspace_must_be_root() -> None:
    data = _base("workspace")
    data["parent_id"] = new_id("workspace")
    with pytest.raises(ValidationError, match="parent_id"):
        parse_entity(data)


def test_attachment_sha256_enforced() -> None:
    data = _base("attachment")
    data.pop("title")
    data.update(
        {
            "filename": "roadmap.pdf",
            "mime_type": "application/pdf",
            "size": 482901,
            "sha256": "nope",
            "parent_id": new_id("page"),
        }
    )
    with pytest.raises(ValidationError, match="sha256"):
        parse_entity(data)


def test_attachment_valid() -> None:
    data = _base("attachment")
    data.pop("title")
    data.update(
        {
            "filename": "roadmap.pdf",
            "mime_type": "application/pdf",
            "size": 482901,
            "sha256": "0" * 64,
            "parent_id": new_id("page"),
        }
    )
    attachment = parse_entity(data)
    assert attachment.download_status == "present"


def test_comment_requires_parent() -> None:
    data = _base("comment")
    data.pop("title")
    with pytest.raises(ValidationError):
        parse_entity(data)
