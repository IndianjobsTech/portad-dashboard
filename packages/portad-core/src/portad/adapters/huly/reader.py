"""Huly Unified Import Format → PortaD entities (round-trip, Spec §37).

Reads a generated UIF workspace back into neutral entities so round-trip
tests can measure real portability:

```text
Notion → .portad → Huly UIF → .portad → diff(original, roundtrip)
```

Reverse mapping choices are documented and deterministic:

- issue/document bodies become ``plain`` content (lossy by design — the
  original rich text is not reconstructed)
- nested issues become ``page`` entities (mirroring how sources nest them)
- assignee frontmatter becomes a ``custom:owner`` relation + user entity
- space ``files/`` become attachments parented to the space root
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml

from portad.model import deterministic_id, to_rfc3339_utc

_MIME_BY_SUFFIX = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
    ".mp4": "video/mp4",
    ".zip": "application/zip",
    ".txt": "text/plain",
    ".csv": "text/csv",
}

PROVIDER = "huly"
ADAPTER = "huly@0.1.0"


def _timestamp(path: Path) -> str:
    from datetime import UTC, datetime

    return to_rfc3339_utc(datetime.fromtimestamp(path.stat().st_mtime, tz=UTC))


def _entity(
    entity_type: str,
    entity_id: str,
    title: str,
    path: Path,
    source_id: str,
    *,
    parent_id: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    stamp = _timestamp(path)
    data: dict[str, Any] = {
        "id": entity_id,
        "type": entity_type,
        "title": title,
        "created_at": stamp,
        "updated_at": stamp,
        "source": {"provider": PROVIDER, "source_id": source_id, "adapter": ADAPTER},
    }
    if parent_id is not None:
        data["parent_id"] = parent_id
    data.update(extra)
    return data


def _parse_md(path: Path) -> tuple[dict[str, Any], str]:
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        parts = text.split("---", 2)
        header = yaml.safe_load(parts[1]) or {}
        body = parts[2].strip() if len(parts) > 2 else ""
        return header, body
    return {}, text.strip()


def _issue_fields(header: dict[str, Any]) -> list[dict[str, Any]]:
    fields: list[dict[str, Any]] = []
    if header.get("status"):
        fields.append({"name": "Status", "type": "select", "value": str(header["status"])})
    if header.get("priority"):
        fields.append({"name": "Priority", "type": "select", "value": str(header["priority"])})
    if header.get("estimation") is not None:
        fields.append({"name": "Estimate", "type": "number", "value": header["estimation"]})
    return fields


def _body_content(body: str) -> dict[str, Any] | None:
    return {"format": "plain", "value": body} if body else None


def read_workspace(root: Path) -> list[dict[str, Any]]:
    """Parse a Huly UIF workspace directory into PortaD entities."""
    root = Path(root)
    entities: list[dict[str, Any]] = []
    relations: list[dict[str, Any]] = []
    users: dict[str, str] = {}

    space_configs: list[tuple[Path, dict[str, Any]]] = []
    for yaml_path in sorted(root.glob("*.yaml")) + sorted(root.glob("*.yml")):
        data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
        if isinstance(data, dict) and data.get("class"):
            space_configs.append((yaml_path, data))

    teamspace = next(
        (entry for entry in space_configs if entry[1].get("class") == "document:class:Teamspace"),
        None,
    )
    workspace_title = str(teamspace[1].get("title") or "Workspace") if teamspace else "Workspace"
    workspace_ref = teamspace[0] if teamspace else root
    workspace_id = deterministic_id("workspace", f"{PROVIDER}:workspace:{workspace_title}")
    entities.append(
        _entity(
            "workspace",
            workspace_id,
            workspace_title,
            workspace_ref,
            f"workspace:{workspace_title}",
        )
    )

    def read_folder(
        folder: Path,
        *,
        parent_id: str | None,
        database_id: str | None,
        space_root_id: str,
    ) -> None:
        for md_path in sorted(folder.glob("*.md")):
            header, body = _parse_md(md_path)
            css_class = str(header.get("class") or "")
            title = str(header.get("title") or md_path.stem)
            relative = md_path.relative_to(root).as_posix()
            entity_id: str
            entity_type: str
            effective_parent = parent_id

            if css_class == "tracker:class:Issue" and database_id is not None and not parent_id:
                entity_type = "database_record"
                entity_id = deterministic_id("database_record", f"{PROVIDER}:{relative}")
                effective_parent = database_id  # top-level issues live in the project
                extra: dict[str, Any] = {
                    "database_id": database_id,
                    "custom_fields": _issue_fields(header),
                    "content": _body_content(body),
                }
            elif css_class in ("tracker:class:Issue", "document:class:Document"):
                entity_type = "page"
                entity_id = deterministic_id("page", f"{PROVIDER}:{relative}")
                extra = {"content": _body_content(body)}
            else:
                continue  # Spec: files without a required class are skipped

            entities.append(
                _entity(
                    entity_type,
                    entity_id,
                    title,
                    md_path,
                    relative,
                    parent_id=effective_parent,
                    **extra,
                )
            )

            assignee = header.get("assignee")
            if assignee:
                name = str(assignee)
                if name not in users:
                    user_id = deterministic_id("user", f"{PROVIDER}:user:{name}")
                    users[name] = user_id
                    entities.append(
                        _entity(
                            "user",
                            user_id,
                            name,
                            md_path,
                            f"user:{name}",
                        )
                    )
                relations.append(
                    _entity(
                        "relation",
                        deterministic_id("relation", f"{PROVIDER}:{relative}:assignee"),
                        "",
                        md_path,
                        f"{relative}:assignee",
                        **{
                            "from": entity_id,
                            "to": users[name],
                            "relation_type": "custom:owner",
                        },
                    )
                )

            child_folder = folder / md_path.stem
            if child_folder.is_dir():
                read_folder(
                    child_folder,
                    parent_id=entity_id,
                    database_id=database_id,
                    space_root_id=space_root_id,
                )

        # Space-level attachments (files/ lives directly under the space folder)
        files_dir = folder / "files"
        if files_dir.is_dir() and parent_id is None:
            for binary in sorted(files_dir.iterdir()):
                if not binary.is_file():
                    continue
                data = binary.read_bytes()
                relative = binary.relative_to(root).as_posix()
                attachment_id = deterministic_id("attachment", f"{PROVIDER}:{relative}")
                entities.append(
                    _entity(
                        "attachment",
                        attachment_id,
                        "",
                        binary,
                        relative,
                        parent_id=space_root_id,
                        filename=binary.name,
                        mime_type=_MIME_BY_SUFFIX.get(
                            binary.suffix.lower(), "application/octet-stream"
                        ),
                        file_name=binary.name,
                        media_type=_MIME_BY_SUFFIX.get(
                            binary.suffix.lower(), "application/octet-stream"
                        ),
                        size=len(data),
                        file_size=len(data),
                        sha256=hashlib.sha256(data).hexdigest(),
                        checksum=hashlib.sha256(data).hexdigest(),
                        download_status="present",
                        source_reference=relative,
                    )
                )

    for yaml_path, config in space_configs:
        css_class = str(config.get("class"))
        title = str(config.get("title") or yaml_path.stem)
        space_dir = root / yaml_path.stem
        if css_class == "tracker:class:Project":
            database_id = deterministic_id("database", f"{PROVIDER}:project:{title}")
            entities.append(
                _entity(
                    "database",
                    database_id,
                    title,
                    yaml_path,
                    f"project:{title}",
                    schema=[],
                )
            )
            if space_dir.is_dir():
                read_folder(
                    space_dir,
                    parent_id=None,
                    database_id=database_id,
                    space_root_id=database_id,
                )
        elif css_class == "document:class:Teamspace" and space_dir.is_dir():
            read_folder(
                space_dir,
                parent_id=None,
                database_id=None,
                space_root_id=workspace_id,
            )

    entities.extend(relations)
    return entities
