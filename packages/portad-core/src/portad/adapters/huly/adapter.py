"""Huly target adapter — renders a ``.portad`` package as a Unified Import Format workspace.

Huly's recommended migration path (docs.huly.io → import-tool) consumes a
human-readable directory tree: space YAMLs + Markdown documents/issues with
frontmatter. PortaD generates that tree locally; the user then runs Huly's
official Docker import tool — no PortaD-hosted service involved (local-first).
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from portad.adapters import Capabilities
from portad.adapters.sdk import TargetAdapterBase
from portad.mapping import build_plan, load_mapping
from portad.model import CompatibilityClass, to_rfc3339_utc
from portad.reporting import render_markdown
from portad.storage import PackageError, PackageReader, load_entities

ProgressCallback = Callable[[str, int, int], None]

_INVALID_CHARS = set('<>:"/\\|?*')


def sanitize(name: str, fallback: str = "Untitled") -> str:
    """Filesystem-safe name (Windows rules included), capped at 80 chars."""
    cleaned = "".join("_" if ord(c) < 32 or c in _INVALID_CHARS else c for c in name)
    cleaned = cleaned.strip().rstrip(". ")
    if not cleaned:
        return fallback
    return cleaned[:80]


def derive_identifier(title: str, used: set[str]) -> str:
    """Huly project identifier: <=5 uppercase alphanumerics, starts with a letter."""
    base = "".join(char for char in title.upper() if char.isalnum())[:5] or "PROJ"
    if not base[0].isalpha():
        base = "P" + base
        base = base[:5]
    candidate = base
    counter = 1
    while candidate in used:
        suffix = str(counter)
        candidate = (base[: 5 - len(suffix)] + suffix)[:5]
        counter += 1
    used.add(candidate)
    return candidate


def unique_path(folder: Path, filename: str) -> Path:
    """Dedupe within one folder: ``name.ext``, ``name (2).ext``, …"""
    candidate = folder / filename
    if not candidate.exists():
        return candidate
    stem, suffix = Path(filename).stem, Path(filename).suffix
    counter = 2
    while True:
        candidate = folder / f"{stem} ({counter}){suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def resume_path(folder: Path, filename: str, resume: bool) -> Path:
    """With ``resume``, reuse the canonical name instead of deduping into a
    `` (2)`` copy — re-running an import must be idempotent (review §4.6)."""
    candidate = folder / filename
    if resume and candidate.exists():
        return candidate
    return unique_path(folder, filename)


def _dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, default_flow_style=False)


def _frontmatter(data: dict[str, Any], body: str) -> str:
    header = _dump(data)
    text = f"---\n{header}---"
    if body:
        text += f"\n\n{body}"
    return text.rstrip() + "\n"


def _write(
    path: Path,
    text: str,
    written: list[str],
    output: Path,
    *,
    resume: bool = False,
    reused: list[str] | None = None,
) -> str:
    """Write ``text``; with ``resume`` an existing file is kept as-is."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if resume and path.exists():
        relative = path.relative_to(output).as_posix()
        if relative not in written:
            written.append(relative)
        if reused is not None:
            reused.append(relative)
        return relative
    path.write_text(text, encoding="utf-8")
    relative = path.relative_to(output).as_posix()
    written.append(relative)
    return relative


class HulyAdapter(TargetAdapterBase):
    """Target adapter for Huly (review §4.2 interface)."""

    name = "huly"
    version = "0.1.0"
    milestone = "M6"

    def capabilities(self) -> Capabilities:
        return Capabilities(
            supports={
                "pages": True,  # documents / teamspaces
                "databases": True,  # projects
                "records": True,  # issues
                "tasks": True,
                "attachments": True,  # space files/ referenced from markdown
                "users": True,  # assignee by full name only
                "relations": False,  # cross-links not representable; hierarchy yes
                "tags": False,
                "comments": False,
                "permissions": False,
            },
            limits={
                "project_identifier_max": 5,
                "issue_statuses": "Backlog|Todo|In Progress|Done|Canceled",
                "priorities": "Low|Medium|High|Urgent",
            },
        )

    def validate(self, package: Path) -> list[dict[str, str]]:
        """Pre-flight: load problems (errors) + compatibility warnings."""
        loaded = load_entities(Path(package))
        problems = [
            {"level": "error", "code": p.code, "message": p.message} for p in loaded.problems
        ]
        manifest = PackageReader(Path(package)).load_manifest()
        mapping = load_mapping(manifest.source.provider, self.name)
        plan = build_plan(loaded.entities, mapping)
        warnings = [
            {"level": "warning", "code": "COMPATIBILITY", "message": message}
            for message in plan.warnings
        ]
        return problems + warnings

    # --- import -------------------------------------------------------------

    def import_data(
        self,
        package: Path,
        output: Path,
        progress: ProgressCallback | None = None,
        config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Render the package as a Huly UIF workspace directory."""
        package = Path(package)
        output = Path(output)
        options: dict[str, Any] = dict(config or {})
        resume = bool(options.get("resume", False))
        checkpoint = options.get("checkpoint")
        emit = progress or (lambda phase, done, total: None)
        import_warnings: list[str] = []
        reused: list[str] = []

        emit("plan", 0, 0)
        loaded = load_entities(package)
        manifest = PackageReader(package).load_manifest()
        mapping = load_mapping(manifest.source.provider, self.name)
        plan = build_plan(loaded.entities, mapping)
        emit("plan", len(plan.outcomes), len(plan.outcomes))

        raws = [raw for _, raw in loaded.entities]
        by_id = {raw["id"]: raw for raw in raws if isinstance(raw.get("id"), str)}
        children: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for raw in raws:
            parent = raw.get("parent_id")
            if isinstance(parent, str):
                children[parent].append(raw)
        pages = [raw for raw in raws if raw.get("type") == "page"]
        records = [raw for raw in raws if raw.get("type") == "database_record"]
        databases = [raw for raw in raws if raw.get("type") == "database"]
        workspace_entity = next(
            (raw for raw in raws if raw.get("type") == "workspace"), None
        )
        workspace_title = (
            str(workspace_entity.get("title") or "Workspace")
            if workspace_entity
            else "Workspace"
        )
        workspace_id = str(workspace_entity.get("id")) if workspace_entity else None

        written: list[str] = []
        artifacts: dict[str, str] = {}  # portad entity id -> relative artifact path
        output.mkdir(parents=True, exist_ok=True)

        # --- spaces ----------------------------------------------------------
        emit("spaces", 0, max(len(databases) + 1, 1))
        used_identifiers: set[str] = set()
        project_dirs: dict[str, Path] = {}
        project_titles: dict[str, str] = {}
        for database in databases:
            title = str(database.get("title") or "Project")
            identifier = derive_identifier(title, used_identifiers)
            project_dirs[str(database["id"])] = output / sanitize(title, "Project")
            project_titles[str(database["id"])] = title
            project_config = {
                "class": "tracker:class:Project",
                "title": title,
                "identifier": identifier,
                "defaultIssueStatus": mapping.default_issue_status,
            }
            yaml_path = resume_path(output, f"{sanitize(title, 'Project')}.yaml", resume)
            _write(
                yaml_path, _dump(project_config), written, output, resume=resume, reused=reused
            )
            artifacts[str(database["id"])] = yaml_path.relative_to(output).as_posix()
        teamspace_dir = output / sanitize(workspace_title, "Workspace")
        teamspace_config = {"class": "document:class:Teamspace", "title": workspace_title}
        teamspace_path = resume_path(
            output, f"{sanitize(workspace_title, 'Workspace')}.yaml", resume
        )
        _write(
            teamspace_path, _dump(teamspace_config), written, output, resume=resume, reused=reused
        )
        if workspace_id is not None:
            artifacts[workspace_id] = teamspace_path.relative_to(output).as_posix()
        emit("spaces", len(databases) + 1, max(len(databases) + 1, 1))

        def resolve_space(entity_id: str | None) -> Path:
            current = by_id.get(entity_id or "")
            seen = 0
            while current is not None and seen < 64:
                seen += 1
                if current.get("type") == "database":
                    return project_dirs.get(str(current["id"]), teamspace_dir)
                parent = current.get("parent_id")
                if not isinstance(parent, str) or parent not in by_id:
                    break
                current = by_id.get(parent)
            return teamspace_dir

        # --- attachment destinations (pre-pass: bodies need the paths) -------
        referenced: dict[str, set[str]] = defaultdict(set)
        for raw in raws:
            content = raw.get("content")
            if isinstance(content, dict):
                for block in content.get("value") or []:
                    if isinstance(block, dict) and block.get("type") == "image":
                        referenced[str(raw.get("id"))].add(str(block.get("attachment_id")))

        image_paths: dict[str, str] = {}
        links_by_entity: dict[str, list[str]] = defaultdict(list)
        attachments = [raw for raw in raws if raw.get("type") == "attachment"]
        attachments_dir = package / "attachments"
        copied: list[tuple[Path, Path]] = []
        emit("files", 0, max(len(attachments), 1))
        for index, attachment in enumerate(attachments, start=1):
            emit("files", index, len(attachments))
            if attachment.get("download_status") != "present":
                import_warnings.append(
                    f"attachment {attachment.get('filename')!r} not copied "
                    f"({attachment.get('download_status')})"
                )
                continue
            attachment_id = str(attachment.get("id"))
            binary = self._find_binary(
                attachments_dir, attachment_id, str(attachment.get("filename") or "")
            )
            if binary is None:
                import_warnings.append(
                    f"attachment payload missing from package: {attachment.get('filename')!r}"
                )
                continue
            space_dir = resolve_space(str(attachment.get("parent_id")))
            filename = str(attachment.get("filename") or attachment_id)
            if not Path(filename).suffix:
                filename += binary.suffix
            destination = resume_path(
                space_dir / "files", sanitize(filename, attachment_id), resume
            )
            copied.append((binary, destination))
            artifacts[attachment_id] = destination.relative_to(output).as_posix()
            relative = destination.relative_to(space_dir).as_posix()
            image_paths[attachment_id] = relative
            parent_id = str(attachment.get("parent_id"))
            if attachment_id not in referenced.get(parent_id, set()):
                links_by_entity[parent_id].append(f"[{destination.name}]({relative})")

        # --- issues ----------------------------------------------------------
        counters: dict[str, int] = defaultdict(int)

        def body_for(raw: dict[str, Any]) -> str:
            body = render_markdown(raw.get("content"), image_paths)
            links = links_by_entity.get(str(raw.get("id")), [])
            if links:
                body = (body + "\n\n" if body else "") + "\n".join(links)
            return body

        def write_issue(raw: dict[str, Any], folder: Path) -> None:
            counters_key = str(raw.get("_project"))
            number = counters[counters_key] + 1
            counters[counters_key] = number
            title = str(raw.get("title") or "Issue")
            fields = plan.issue_fields.get(str(raw.get("id")))
            frontmatter: dict[str, Any] = {
                "class": "tracker:class:Issue",
                "title": title,
                "status": fields.status if fields else mapping.default_issue_status,
            }
            if fields and fields.priority:
                frontmatter["priority"] = fields.priority
            if fields and fields.assignee:
                frontmatter["assignee"] = fields.assignee
            if fields and fields.estimate is not None:
                estimate: float | int = fields.estimate
                if float(estimate).is_integer():
                    estimate = int(estimate)
                frontmatter["estimation"] = estimate
            stem = f"{number}.{sanitize(title, 'Issue')}"
            relative = _write(
                folder / f"{stem}.md",
                _frontmatter(frontmatter, body_for(raw)),
                written,
                output,
                resume=resume,
                reused=reused,
            )
            artifacts[str(raw.get("id"))] = relative
            emit("issues", sum(counters.values()), max(len(records), 1))
            subissues = [
                child
                for child in children.get(str(raw.get("id")), [])
                if child.get("type") in ("page", "database_record")
            ]
            if subissues:
                subfolder = folder / stem
                for child in sorted(subissues, key=_stable_order):
                    child = dict(child)
                    child["_project"] = counters_key
                    write_issue(child, subfolder)

        emit("issues", 0, len(records))
        for database in databases:
            database_id = str(database["id"])
            project_dir = project_dirs[database_id]
            top = [r for r in records if r.get("database_id") == database_id]
            for record in sorted(top, key=_stable_order):
                record = dict(record)
                record["_project"] = database_id
                write_issue(record, project_dir)
        emit("issues", sum(counters.values()), max(len(records), 1))

        # --- documents -------------------------------------------------------
        # Pages whose parent is a record were already rendered as sub-issues.
        record_children = {
            str(child.get("id"))
            for child in raws
            if child.get("type") == "page" and child.get("parent_id") in plan.issue_fields
        }
        root_pages = [
            page
            for page in pages
            if str(page.get("id")) not in record_children
            and (
                page.get("parent_id") is None
                or page.get("parent_id") not in by_id
                or by_id[str(page.get("parent_id"))].get("type") != "page"
            )
        ]

        def write_document(raw: dict[str, Any], folder: Path) -> None:
            title = str(raw.get("title") or "Document")
            stem = sanitize(title, "Document")
            target = resume_path(folder, f"{stem}.md", resume)
            relative = _write(
                target,
                _frontmatter(
                    {"class": "document:class:Document", "title": title}, body_for(raw)
                ),
                written,
                output,
                resume=resume,
                reused=reused,
            )
            artifacts[str(raw.get("id"))] = relative
            subdocuments = [
                child
                for child in children.get(str(raw.get("id")), [])
                if child.get("type") == "page"
                and str(child.get("id")) not in record_children
            ]
            if subdocuments:
                subfolder = folder / target.stem
                for child in sorted(subdocuments, key=_stable_order):
                    write_document(child, subfolder)

        emit("documents", 0, max(len(root_pages), 1))
        for root_page in sorted(root_pages, key=_stable_order):
            write_document(root_page, teamspace_dir)
        emit("documents", len(root_pages), max(len(root_pages), 1))

        # --- attachment binaries --------------------------------------------
        for source, destination in copied:
            destination.parent.mkdir(parents=True, exist_ok=True)
            relative_binary = destination.relative_to(output).as_posix()
            if resume and destination.exists():
                if relative_binary not in written:
                    written.append(relative_binary)
                reused.append(relative_binary)
                continue
            shutil.copyfile(source, destination)
            written.append(relative_binary)

        # --- report ----------------------------------------------------------
        classes = dict(plan.classes)
        report = {
            "report_type": "migration_import",
            "source": plan.source,
            "target": plan.target,
            "generated_at": to_rfc3339_utc(datetime.now(UTC)),
            "output": str(output),
            "files_written": len(written) + 1,  # includes this report
            "reused_files": len(reused),
            "classes": classes,
            "warnings": plan.warnings + import_warnings,
            "artifacts": artifacts,
            "next_step": (
                "Run Huly's official import tool against this directory "
                "(docs.huly.io → Huly API and other tools → Import Tool)"
            ),
        }
        _write(output / "portad-import-report.json", _json(report), written, output)

        if checkpoint is not None:
            checkpoint.mark("artifacts", files=len(written), reused=len(reused))

        return {
            "output": str(output),
            "files_written": len(written),
            "reused_files": len(reused),
            "projects": len(databases),
            "teamspaces": 1,
            "classes": classes,
            "warnings": plan.warnings + import_warnings,
        }

    # --- verification -------------------------------------------------------

    def verify(self, package: Path, workspace: Path) -> dict[str, Any]:
        """Migration verification — Spec §15 level 5.

        Re-derives the expected artifacts from the package and checks them
        against the generated workspace: presence, titles, and attachment
        checksums.
        """
        package = Path(package)
        workspace = Path(workspace)
        empty = {"checks": [], "errors": [], "warnings": [], "expected": 0, "present": 0}

        loaded = load_entities(package)
        if loaded.problems:
            return {
                **empty,
                "ok": False,
                "errors": [problem.message for problem in loaded.problems[:10]],
            }
        try:
            manifest = PackageReader(package).load_manifest()
        except PackageError as exc:
            return {**empty, "ok": False, "errors": [str(exc)]}

        mapping = load_mapping(manifest.source.provider, self.name)
        plan = build_plan(loaded.entities, mapping)
        by_id = {
            raw["id"]: raw
            for _, raw in loaded.entities
            if isinstance(raw.get("id"), str)
        }

        report_path = workspace / "portad-import-report.json"
        if not report_path.is_file():
            return {
                **empty,
                "ok": False,
                "errors": [
                    f"import report not found: {report_path} — run `portad import` first"
                ],
            }
        report = json.loads(report_path.read_text(encoding="utf-8"))
        artifacts: dict[str, str] = report.get("artifacts") or {}
        if not artifacts:
            return {
                **empty,
                "ok": False,
                "errors": ["import report has no artifact map — re-run `portad import`"],
            }

        errors: list[str] = []
        warnings: list[str] = []
        checks: list[str] = []
        expected = present = title_checks = checksum_checks = 0

        for outcome in plan.outcomes:
            if outcome.target_kind in ("none", "member"):
                continue
            if outcome.compat is CompatibilityClass.FAILED:
                warnings.append(
                    f"{outcome.portad_id}: import was expected to fail ({outcome.reason})"
                )
                continue
            expected += 1
            raw = by_id.get(outcome.portad_id, {})
            relative = artifacts.get(outcome.portad_id)
            if not relative:
                errors.append(
                    f"no artifact recorded for {outcome.entity_type} {outcome.portad_id}"
                )
                continue
            path = workspace / relative
            if not path.is_file():
                errors.append(f"missing artifact: {relative}")
                continue
            present += 1
            if outcome.entity_type == "attachment":
                checksum_checks += 1
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if digest != raw.get("sha256"):
                    errors.append(f"checksum mismatch: {relative}")
            else:
                title_checks += 1
                actual_title = _artifact_title(path)
                expected_title = str(raw.get("title") or "")
                if actual_title is None:
                    errors.append(f"unreadable artifact: {relative}")
                elif actual_title != expected_title:
                    errors.append(
                        f"title mismatch in {relative}: "
                        f"{actual_title!r} != {expected_title!r}"
                    )

        if not errors:
            checks.append(f"{present}/{expected} expected artifacts present")
            if title_checks:
                checks.append(f"{title_checks} titles match the package")
            if checksum_checks:
                checks.append(f"{checksum_checks} attachment checksums verified")

        return {
            "ok": not errors,
            "checks": checks,
            "errors": errors,
            "warnings": warnings,
            "expected": expected,
            "present": present,
        }

    # --- helpers -------------------------------------------------------------

    @staticmethod
    def _find_binary(
        attachments_dir: Path, attachment_id: str, filename: str = ""
    ) -> Path | None:
        """Locate a payload by ID first, then by a safe original filename."""
        if not attachments_dir.is_dir() or attachments_dir.is_symlink():
            return None
        root = attachments_dir.resolve(strict=True)
        expected_root = attachments_dir.parent.resolve(strict=True) / attachments_dir.name
        if root != expected_root:
            return None
        matches = sorted(
            candidate
            for candidate in attachments_dir.iterdir()
            if candidate.name.startswith(f"{attachment_id}.")
            and not candidate.is_symlink()
            and candidate.is_file()
            and candidate.resolve(strict=True).parent == root
        )
        if matches:
            return matches[0]
        if (
            filename
            and filename not in {".", ".."}
            and "/" not in filename
            and "\\" not in filename
            and Path(filename).name == filename
        ):
            candidate = attachments_dir / filename
            if (
                not candidate.is_symlink()
                and candidate.is_file()
                and candidate.resolve(strict=True).parent == root
            ):
                return candidate.resolve(strict=True)
        return None


def _stable_order(raw: dict[str, Any]) -> tuple[str, str]:
    return (str(raw.get("created_at") or ""), str(raw.get("id") or ""))


def _artifact_title(path: Path) -> str | None:
    """Read the frontmatter/config title from a generated artifact."""
    try:
        if path.suffix in (".yaml", ".yml"):
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            title = data.get("title")
            return "" if title is None else str(title)
        if path.suffix == ".md":
            text = path.read_text(encoding="utf-8")
            if not text.startswith("---"):
                return None
            header = text.split("---", 2)[1]
            data = yaml.safe_load(header) or {}
            title = data.get("title")
            return "" if title is None else str(title)
    except (OSError, yaml.YAMLError, IndexError, UnicodeDecodeError):
        return None
    return None


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
