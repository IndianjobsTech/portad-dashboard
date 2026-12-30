"""Notion source adapter â€” inspect + export to ``.portad`` packages (M3).

Flow (review Â§6.2): search inventory â†’ users â†’ schema/tags â†’ pages & records
(blocks + properties) â†’ attachments â†’ manifest + checksums.

Everything is deterministic: IDs derive from Notion UUIDs (Spec Â§4.1), so
re-exporting unchanged data yields identical IDs and ``portad diff`` works.
"""

from __future__ import annotations

import hashlib
import os
import re
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from portad import __version__
from portad.adapters import Capabilities
from portad.adapters.sdk import PackageSink, SourceAdapterBase
from portad.model import (
    Attachment,
    CustomField,
    Database,
    DatabaseRecord,
    DownloadStatus,
    Manifest,
    ManifestOrigin,
    Page,
    Producer,
    Relation,
    SourceRef,
    Tag,
    UnsupportedCustomField,
    User,
    Workspace,
    deterministic_id,
)

from .blocks import NESTED_OBJECT_BLOCKS, convert_block, extension_for
from .client import DEFAULT_BASE_URL, NotionClient, NotionError
from .properties import plain_text, record_property, schema_field, title_from_properties

ProgressCallback = Callable[[str, int, int], None]

_MAX_BLOCK_DEPTH = 6
_SHARD_THRESHOLD = 10_000
_MAX_ATTACHMENT_BYTES = 100 * 1024 * 1024

#: Capabilities considered by the inspect readiness rule (documented, review Â§13).
_RELEVANT_CAPS = (
    "pages",
    "databases",
    "records",
    "attachments",
    "relations",
    "comments",
    "permissions",
)

_STEM = {
    "workspace": "workspace",
    "user": "users",
    "page": "pages",
    "database": "databases",
    "database_record": "records",
    "attachment": "attachments",
    "relation": "relations",
    "tag": "tags",
}


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip()
    return cleaned[:120] or "file"


def _write_entities(
    writer: PackageSink,
    entity_type: str,
    entities: list[Any],
    counts: dict[str, int],
) -> None:
    if not entities:
        return
    stem = _STEM[entity_type]
    dumped = [entity.model_dump(mode="json", by_alias=True) for entity in entities]
    if entity_type == "attachment":
        dumped = [
            {key: value for key, value in payload.items() if value is not None}
            for payload in dumped
        ]
    if entity_type == "database_record" or len(dumped) >= _SHARD_THRESHOLD:
        # Spec Â§2.2: records live under records/; 10k+ entities MUST be JSONL.
        chunks = [dumped[i : i + _SHARD_THRESHOLD] for i in range(0, len(dumped), _SHARD_THRESHOLD)]
        for index, chunk in enumerate(chunks, start=1):
            writer.write_jsonl(f"{stem}/{stem}-{index:05d}.jsonl", chunk)
    else:
        writer.write_json(f"{stem}.json", dumped)
    counts[entity_type] = len(dumped)


class NotionAdapter(SourceAdapterBase):
    """Source adapter for Notion (review Â§4.2 interface)."""

    name = "notion"
    version = "0.1.0"
    milestone = "M3"

    def __init__(self, client: NotionClient):
        self.client = client

    @classmethod
    def from_env(cls) -> NotionAdapter:
        token = os.environ.get("NOTION_TOKEN", "")
        base_url = os.environ.get("NOTION_BASE_URL") or DEFAULT_BASE_URL
        return cls(NotionClient(token, base_url=base_url))

    def capabilities(self) -> Capabilities:
        return Capabilities(
            supports={
                "pages": True,
                "databases": True,
                "records": True,
                "attachments": True,
                "relations": True,
                "users": True,
                "tags": True,
                "comments": False,  # Notion comments API is per-block; M3 scope
                "permissions": False,
            },
            limits={"max_attachment_size": _MAX_ATTACHMENT_BYTES},
        )

    # --- inspect ---------------------------------------------------------

    def inspect(self, config: dict[str, Any] | None = None) -> dict[str, Any]:
        """Readiness overview (review Â§48): counts + documented compatibility rule."""
        del config
        results = list(self.client.search())
        users = list(self.client.users())

        counts: Counter[str] = Counter()
        for obj in results:
            if obj.get("object") == "database":
                counts["databases"] += 1
            elif (obj.get("parent") or {}).get("type") == "database_id":
                counts["records"] += 1
            else:
                counts["pages"] += 1
        counts["users"] = len(users)

        supports = self.capabilities().supports
        unsupported = [cap for cap in _RELEVANT_CAPS if not supports.get(cap)]
        supported = [cap for cap in _RELEVANT_CAPS if supports.get(cap)]
        preserved_pct = round(100 * len(supported) / len(_RELEVANT_CAPS))

        return {
            "provider": self.name,
            "counts": dict(counts),
            "compatibility": {
                "preserved_pct": preserved_pct,
                "supported": supported,
                "unsupported": unsupported,
            },
            "warnings": [
                f"{cap}: not exported by this adapter (unsupported)" for cap in unsupported
            ],
            "readiness": "READY" if not unsupported else "REVIEW REQUIRED",
        }

    def normalize(self, raw: dict[str, Any]) -> dict[str, Any] | None:
        """Normalize one Notion block into a portad-richtext value block."""
        value, _, _ = convert_block(raw)
        return value

    # --- export ----------------------------------------------------------

    def export(
        self,
        config: dict[str, Any],
        writer: PackageSink,
        progress: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        """Export the visible Notion workspace into a ``.portad`` package."""
        emit = progress or (lambda phase, done, total: None)
        include_attachments = bool(config.get("attachments", True))
        max_bytes = int(config.get("max_attachment_size", _MAX_ATTACHMENT_BYTES))
        resume = bool(config.get("resume", False))
        checkpoint = config.get("checkpoint")

        def mark(phase: str, **facts: Any) -> None:
            if checkpoint is not None:
                checkpoint.mark(phase, **facts)

        warnings: list[str] = []
        seen: set[str] = set()

        def warn(message: str) -> None:
            if message not in seen:
                seen.add(message)
                warnings.append(message)

        now = datetime.now(UTC)

        emit("search", 0, 0)
        results = list(self.client.search())
        databases = [obj for obj in results if obj.get("object") == "database"]
        pages = [obj for obj in results if obj.get("object") == "page"]
        emit("search", len(results), len(results))

        emit("users", 0, 0)
        raw_users = list(self.client.users())
        emit("users", len(raw_users), len(raw_users))
        mark("fetched", pages=len(pages), databases=len(databases), users=len(raw_users))

        # --- stable ID map (Spec Â§4.1): every source object is pre-assigned ---
        id_map: dict[str, str] = {}
        for db in databases:
            id_map[db["id"]] = deterministic_id("database", db["id"])
        for page in pages:
            kind = (
                "database_record"
                if (page.get("parent") or {}).get("type") == "database_id"
                else "page"
            )
            id_map[page["id"]] = deterministic_id(kind, page["id"])
        for user in raw_users:
            id_map[user["id"]] = deterministic_id("user", user["id"])

        workspace = self._workspace(pages, now)
        user_entities = self._users(raw_users, now)
        db_entities, tag_entities, tag_ids = self._databases(databases, now)

        page_entities: list[Page] = []
        record_entities: list[DatabaseRecord] = []
        relation_entities: list[Relation] = []
        pending_attachments: list[dict[str, Any]] = []

        total_pages = len(pages)
        emit("blocks", 0, total_pages)
        for index, page in enumerate(pages, start=1):
            self._convert_page(
                page,
                id_map=id_map,
                tag_ids=tag_ids,
                pages_out=page_entities,
                records_out=record_entities,
                relations_out=relation_entities,
                attachments_out=pending_attachments,
                warn=warn,
            )
            emit("blocks", index, total_pages)

        attachment_entities, reused_attachments = self._attachments(
            pending_attachments,
            writer=writer,
            include=include_attachments,
            max_bytes=max_bytes,
            warn=warn,
            emit=emit,
            resume=resume,
        )
        mark(
            "attachments",
            downloaded=len(attachment_entities) - reused_attachments,
            reused=reused_attachments,
        )

        counts: dict[str, int] = {}
        for entity_type, entities in (
            ("workspace", [workspace]),
            ("user", user_entities),
            ("page", page_entities),
            ("database", db_entities),
            ("database_record", record_entities),
            ("attachment", attachment_entities),
            ("relation", relation_entities),
            ("tag", tag_entities),
        ):
            _write_entities(writer, entity_type, entities, counts)
        mark("entities", files=len(counts), objects=dict(counts))

        manifest = Manifest(
            version="0.1",
            created_at=now,
            producer=Producer(tool="portad", version=__version__),
            source=ManifestOrigin(provider="notion", adapter=f"notion@{self.version}"),
            objects=counts,
        )
        writer.write_manifest(manifest)
        writer.write_checksums()

        stats = Counter(entity.download_status for entity in attachment_entities)
        if stats.get(DownloadStatus.FAILED):
            warnings.append(f"{stats[DownloadStatus.FAILED]} attachments failed to download")
        if stats.get(DownloadStatus.SKIPPED):
            warnings.append(f"{stats[DownloadStatus.SKIPPED]} attachments skipped")

        return {
            "objects": counts,
            "warnings": warnings,
            "attachments": dict(stats),
            "reused_attachments": reused_attachments,
            "package": str(writer.root),
        }

    # --- helpers ---------------------------------------------------------

    def _workspace(self, pages: list[dict[str, Any]], now: datetime) -> Workspace:
        created_candidates: list[Any] = [
            page.get("created_time") for page in pages if page.get("created_time")
        ]
        created: Any = min(created_candidates) if created_candidates else now
        return Workspace(
            id=deterministic_id("workspace", "notion"),
            title="Notion Workspace",
            created_at=created,
            updated_at=now,
            source=SourceRef(
                provider="notion", source_id="workspace", adapter=f"notion@{self.version}"
            ),
        )

    def _users(self, raw_users: list[dict[str, Any]], now: datetime) -> list[User]:
        entities: list[User] = []
        for raw in raw_users:
            entities.append(
                User(
                    id=deterministic_id("user", raw["id"]),
                    title=raw.get("name") or "",
                    email=(raw.get("person") or {}).get("email"),
                    created_at=now,
                    updated_at=now,
                    source=SourceRef(
                        provider="notion", source_id=raw["id"], adapter=f"notion@{self.version}"
                    ),
                )
            )
        return entities

    def _databases(
        self,
        databases: list[dict[str, Any]],
        now: datetime,
    ) -> tuple[list[Database], list[Tag], dict[tuple[str, str, str], str]]:
        db_entities: list[Database] = []
        tag_entities: list[Tag] = []
        tag_ids: dict[tuple[str, str, str], str] = {}

        for db in databases:
            created = db.get("created_time") or now
            updated = db.get("last_edited_time") or created
            fields: list[CustomField | UnsupportedCustomField] = []
            unsupported: dict[str, Any] = {}

            for key, definition in (db.get("properties") or {}).items():
                mapped = schema_field(definition)
                if mapped is None:
                    unsupported[key] = definition
                    fields.append(
                        UnsupportedCustomField(
                            name=key,
                            source_provider="notion",
                            source_type=definition.get("type"),
                            source_definition=definition,
                        )
                    )
                    continue
                field_type, options = mapped
                fields.append(
                    CustomField(
                        id=deterministic_id("custom_field", db["id"], key),
                        name=key,
                        field_type=field_type,  # type: ignore[arg-type]
                        options=[option["name"] for option in options],
                        created_at=created,
                        updated_at=updated,
                        source=SourceRef(
                            provider="notion",
                            source_id=f"{db['id']}:{key}",
                            adapter=f"notion@{self.version}",
                        ),
                    )
                )
                for option in options:
                    if not option["name"]:
                        continue
                    lookup = (db["id"], key, option["name"])
                    tag_ids[lookup] = deterministic_id("tag", db["id"], key, option["name"])
                    tag_entities.append(
                        Tag(
                            id=tag_ids[lookup],
                            title=option["name"],
                            color=option.get("color"),
                            created_at=created,
                            updated_at=updated,
                            source=SourceRef(
                                provider="notion",
                                source_id=f"{db['id']}:{key}:{option['name']}",
                                adapter=f"notion@{self.version}",
                            ),
                            metadata={"notion:database": db["id"], "notion:property": key},
                        )
                    )

            metadata: dict[str, Any] = {}
            if unsupported:
                metadata["notion:unsupported_properties"] = unsupported

            db_entities.append(
                Database(
                    id=id_map_database(db),
                    title=plain_text(db.get("title")),
                    created_at=created,
                    updated_at=updated,
                    source=SourceRef(
                        provider="notion", source_id=db["id"], adapter=f"notion@{self.version}"
                    ),
                    schema=fields,  # type: ignore[call-arg]
                    metadata=metadata,
                )
            )
        return db_entities, tag_entities, tag_ids

    def _convert_page(
        self,
        page: dict[str, Any],
        *,
        id_map: dict[str, str],
        tag_ids: dict[tuple[str, str, str], str],
        pages_out: list[Page],
        records_out: list[DatabaseRecord],
        relations_out: list[Relation],
        attachments_out: list[dict[str, Any]],
        warn: Callable[[str], None],
    ) -> None:
        page_uuid = page["id"]
        portad_id = id_map[page_uuid]
        parent = page.get("parent") or {}
        parent_type = parent.get("type")
        parent_id = None
        if isinstance(parent_type, str) and parent_type in ("page_id", "database_id"):
            parent_key = parent.get(parent_type)
            if isinstance(parent_key, str):
                parent_id = id_map.get(parent_key)
        is_record = parent_type == "database_id"
        database_uuid = parent.get("database_id") if is_record else None

        created = page.get("created_time") or datetime.now(UTC)
        updated = page.get("last_edited_time") or created
        source = SourceRef(provider="notion", source_id=page_uuid, adapter=f"notion@{self.version}")
        title = title_from_properties(page.get("properties") or {})

        custom_fields: list[dict[str, Any]] = []
        unsupported_properties: dict[str, Any] = {}
        for key, prop in (page.get("properties") or {}).items():
            conversion = record_property(
                key,
                prop,
                record_uuid=page_uuid,
                database_uuid=database_uuid,
                id_map=id_map,
                tag_ids=tag_ids,
            )
            if conversion["unsupported"]:
                warn(f"unsupported property type: {prop.get('type')}")
                unsupported_properties[key] = prop
            if conversion["field"]:
                custom_fields.append(conversion["field"])
            for rel in conversion["relations"]:
                relations_out.append(
                    Relation(
                        id=deterministic_id("relation", rel["source_key"]),
                        from_=portad_id,
                        to=rel["to"],
                        relation_type=rel["type"],
                        created_at=created,
                        updated_at=updated,
                        source=SourceRef(
                            provider="notion",
                            source_id=rel["source_key"],
                            adapter=f"notion@{self.version}",
                        ),
                        metadata={"notion:property": key},
                    )
                )
            for tag_id in conversion["tags"]:
                relations_out.append(
                    Relation(
                        id=deterministic_id("relation", page_uuid, "tag", tag_id),
                        from_=portad_id,
                        to=tag_id,
                        relation_type="tags",
                        created_at=created,
                        updated_at=updated,
                        source=SourceRef(
                            provider="notion",
                            source_id=f"{page_uuid}:tag:{tag_id}",
                            adapter=f"notion@{self.version}",
                        ),
                        metadata={"notion:property": key},
                    )
                )
            for att in conversion["attachments"]:
                attachments_out.append(
                    {
                        "id": deterministic_id("attachment", att["source_key"]),
                        "url": att["url"],
                        "filename": att["name"],
                        "mime_type": "application/octet-stream",
                        "parent_id": portad_id,
                        "source_id": att["source_id"],
                        "source_reference": att["source_reference"],
                        "original_url": att["url"] or None,
                        "created_at": created,
                        "updated_at": updated,
                    }
                )

        value_blocks: list[dict[str, Any]] = []
        for block in self._fetch_blocks(page_uuid):
            converted, descriptor, unsupported_type = convert_block(block)
            if unsupported_type is not None:
                warn(f"unsupported block type: {unsupported_type}")
                continue
            if converted:
                value_blocks.append(converted)
            if descriptor:
                attachments_out.append(
                    {
                        **descriptor,
                        "parent_id": portad_id,
                        "created_at": created,
                        "updated_at": updated,
                    }
                )

        content: dict[str, Any] | None = (
            {"format": "portad-richtext", "value": value_blocks} if value_blocks else None
        )

        if is_record:
            database_id = id_map.get(database_uuid or "")
            if database_id is None:
                warn(f"record {page_uuid} references an unknown database")
            records_out.append(
                DatabaseRecord(
                    id=portad_id,
                    database_id=database_id or "",
                    title=title,
                    parent_id=parent_id,
                    content=content,  # type: ignore[arg-type]
                    custom_fields=custom_fields,
                    created_at=created,
                    updated_at=updated,
                    source=source,
                    metadata=(
                        {"notion:unsupported_properties": unsupported_properties}
                        if unsupported_properties else {}
                    ),
                )
            )
        else:
            pages_out.append(
                Page(
                    id=portad_id,
                    title=title,
                    parent_id=parent_id,
                    content=content,  # type: ignore[arg-type]
                    custom_fields=custom_fields,
                    created_at=created,
                    updated_at=updated,
                    source=source,
                    metadata=(
                        {"notion:unsupported_properties": unsupported_properties}
                        if unsupported_properties else {}
                    ),
                )
            )

    def _fetch_blocks(self, block_id: str) -> list[dict[str, Any]]:
        collected: list[dict[str, Any]] = []
        self._collect(block_id, collected, depth=0)
        return collected

    def _collect(self, block_id: str, acc: list[dict[str, Any]], depth: int) -> None:
        if depth > _MAX_BLOCK_DEPTH:
            return
        for block in self.client.block_children(block_id):
            acc.append(block)
            if block.get("has_children") and block.get("type") not in NESTED_OBJECT_BLOCKS:
                self._collect(block["id"], acc, depth + 1)

    def _attachments(
        self,
        pending: list[dict[str, Any]],
        *,
        writer: PackageSink,
        include: bool,
        max_bytes: int,
        warn: Callable[[str], None],
        emit: ProgressCallback,
        resume: bool = False,
    ) -> tuple[list[Attachment], int]:
        """Download pending attachments; on resume, reuse this run's downloads.

        Reuse is only offered for files this run already wrote (the caller
        gates ``resume`` on a matching checkpoint) and every adopted file is
        read back in full, so its digest is recomputed rather than trusted.
        """
        entities: list[Attachment] = []
        reused = 0
        total = len(pending)
        emit("attachments", 0, total)
        for index, item in enumerate(pending, start=1):
            status = "present"
            data = b""
            adopted = False
            extension = extension_for(item["mime_type"])
            existing = writer.root / "attachments" / f"{item['id']}{extension}"
            if resume and include and existing.is_file():
                try:
                    data = existing.read_bytes()
                except OSError:
                    data = b""
                if data:
                    adopted = True
            if not adopted:
                if not include:
                    status = "skipped"
                elif not item["url"]:
                    status = "failed"
                else:
                    try:
                        data = self.client.download(item["url"])
                        if len(data) > max_bytes:
                            status = "skipped"
                            data = b""
                            warn(f"attachment exceeds size limit, skipped: {item['filename']}")
                    except NotionError:
                        status = "failed"
                        data = b""
                        warn(
                            "attachment download failed: "
                            f"{_safe_filename(item['filename'])}"
                        )

            if status == "present":
                digest = hashlib.sha256(data).hexdigest()
                size = len(data)
                if adopted:
                    reused += 1
                else:
                    writer.write_bytes(f"attachments/{item['id']}{extension}", data)
                storage_reference = f"attachments/{item['id']}{extension}"
                acquisition_status = "ACQUIRED"
                acquired_at = None
            else:
                digest = "0" * 64
                size = 0
                storage_reference = None
                acquired_at = None
                acquisition_status = "FAILED" if status == "failed" else "UNAVAILABLE"

            entities.append(
                Attachment(
                    id=item["id"],
                    filename=_safe_filename(item["filename"]),
                    file_name=_safe_filename(item["filename"]),
                    mime_type=item["mime_type"],
                    media_type=item["mime_type"],
                    size=size,
                    file_size=size,
                    sha256=digest,
                    checksum=digest,
                    download_status=status,  # type: ignore[arg-type]
                    acquisition_status=acquisition_status,  # type: ignore[arg-type]
                    source_reference=item["source_reference"],
                    original_url=item["url"] or None,
                    storage_reference=storage_reference,
                    acquired_at=acquired_at,
                    parent_id=item["parent_id"],
                    created_at=item["created_at"],
                    updated_at=item["updated_at"],
                    source=SourceRef(
                        provider="notion",
                        source_id=item["source_id"],
                        adapter=f"notion@{self.version}",
                    ),
                )
            )
            emit("attachments", index, total)
        return entities, reused


def id_map_database(db: dict[str, Any]) -> str:
    """Stable database ID (split out for readability/testability)."""
    return deterministic_id("database", db["id"])
