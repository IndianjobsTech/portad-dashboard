"""Synthetic fixture workspaces for adapter tests (M8, review issues #14/#15).

Deterministic, schema-valid, and never derived from real user data (Spec §36).
Adapter authors get a complete, valid ``.portad`` package in two lines::

    from portad.adapters.sdk import SyntheticWorkspace, write_package

    package = write_package(tmp_path / "demo.portad")
    # ... run your adapter against it, then assert what survived ...

The workspace is deliberately small but covers every relationship level the
spec cares about: hierarchy, a database with records, tags, a relation, and an
attachment referenced from rich text (Spec §6, §8, §9).
"""

from __future__ import annotations

import hashlib
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from portad import __version__
from portad.model import Manifest, ManifestOrigin, Producer, deterministic_id, parse_entity
from portad.storage import PackageWriter, load_entities
from portad.validation import ValidationReport, validate_package

#: Fixed clock — identical fixtures on every run, so diffs stay meaningful.
STAMP = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)

#: Binary written to ``attachments/`` for the attachment entity.
ATTACHMENT_PAYLOAD = b"%PDF-1.4 synthetic fixture payload"
ATTACHMENT_SHA256 = hashlib.sha256(ATTACHMENT_PAYLOAD).hexdigest()
ATTACHMENT_FILENAME = "spec-preview.pdf"


def _stamp() -> str:
    return STAMP.isoformat()


class SyntheticWorkspace:
    """A small, complete workspace of Spec §5.2 entities.

    ``provider`` becomes the provenance slug and ``seed`` the ID material, so
    two workspaces built with the same values produce byte-identical IDs
    (Spec §4.1 — required for stable diffs and idempotent imports).
    """

    def __init__(self, provider: str = "fixture", *, seed: str = "demo") -> None:
        self.provider = provider
        self.seed = seed

    def entity_id(self, entity_type: str, key: str) -> str:
        return deterministic_id(entity_type, self.provider, self.seed, key)

    def _base(self, entity_type: str, key: str, *, title: str = "", **extra: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.entity_id(entity_type, key),
            "type": entity_type,
            "title": title,
            "created_at": _stamp(),
            "updated_at": _stamp(),
            "source": {
                "provider": self.provider,
                "source_id": key,
                "adapter": f"{self.provider}@0.1.0",
            },
            "parent_id": None,
        }
        payload.update(extra)
        return payload

    def _custom_field(self, key: str, *, name: str, field_type: str, options: list[str]) -> dict:
        return self._base(
            "custom_field",
            key,
            title=name,
            name=name,
            field_type=field_type,
            options=options,
        )

    def entities(self) -> list[dict[str, Any]]:
        """Every entity in the workspace (parse each with ``parse_entity``)."""
        workspace = self._base("workspace", "workspace", title="Fixture Workspace")

        users = [
            self._base("user", "user-ada", title="Ada Lovelace", email="ada@example.com"),
            self._base("user", "user-grace", title="Grace Hopper", email="grace@example.com"),
        ]

        database = self._base(
            "database",
            "db-tasks",
            title="Tasks",
            schema=[
                self._custom_field(
                    "cf-status", name="Status", field_type="select",
                    options=["Backlog", "In progress", "Done"],
                ),
                self._custom_field(
                    "cf-estimate", name="Estimate", field_type="number", options=[]
                ),
            ],
        )

        records = [
            self._base(
                "database_record",
                "rec-1",
                title="Export the workspace",
                parent_id=database["id"],
                database_id=database["id"],
                custom_fields=[
                    {"name": "Status", "value": "In progress"},
                    {"name": "Estimate", "value": 3},
                ],
            ),
            self._base(
                "database_record",
                "rec-2",
                title="Verify the migration",
                parent_id=database["id"],
                database_id=database["id"],
                custom_fields=[{"name": "Status", "value": "Backlog"}],
            ),
        ]

        attachment = self._base(
            "attachment",
            "att-1",
            title=ATTACHMENT_FILENAME,
            parent_id=self.entity_id("page", "page-1"),
            filename=ATTACHMENT_FILENAME,
            mime_type="application/pdf",
            size=len(ATTACHMENT_PAYLOAD),
            sha256=ATTACHMENT_SHA256,
            download_status="present",
            source_reference=f"{self.provider}:attachments/att-1",
            storage_reference=f"attachments/{self.entity_id('attachment', 'att-1')}.pdf",
            acquisition_status="ACQUIRED",
            acquired_at=_stamp(),
        )

        page_one = self._base(
            "page",
            "page-1",
            title="Getting started",
            content={
                "format": "portad-richtext",
                "value": [
                    {
                        "type": "heading",
                        "level": 2,
                        "spans": [{"text": "Getting started"}],
                    },
                    {
                        "type": "paragraph",
                        "spans": [
                            {"text": "PortaD keeps "},
                            {"text": "provenance", "marks": [{"type": "bold"}]},
                            {"text": " on every entity."},
                        ],
                    },
                    {"type": "image", "attachment_id": attachment["id"]},
                ],
            },
        )
        page_two = self._base(
            "page",
            "page-2",
            title="Appendix",
            parent_id=page_one["id"],
            content={"format": "plain", "value": "Nested under the first page."},
        )

        tag = self._base("tag", "tag-portability", title="portability", color="#177245")

        relations = [
            self._base(
                "relation",
                "rel-1",
                title="",
                **{"from": records[0]["id"], "to": tag["id"], "relation_type": "tags"},
            )
        ]

        entities = [
            workspace,
            *users,
            database,
            *records,
            page_one,
            page_two,
            tag,
            *relations,
            attachment,
        ]
        for entity in entities:
            parse_entity(entity)  # fail fast: fixtures must be schema-valid
        return entities

    def counts(self) -> dict[str, int]:
        """Per-type counts for ``manifest.objects`` (Spec §3.3)."""
        tally = Counter(str(entity["type"]) for entity in self.entities())
        return dict(sorted(tally.items()))


def write_package(
    root: Path | str,
    workspace: SyntheticWorkspace | None = None,
) -> Path:
    """Write a valid ``.portad`` package (entities + manifest + checksums)."""
    ws = workspace or SyntheticWorkspace()
    writer = PackageWriter(Path(root))
    writer.create()
    writer.write_json("entities.json", ws.entities())
    # Payloads are stored under the entity id (the convention every reader
    # uses); the original filename stays on the entity's ``filename`` field.
    writer.write_bytes(
        f"attachments/{ws.entity_id('attachment', 'att-1')}.pdf", ATTACHMENT_PAYLOAD
    )
    writer.write_manifest(
        Manifest(
            version="0.1",
            created_at=STAMP,
            producer=Producer(tool="portad", version=__version__),
            source=ManifestOrigin(provider=ws.provider, adapter=f"{ws.provider}@0.1.0"),
            objects=ws.counts(),
        )
    )
    writer.write_checksums()
    return writer.root


def assert_valid_package(package: Path | str) -> ValidationReport:
    """Validate a package, raising ``AssertionError`` with the failures."""
    report = validate_package(Path(package))
    if not report.ok:
        details = "; ".join(f"[{issue.code}] {issue.message}" for issue in report.errors)
        raise AssertionError(f"{package} is not a valid PortaD package: {details}")
    return report


def load_ids(package: Path | str) -> set[str]:
    """Every entity ID in a package — handy for presence assertions."""
    return load_entities(Path(package)).ids
