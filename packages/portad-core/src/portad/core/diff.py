"""Package diff engine (Spec §20).

Matches entities across two packages by one of three documented keys:

- ``source`` (default): ``(provider, source_id)`` — stable across re-exports
  of the same source (Spec §4.1); falls back to PortaD ID.
- ``id``: PortaD ID only — strict, for deterministic-ID lineages.
- ``title``: ``(type, title)`` — cross-provider comparison, used by round-trip
  verification where the two packages come from different systems.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from portad.storage import load_entities

MatchMode = Literal["source", "id", "title"]
MATCH_MODES = ("source", "id", "title")


@dataclass
class DiffResult:
    match: str
    added: dict[str, int] = field(default_factory=dict)
    modified: dict[str, list[str]] = field(default_factory=dict)
    deleted: dict[str, int] = field(default_factory=dict)
    unchanged: dict[str, int] = field(default_factory=dict)
    entities_a: int = 0
    entities_b: int = 0
    load_problems: list[str] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return bool(self.added or self.modified or self.deleted)

    @property
    def totals(self) -> dict[str, int]:
        return {
            "added": sum(self.added.values()),
            "modified": sum(len(labels) for labels in self.modified.values()),
            "deleted": sum(self.deleted.values()),
            "unchanged": sum(self.unchanged.values()),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "match": self.match,
            "totals": self.totals,
            "added": dict(sorted(self.added.items())),
            "modified": {key: sorted(labels) for key, labels in sorted(self.modified.items())},
            "deleted": dict(sorted(self.deleted.items())),
            "unchanged": dict(sorted(self.unchanged.items())),
            "entities": {"a": self.entities_a, "b": self.entities_b},
        }

    def summary_lines(self) -> list[str]:
        """Human output per review §20 (ASCII-safe)."""
        lines: list[str] = []
        if self.added:
            lines.append("Added")
            lines.extend(f"  + {count} {name}" for name, count in sorted(self.added.items()))
        if self.modified:
            lines.append("Modified")
            lines.extend(
                f"  ~ {len(labels)} {name}" for name, labels in sorted(self.modified.items())
            )
        if self.deleted:
            lines.append("Deleted")
            lines.extend(f"  - {count} {name}" for name, count in sorted(self.deleted.items()))
        if self.unchanged:
            lines.append("Unchanged")
            lines.extend(
                f"    {count} {name}" for name, count in sorted(self.unchanged.items())
            )
        return lines


def entity_key(raw: dict[str, Any], mode: str) -> tuple[str, ...]:
    if mode == "source":
        source = raw.get("source") or {}
        provider = source.get("provider")
        source_id = source.get("source_id")
        if provider and source_id is not None:
            return ("source", str(provider), str(source_id))
        return ("id", str(raw.get("id")))
    if mode == "id":
        return ("id", str(raw.get("id")))
    return ("title", str(raw.get("type")), str(raw.get("title") or ""))


def _index(entities: list[tuple[str, dict[str, Any]]], mode: str) -> dict[tuple, dict]:
    index: dict[tuple, dict] = {}
    seen: Counter = Counter()
    for _, raw in entities:
        key = entity_key(raw, mode)
        occurrence = seen[key]
        seen[key] += 1
        if occurrence:
            key = (*key, str(occurrence))
        index[key] = raw
    return index


def _type_of(raw: dict[str, Any]) -> str:
    return str(raw.get("type") or "unknown")


def _label(raw: dict[str, Any]) -> str:
    return str(raw.get("title") or raw.get("id") or "?")


def diff_packages(package_a: Path, package_b: Path, match: str = "source") -> DiffResult:
    """Compare two packages entity-by-entity (Spec §20)."""
    if match not in MATCH_MODES:
        raise ValueError(f"match must be one of {MATCH_MODES}, got {match!r}")

    loaded_a = load_entities(Path(package_a))
    loaded_b = load_entities(Path(package_b))
    result = DiffResult(
        match=match,
        entities_a=len(loaded_a.entities),
        entities_b=len(loaded_b.entities),
        load_problems=[
            problem.message for problem in (*loaded_a.problems, *loaded_b.problems)
        ],
    )

    index_a = _index(loaded_a.entities, match)
    index_b = _index(loaded_b.entities, match)

    for key in index_b.keys() - index_a.keys():
        result.added[_type_of(index_b[key])] = result.added.get(_type_of(index_b[key]), 0) + 1
    for key in index_a.keys() - index_b.keys():
        result.deleted[_type_of(index_a[key])] = result.deleted.get(_type_of(index_a[key]), 0) + 1
    for key in index_a.keys() & index_b.keys():
        raw_a, raw_b = index_a[key], index_b[key]
        entity_type = _type_of(raw_a)
        if raw_a == raw_b:
            result.unchanged[entity_type] = result.unchanged.get(entity_type, 0) + 1
        else:
            result.modified.setdefault(entity_type, []).append(_label(raw_a))

    return result
