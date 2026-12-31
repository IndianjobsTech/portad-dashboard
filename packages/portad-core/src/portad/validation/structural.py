"""Validation levels 1–3 — Spec §15.

- Level 1 (structural): manifest, schema parsing of every entity, manifest
  object counts vs. files, duplicate IDs.
- Level 2 (referential): every ``parent_id``, relation ``from``/``to``,
  ``database_id`` and rich-text ``attachment_id`` resolves (Spec §6.2, §15.2).
- Level 3 (integrity): checksums (Spec §12).

Levels 4 (compatibility) and 5 (migration) arrive with import execution.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from portad.model import Manifest
from portad.storage import (
    DEFAULT_CHECKSUMS_FILE,
    MANIFEST_FILE,
    LoadedEntities,
    PackageError,
    PackageReader,
    load_entities,
    verify_checksums,
)

#: Spec §15 level order
LEVELS = ["structural", "referential", "integrity", "compatibility", "migration"]
#: Levels handled outside ``validate``: compatibility by ``portad transform``
#: (mapping plan), migration by ``portad verify`` (target artifact checks).
PLANNED_LEVELS: list[str] = []


@dataclass
class Issue:
    level: Literal["error", "warning"]
    code: str
    message: str
    path: str | None = None


@dataclass
class ValidationReport:
    package: str
    checks: list[str] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    levels_run: list[str] = field(
        default_factory=lambda: ["structural", "referential", "integrity"]
    )

    @property
    def errors(self) -> list[Issue]:
        return [issue for issue in self.issues if issue.level == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [issue for issue in self.issues if issue.level == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors

    def error(self, code: str, message: str, path: str | None = None) -> None:
        self.issues.append(Issue("error", code, message, path))

    def warning(self, code: str, message: str, path: str | None = None) -> None:
        self.issues.append(Issue("warning", code, message, path))


def check_counts(loaded: LoadedEntities, manifest: Manifest) -> list[Issue]:
    """Level 1: manifest.objects must match what the files actually contain."""
    issues: list[Issue] = []
    counts: Counter[str] = Counter(
        raw["type"] for _, raw in loaded.entities if isinstance(raw.get("type"), str)
    )
    for type_name, expected in sorted(manifest.objects.items()):
        actual = counts.get(type_name, 0)
        if actual != expected:
            issues.append(
                Issue(
                    "error",
                    "COUNT_MISMATCH",
                    f"{type_name}: manifest declares {expected}, files contain {actual}",
                )
            )
    for type_name, actual in sorted(counts.items()):
        if type_name not in manifest.objects:
            issues.append(
                Issue(
                    "error",
                    "UNDECLARED_TYPE",
                    f"{type_name}: {actual} entities present but not declared in manifest.objects",
                )
            )
    return issues


def check_duplicates(loaded: LoadedEntities) -> list[Issue]:
    """Level 1: IDs must be unique within a package (Spec §4.1)."""
    id_counts: Counter[str] = Counter(
        raw["id"] for _, raw in loaded.entities if isinstance(raw.get("id"), str)
    )
    return [
        Issue("error", "DUPLICATE_ID", f"id appears {count} times: {entity_id}")
        for entity_id, count in sorted(id_counts.items())
        if count > 1
    ]


def check_references(entities: list[tuple[str, dict[str, Any]]]) -> tuple[int, list[Issue]]:
    """Level 2: resolve every reference (Spec §15.2). Returns (checked, issues)."""
    known = {
        raw["id"] for _, raw in entities if isinstance(raw.get("id"), str)
    }
    issues: list[Issue] = []
    checked = 0

    def resolve(location: str, label: str, target: Any) -> None:
        nonlocal checked
        if target is None:
            return
        checked += 1
        if not isinstance(target, str) or target not in known:
            issues.append(
                Issue(
                    "error",
                    "UNRESOLVED_REFERENCE",
                    f"{location}: {label} -> {target!r} not found in package",
                    location,
                )
            )

    for location, raw in entities:
        entity_type = raw.get("type")
        entity_id = raw.get("id")
        parent_id = raw.get("parent_id")
        if parent_id is not None and isinstance(entity_id, str) and parent_id == entity_id:
            checked += 1
            issues.append(
                Issue(
                    "error",
                    "SELF_REFERENCE",
                    f"{location}: parent_id references itself ({entity_id!r})",
                    location,
                )
            )
        else:
            resolve(location, "parent_id", parent_id)
        if entity_type == "relation":
            resolve(location, "relation.from", raw.get("from"))
            resolve(location, "relation.to", raw.get("to"))
        if entity_type == "database_record":
            resolve(location, "database_id", raw.get("database_id"))
        if entity_type == "team":
            for member_id in raw.get("member_ids") or []:
                resolve(location, "member_ids[]", member_id)
        if entity_type == "task":
            for assignee_id in raw.get("assignee_ids") or []:
                resolve(location, "assignee_ids[]", assignee_id)
        if entity_type == "comment":
            resolve(location, "thread_id", raw.get("thread_id"))
        if entity_type == "activity":
            resolve(location, "activity.actor_id", raw.get("actor_id"))
            resolve(location, "activity.target_id", raw.get("target_id"))
        content = raw.get("content")
        if isinstance(content, dict) and content.get("format") == "portad-richtext":
            for block in content.get("value") or []:
                if isinstance(block, dict) and block.get("type") == "image":
                    resolve(location, "image.attachment_id", block.get("attachment_id"))

    return checked, issues


def validate_package(package: Path) -> ValidationReport:
    """Run validation levels 1–3 against a package directory (Spec §15)."""
    package = Path(package)
    report = ValidationReport(package=str(package))

    if not package.exists():
        report.error("NOT_FOUND", f"no such path: {package}")
        report.levels_run = []
        return report
    if package.is_file():
        code = "UNSUPPORTED_ARCHIVE" if package.suffix == ".zip" else "NOT_A_PACKAGE"
        message = (
            "zip packages are not supported yet — validate the extracted directory"
            if package.suffix == ".zip"
            else "expected a .portad directory package"
        )
        report.error(code, message)
        report.levels_run = ["structural"]
        return report

    manifest_path = package / MANIFEST_FILE
    if not manifest_path.is_file():
        report.error("MISSING_MANIFEST", f"{MANIFEST_FILE} not found — not a PortaD package?")
        report.levels_run = ["structural"]
        return report

    # --- Level 1: structural -------------------------------------------------
    try:
        # pydantic.ValidationError subclasses ValueError
        manifest = Manifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    except ValueError as exc:
        report.error("INVALID_MANIFEST", f"manifest failed to parse: {exc}", MANIFEST_FILE)
        report.levels_run = ["structural"]
        return report

    report.checks.append("manifest.json present and valid")
    report.checks.append(f"spec version {manifest.version} supported")
    if manifest.is_legacy:
        report.warning(
            "LEGACY_FORMAT",
            'format "openexit" is deprecated — run `portad migrate-manifest` (Spec §16.3)',
            MANIFEST_FILE,
        )

    loaded = load_entities(package)
    structural_ok = True
    for problem in loaded.problems:
        structural_ok = False
        report.error(problem.code, problem.message, problem.path)
    if structural_ok:
        report.checks.append(f"entity files parsed ({len(loaded.entities)} entities)")
    else:
        report.checks.append(f"entity files parsed ({len(loaded.entities)} entities, with errors)")

    for issue in check_counts(loaded, manifest):
        report.issues.append(issue)
        structural_ok = False
    for issue in check_duplicates(loaded):
        report.issues.append(issue)
        structural_ok = False
    if structural_ok and manifest.objects:
        report.checks.append("manifest object counts match files")

    # --- Level 2: referential ------------------------------------------------
    checked, reference_issues = check_references(loaded.entities)
    for issue in reference_issues:
        report.issues.append(issue)
    if not reference_issues:
        report.checks.append(f"{checked} references resolved")

    # --- Level 3: integrity --------------------------------------------------
    if manifest.checksums != DEFAULT_CHECKSUMS_FILE:
        report.warning(
            "UNUSUAL_CHECKSUMS_NAME",
            f"unexpected checksums filename: {manifest.checksums}",
            MANIFEST_FILE,
        )

    checksums_path = package / manifest.checksums
    if not checksums_path.is_file():
        report.error("MISSING_CHECKSUMS", f"{manifest.checksums} not found", manifest.checksums)
        return report

    try:
        checksums = PackageReader(package).load_checksums()
    except PackageError as exc:
        report.error("INVALID_CHECKSUMS", str(exc), manifest.checksums)
        return report

    errors, warnings = verify_checksums(package, checksums)
    for message in errors:
        report.error("INTEGRITY", message)
    for message in warnings:
        report.warning("UNCOVERED_FILE", message)
    if not errors:
        report.checks.append(f"checksums verified ({len(checksums.entries)} files)")

    return report
