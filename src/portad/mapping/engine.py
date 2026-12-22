"""Declarative mapping engine + compatibility plan (review §4.3, Spec §13).

``build_plan`` is the single source of truth for compatibility classes: both
``portad transform`` (readiness report) and the target adapter's import run
derive their decisions from the same plan, so the report cannot drift from
what the import actually does.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib import resources
from typing import Any

import yaml

from portad.model import CompatibilityClass, to_rfc3339_utc

_RANK = {
    CompatibilityClass.PRESERVED: 0,
    CompatibilityClass.TRANSFORMED: 1,
    CompatibilityClass.UNSUPPORTED: 2,
    CompatibilityClass.FAILED: 3,
}


class MappingNotFound(Exception):
    """No bundled rules file matches the requested source/target pair."""


def _worst(classes: list[CompatibilityClass]) -> CompatibilityClass:
    return max(classes, key=lambda item: _RANK[item])


@dataclass
class TargetMapping:
    source: str
    target: str
    rules: dict[str, Any]

    @property
    def entity_map(self) -> dict[str, str]:
        return self.rules.get("entity_map") or {}

    @property
    def status_map(self) -> dict[str, str]:
        return self.rules.get("status_map") or {}

    @property
    def status_property_names(self) -> list[str]:
        return self.rules.get("status_property_names") or []

    @property
    def status_value_fallback(self) -> bool:
        return bool(self.rules.get("status_value_fallback", True))

    @property
    def priority_map(self) -> dict[str, str]:
        return self.rules.get("priority_map") or {}

    @property
    def priority_property_names(self) -> list[str]:
        return self.rules.get("priority_property_names") or []

    @property
    def estimate_property_names(self) -> list[str]:
        return self.rules.get("estimate_property_names") or []

    @property
    def assignee_relations(self) -> list[str]:
        return self.rules.get("assignee_relations") or []

    @property
    def default_issue_status(self) -> str:
        return str(self.rules.get("default_issue_status", "Backlog"))

    @property
    def unsupported_property_types(self) -> list[str]:
        return self.rules.get("unsupported_property_types") or []


def _read_rules(name: str) -> dict[str, Any] | None:
    try:
        text = resources.files("portad.mapping").joinpath("rules", name).read_text(encoding="utf-8")
    except (FileNotFoundError, ModuleNotFoundError):
        return None
    loaded = yaml.safe_load(text)
    return loaded if isinstance(loaded, dict) else {}


def load_mapping(source: str, target: str) -> TargetMapping:
    """Load rules for ``source -> target``.

    Tries the pair-specific file ``rules/{source}_to_{target}.yaml`` first and
    falls back to the target's defaults ``rules/{target}.yaml``, so any source
    adapter can import into a target without shipping its own rules file
    (review §4.3). Raises :class:`MappingNotFound` only when the target has no
    rules at all.
    """
    overrides = _read_rules(f"{source}_to_{target}.yaml")
    defaults = _read_rules(f"{target}.yaml")
    if overrides is None and defaults is None:
        raise MappingNotFound(f"no mapping rules for {source} -> {target}")
    rules = {**(defaults or {}), **(overrides or {})}
    return TargetMapping(source=source, target=target, rules=rules)


@dataclass
class IssueFields:
    """Resolved Huly frontmatter values for one record (used by import too)."""

    status: str
    status_compat: CompatibilityClass = CompatibilityClass.PRESERVED
    status_reason: str = ""
    priority: str | None = None
    priority_compat: CompatibilityClass = CompatibilityClass.PRESERVED
    priority_reason: str = ""
    estimate: float | int | None = None
    estimate_compat: CompatibilityClass = CompatibilityClass.PRESERVED
    estimate_reason: str = ""
    assignee: str | None = None
    assignee_reason: str = ""
    warnings: list[str] = field(default_factory=list)


def resolve_issue_fields(
    record: dict[str, Any],
    mapping: TargetMapping,
    users: dict[str, dict[str, Any]],
    relations_from: dict[str, list[dict[str, Any]]],
) -> IssueFields:
    """Deterministic status/priority/estimate/assignee resolution (rules in YAML)."""
    custom_fields = record.get("custom_fields") or []
    result = IssueFields(status=mapping.default_issue_status)
    warnings: list[str] = []

    # --- status ------------------------------------------------------------
    chosen: dict[str, Any] | None = None
    for name in mapping.status_property_names:
        for entry in custom_fields:
            value = entry.get("value")
            if entry.get("name") == name and isinstance(value, str) and value:
                chosen = entry
                break
        if chosen:
            break
    if chosen is None and mapping.status_value_fallback:
        for entry in custom_fields:
            value = entry.get("value")
            if (
                entry.get("type") == "select"
                and isinstance(value, str)
                and value in mapping.status_map
            ):
                chosen = entry
                break
    if chosen is not None:
        value = str(chosen["value"])
        mapped = mapping.status_map.get(value)
        if mapped is None:
            result.status = mapping.default_issue_status
            result.status_compat = CompatibilityClass.UNSUPPORTED
            result.status_reason = f"status {value!r} has no Huly equivalent"
            warnings.append(result.status_reason)
        elif mapped == value:
            result.status = mapped
        else:
            result.status = mapped
            result.status_compat = CompatibilityClass.TRANSFORMED
            result.status_reason = f"status {value} -> {mapped}"

    # --- priority ----------------------------------------------------------
    priority_value: str | None = None
    for name in mapping.priority_property_names:
        for entry in custom_fields:
            value = entry.get("value")
            if entry.get("name") == name and isinstance(value, str) and value:
                priority_value = value
                break
        if priority_value:
            break
    if priority_value is not None:
        mapped_priority = mapping.priority_map.get(priority_value)
        if mapped_priority is None:
            result.priority = None
            result.priority_compat = CompatibilityClass.UNSUPPORTED
            result.priority_reason = f"priority {priority_value!r} has no Huly equivalent"
            warnings.append(result.priority_reason)
        elif mapped_priority == priority_value:
            result.priority = mapped_priority
        else:
            result.priority = mapped_priority
            result.priority_compat = CompatibilityClass.TRANSFORMED
            result.priority_reason = f"priority {priority_value} -> {mapped_priority}"

    # --- estimate ----------------------------------------------------------
    for name in mapping.estimate_property_names:
        for entry in custom_fields:
            if entry.get("name") != name:
                continue
            value = entry.get("value")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                if value is not None:
                    result.estimate_compat = CompatibilityClass.UNSUPPORTED
                    result.estimate_reason = f"estimate {value!r} is not numeric"
                    warnings.append(result.estimate_reason)
                continue
            result.estimate = value
            result.estimate_compat = CompatibilityClass.TRANSFORMED
            result.estimate_reason = "numeric estimate treated as hours"
        if result.estimate is not None or result.estimate_reason:
            break

    # --- assignee ----------------------------------------------------------
    for relation in relations_from.get(record.get("id", ""), []):
        if relation.get("relation_type") not in mapping.assignee_relations:
            continue
        user = users.get(str(relation.get("to")))
        if user is None:
            warnings.append("assignee references a user missing from the package; skipped")
            continue
        name = user.get("title") or ""
        if name:
            result.assignee = name
            result.assignee_reason = "assignee mapped by full name"
            warnings.append("assignees match by full name — users must already exist in Huly")
        break

    result.warnings = warnings
    return result


@dataclass
class ObjectOutcome:
    portad_id: str
    entity_type: str
    target_kind: str
    compat: CompatibilityClass
    reason: str = ""


@dataclass
class MigrationPlan:
    source: str
    target: str
    outcomes: list[ObjectOutcome] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    issue_fields: dict[str, IssueFields] = field(default_factory=dict)
    property_compatibility: list[dict[str, Any]] = field(default_factory=list)

    @property
    def classes(self) -> Counter:
        counts = Counter(outcome.compat.value for outcome in self.outcomes)
        return Counter(
            {
                name: counts.get(name, 0)
                for name in ("preserved", "transformed", "unsupported", "failed")
            }
        )

    def by_type(self) -> dict[str, dict[str, int]]:
        grouped: dict[str, Counter] = defaultdict(Counter)
        for outcome in self.outcomes:
            grouped[outcome.entity_type][outcome.compat.value] += 1
        return {name: dict(counter) for name, counter in sorted(grouped.items())}

    def to_report(self) -> dict[str, Any]:
        """The ``report.json`` payload (Spec §13.2)."""
        return {
            "report_type": "migration_readiness",
            "source": self.source,
            "target": self.target,
            "generated_at": to_rfc3339_utc(datetime.now(UTC)),
            "objects_total": len(self.outcomes),
            "classes": dict(self.classes),
            "by_type": self.by_type(),
            "property_compatibility": self.property_compatibility,
            "warnings": self.warnings,
        }


def build_plan(
    entities: list[tuple[str, dict[str, Any]]],
    mapping: TargetMapping,
) -> MigrationPlan:
    """Classify every entity against the target (Spec §13)."""
    raws = [raw for _, raw in entities]
    users = {raw["id"]: raw for raw in raws if raw.get("type") == "user"}
    record_ids = {raw["id"] for raw in raws if raw.get("type") == "database_record"}

    relations_from: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for raw in raws:
        if raw.get("type") == "relation":
            relations_from[str(raw.get("from"))].append(raw)

    plan = MigrationPlan(source=mapping.source, target=mapping.target)
    seen_warnings: set[str] = set()

    def warn(message: str) -> None:
        if message and message not in seen_warnings:
            seen_warnings.add(message)
            plan.warnings.append(message)

    # Report unsupported Notion database properties separately.
    for database in raws:
        if mapping.source != "notion" or database.get("type") != "database":
            continue

        metadata = database.get("metadata")
        if not isinstance(metadata, dict):
            continue

        unsupported_properties = metadata.get("notion:unsupported_properties", {})
        if not isinstance(unsupported_properties, dict):
            continue

        database_id = str(database.get("id", "?"))
        database_title = str(database.get("title") or database_id)

        for property_name, definition in sorted(unsupported_properties.items()):
            property_type = definition.get("type") if isinstance(definition, dict) else None
            if property_type not in mapping.unsupported_property_types:
                continue

            reason = (
                f"Notion property type {property_type!r} "
                f"has no supported {mapping.target} equivalent"
            )

            plan.property_compatibility.append(
                {
                    "database_id": database_id,
                    "database_title": database_title,
                    "property": property_name,
                    "property_type": property_type,
                    "source": mapping.source,
                    "target": mapping.target,
                    "classification": CompatibilityClass.UNSUPPORTED.value,
                    "source_definition": definition,
                    "reason": reason,
                }
            )
            warn(f"{database_title}: {property_name} is unsupported by {mapping.target}")

    for raw in raws:
        entity_type = str(raw.get("type"))
        entity_id = str(raw.get("id", "?"))
        title = str(raw.get("title") or entity_id)
        kind = mapping.entity_map.get(entity_type, "none")
        compat = CompatibilityClass.PRESERVED
        reasons: list[str] = []

        if entity_type == "page" and raw.get("parent_id") in record_ids:
            kind = "subissue"
            compat = CompatibilityClass.TRANSFORMED
            reasons.append("page rendered as Huly sub-issue")
        elif entity_type == "database_record":
            fields = resolve_issue_fields(raw, mapping, users, relations_from)
            plan.issue_fields[entity_id] = fields
            kind = "issue"
            compat = _worst(
                [
                    fields.status_compat,
                    fields.priority_compat,
                    fields.estimate_compat,
                ]
            )
            reasons.extend(
                reason
                for reason in (
                    fields.status_reason,
                    fields.priority_reason,
                    fields.estimate_reason,
                    fields.assignee_reason,
                )
                if reason
            )
            if fields.assignee:
                compat = _worst([compat, CompatibilityClass.TRANSFORMED])
            for warning_text in fields.warnings:
                warn(f"{title}: {warning_text}")
        elif entity_type == "user":
            compat = CompatibilityClass.TRANSFORMED
            reasons.append("user carried as a name reference; accounts are not created")
        elif entity_type == "attachment":
            status = raw.get("download_status")
            if status == "present":
                compat = CompatibilityClass.TRANSFORMED
                reasons.append("copied into the space files/ folder and referenced from content")
            else:
                compat = CompatibilityClass.FAILED
                reasons.append(f"attachment unavailable ({status})")
        elif entity_type == "tag":
            compat = CompatibilityClass.UNSUPPORTED
            reasons.append("Huly unified format has no labels")
        elif entity_type == "relation":
            compat = CompatibilityClass.UNSUPPORTED
            if raw.get("relation_type") == "tags":
                reasons.append("label relations are not representable in Huly")
            else:
                reasons.append("cross-links are not representable in Huly")
        elif entity_type == "comment":
            compat = CompatibilityClass.UNSUPPORTED
            reasons.append("comments cannot be imported")
        elif entity_type == "permission":
            compat = CompatibilityClass.UNSUPPORTED
            reasons.append("permissions cannot be imported")
        elif entity_type not in mapping.entity_map:
            compat = CompatibilityClass.UNSUPPORTED
            reasons.append(f"no mapping rule for entity type {entity_type!r}")

        reason = "; ".join(reasons)
        if entity_type != "database_record":
            # Record warnings are already emitted with the title prefixed.
            warn(reason)
        plan.outcomes.append(
            ObjectOutcome(
                portad_id=entity_id,
                entity_type=entity_type,
                target_kind=kind,
                compat=compat,
                reason=reason,
            )
        )

    return plan
