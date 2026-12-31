"""Package entity loading — shared by validation (Spec §15) and target adapters.

Reads every JSON/JSONL entity file in a package, schema-validates each entity
against the PortaD models, and reports problems without ever raising on bad
data (validation must be able to describe a broken package).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from portad.model import parse_entity

#: Files that are part of a package but are not entity collections.
NON_ENTITY_FILES = {"manifest.json", "checksums.json", "report.json", "mappings.json"}
#: Directories holding binaries, not entities.
EXCLUDED_DIRS = {"attachments", "files"}


@dataclass
class LoadProblem:
    code: str
    message: str
    path: str | None = None


@dataclass
class LoadedEntities:
    #: ``(location, raw dict)`` — location is a relative path (plus ``:line``).
    entities: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    problems: list[LoadProblem] = field(default_factory=list)

    @property
    def ids(self) -> set[str]:
        return {raw["id"] for _, raw in self.entities if isinstance(raw.get("id"), str)}


def _short(error: ValidationError) -> str:
    first = error.errors()[0]
    location = ".".join(str(part) for part in first["loc"])
    return f"{location}: {first['msg']}"


def _ingest(item: Any, location: str, loaded: LoadedEntities) -> None:
    if not isinstance(item, dict):
        loaded.problems.append(
            LoadProblem("MALFORMED_ENTITY", f"not an object: {location}", location)
        )
        return
    try:
        parse_entity(item)
    except ValidationError as exc:
        loaded.problems.append(
            LoadProblem("INVALID_ENTITY", f"{location}: {_short(exc)}", location)
        )
    loaded.entities.append((location, item))


def load_entities(root: Path) -> LoadedEntities:
    """Load and schema-check every entity in a package directory."""
    loaded = LoadedEntities()
    root = Path(root)

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if relative.parts and relative.parts[0] in EXCLUDED_DIRS:
            continue
        if path.name in NON_ENTITY_FILES:
            continue
        rel_str = relative.as_posix()

        if path.suffix == ".jsonl":
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                loaded.problems.append(
                    LoadProblem("BAD_ENCODING", f"not UTF-8: {rel_str}", rel_str)
                )
                continue
            for line_number, line in enumerate(text.splitlines(), start=1):
                if not line.strip():
                    continue
                location = f"{rel_str}:{line_number}"
                try:
                    item = json.loads(line)
                except json.JSONDecodeError as exc:
                    loaded.problems.append(
                        LoadProblem("MALFORMED_FILE", f"{location}: {exc.msg}", location)
                    )
                    continue
                _ingest(item, location, loaded)
            continue

        if path.suffix != ".json":
            continue

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            loaded.problems.append(LoadProblem("MALFORMED_FILE", f"{rel_str}: {exc.msg}", rel_str))
            continue
        except UnicodeDecodeError:
            loaded.problems.append(LoadProblem("BAD_ENCODING", f"not UTF-8: {rel_str}", rel_str))
            continue

        if isinstance(data, list):
            for item in data:
                _ingest(item, rel_str, loaded)
        elif isinstance(data, dict) and "type" in data and "id" in data:
            _ingest(data, rel_str, loaded)
        # Other JSON objects (settings, reports) are not entities — ignored.

    return loaded
