"""PortaD CLI — command surface per review §4.1 / spec review doc §1.1.

Exit codes: 0 success · 1 validation/usage error · 2 not implemented yet.
"""

from __future__ import annotations

import errno
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from portad import __version__
from portad.adapters import all_adapters, create_adapter, has_adapter
from portad.adapters.notion import NotionAuthError, NotionError
from portad.adapters.sdk import AdapterError
from portad.core.checkpoint import CheckpointStore
from portad.mapping import MappingNotFound, build_plan, load_mapping
from portad.model import TargetRef, to_rfc3339_utc
from portad.reporting import render_report_html
from portad.security import redact
from portad.storage import (
    MANIFEST_FILE,
    PackageError,
    PackageReader,
    PackageWriter,
    is_package_dir,
    load_entities,
)
from portad.validation import PLANNED_LEVELS, validate_package

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_NOT_IMPLEMENTED = 2

app = typer.Typer(
    name="portad",
    help="PortaD — local-first data portability and migration toolkit.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()


def main() -> None:
    try:
        app()
    except OSError as exc:
        # Windows reports EINVAL (not EPIPE) when a consumer like
        # `portad ... | head` closes the pipe mid-write.
        if exc.errno in (errno.EPIPE, errno.EINVAL) and not sys.stdout.isatty():
            try:
                os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            except OSError:
                pass
            raise SystemExit(0) from None
        raise


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"portad {__version__} (spec 0.1)")
        raise typer.Exit(code=EXIT_OK)


def _stub(command: str, milestone: str) -> None:
    console.print(f"[yellow]not implemented yet[/yellow] — `{command}` is planned for {milestone}.")
    raise typer.Exit(code=EXIT_NOT_IMPLEMENTED)


@app.callback()
def _root(
    version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_version_callback, is_eager=True, help="Show version and exit."
        ),
    ] = False,
) -> None:
    """PortaD — local-first data portability and migration toolkit."""


@app.command()
def providers() -> None:
    """List known source/target adapters."""
    table = Table(title="PortaD providers")
    table.add_column("Provider")
    table.add_column("Direction")
    table.add_column("Status")
    table.add_column("Milestone")
    for info in sorted(all_adapters().values(), key=lambda item: item.name):
        table.add_row(info.name, info.direction.value, info.status, info.milestone)
    console.print(table)


@app.command()
def inspect(
    target: Annotated[str, typer.Argument(help="Provider name or .portad package path.")],
) -> None:
    """Inspect a provider's readiness or a package's manifest."""
    path = Path(target)
    if is_package_dir(path):
        manifest = PackageReader(path).load_manifest()
        table = Table(title=f"PortaD package — {path.name}")
        table.add_column("Field")
        table.add_column("Value")
        table.add_row("format", manifest.format)
        table.add_row("spec version", manifest.version)
        table.add_row("created_at", manifest.created_at.isoformat())
        producer = f"{manifest.producer.tool} {manifest.producer.version or ''}".strip()
        table.add_row("producer", producer)
        table.add_row("source", f"{manifest.source.provider} ({manifest.source.adapter})")
        if manifest.target:
            table.add_row("target", manifest.target.provider)
        for entity_type, count in sorted(manifest.objects.items()):
            table.add_row(entity_type, str(count))
        console.print(table)
        raise typer.Exit(code=EXIT_OK)

    info = all_adapters().get(target)
    if info is None:
        console.print(f"[red]unknown provider[/red]: {target} — run `portad providers`")
        raise typer.Exit(code=EXIT_ERROR)
    adapter = _adapter_or_exit(target, f"inspect {target}")
    if not hasattr(adapter, "inspect"):
        _render_capabilities(adapter.capabilities())
        raise typer.Exit(code=EXIT_OK)
    try:
        result = adapter.inspect({})
    except NotionError as exc:
        console.print(f"[red]ERROR[/red] [{exc.code}] {redact(str(exc))}")
        raise typer.Exit(code=EXIT_ERROR) from exc
    _render_provider_inspect(result)


def _render_provider_inspect(result: dict) -> None:
    """Readiness output per review §48 (ASCII-safe for legacy consoles)."""
    console.print("[bold]PortaD[/bold] inspect")
    console.print("-" * 40)
    table = Table()
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("Provider", str(result["provider"]))
    counts = result["counts"]
    table.add_row("Objects", str(sum(counts.values())))
    for key, value in sorted(counts.items()):
        table.add_row(key, str(value))
    compatibility = result["compatibility"]
    table.add_row("Compatibility", f"Preserved {compatibility['preserved_pct']}%")
    table.add_row("Readiness", str(result["readiness"]))
    console.print(table)
    if result["warnings"]:
        console.print("[yellow]Warnings[/yellow]")
        for warning in result["warnings"]:
            console.print(f"  [yellow]WARN[/yellow] {warning}")
    console.print(f"\nRun: portad export {result['provider']}")


def _render_capabilities(capabilities) -> None:
    """Target-adapter view: what the target can accept (review §4.2)."""
    console.print("[bold]PortaD[/bold] capabilities")
    console.print("-" * 40)
    table = Table()
    table.add_column("Item")
    table.add_column("Value")
    for key, value in sorted(capabilities.supports.items()):
        table.add_row(key, "yes" if value else "no")
    for key, value in sorted(capabilities.limits.items()):
        table.add_row(str(key), str(value))
    console.print(table)


def _adapter_or_exit(name: str, action: str):
    """Resolve a provider to a live adapter, or exit with the right code."""
    info = all_adapters().get(name)
    if info is None:
        console.print(f"[red]unknown provider[/red]: {name} — run `portad providers`")
        raise typer.Exit(code=EXIT_ERROR)
    if not has_adapter(name):
        _stub(action, info.milestone)
    try:
        return create_adapter(name)
    except NotionAuthError as exc:
        console.print(f"[red]ERROR[/red] {redact(str(exc))}")
        raise typer.Exit(code=EXIT_ERROR) from exc


def _progress():
    """Phase progress printer (text-only: safe on legacy Windows consoles)."""
    last_bucket: dict[str, int] = {}

    def progress(phase: str, done: int, total: int) -> None:
        bucket = (done * 4) // total if total else 0
        if last_bucket.get(phase) == bucket:
            return
        last_bucket[phase] = bucket
        if total:
            console.print(f"  {phase}: {done}/{total}")
        else:
            console.print(f"  {phase}...")

    return progress


def _open_checkpoint(
    direction: str,
    provider: str,
    output: Path,
    resume: bool,
    detail: Path | None = None,
) -> tuple[CheckpointStore, str]:
    """Open this run's checkpoint.

    Returns ``(store, mode)`` where mode is ``fresh`` (run from scratch),
    ``resume`` (continue an interrupted run, reusing its artifacts) or
    ``done`` (a completed run this invocation may short-circuit).
    """
    store = CheckpointStore.create(direction, provider, output, detail=detail)
    if not store.adopted:
        if resume:
            console.print(f"[yellow]no checkpoint[/yellow] for this {direction} — starting fresh")
        return store, "fresh"
    if not resume:
        store.reset()
        return store, "fresh"
    if store.complete:
        return store, "done"
    phases = ", ".join(store.phases) or "no phases recorded"
    console.print(f"[yellow]resuming[/yellow] interrupted {direction} ({phases})")
    return store, "resume"


@app.command()
def export(
    source: Annotated[str, typer.Argument(help="Provider to export from.")],
    output: Annotated[Path, typer.Option("--output", "-o", help="Output .portad path.")] = Path(
        "workspace.portad"
    ),
    attachments: Annotated[
        bool, typer.Option("--attachments/--no-attachments", help="Download attachments.")
    ] = True,
    resume: Annotated[
        bool,
        typer.Option("--resume", help="Continue an interrupted export, reusing its downloads."),
    ] = False,
) -> None:
    """Export a provider into a .portad package."""
    adapter = _adapter_or_exit(source, f"export {source}")
    store, mode = _open_checkpoint("export", source, Path(output), resume)
    if mode == "done":
        if is_package_dir(Path(output)) and validate_package(Path(output)).ok:
            objects = store.summary.get("objects") or {}
            counts = ", ".join(f"{key} {value}" for key, value in sorted(objects.items()))
            console.print(f"Already exported: {output} (checkpoint {store.updated_at})")
            if counts:
                console.print(f"Exported: {counts}")
            console.print(f"\nRun: portad validate {output}")
            raise typer.Exit(code=EXIT_OK)
        console.print(
            "[yellow]checkpoint is complete[/yellow] but the package is missing or "
            "invalid — rebuilding it"
        )
        mode = "resume"

    console.print(f"[bold]PortaD[/bold] export {source} -> {output}")
    writer = PackageWriter(Path(output))
    writer.create()
    try:
        result = adapter.export(
            {
                "attachments": attachments,
                "resume": mode == "resume",
                "checkpoint": store,
            },
            writer,
            progress=_progress(),
        )
    except (NotionError, AdapterError) as exc:
        console.print(f"[red]ERROR[/red] [{exc.code}] {redact(str(exc))}")
        console.print(
            f"  checkpoint kept: {store.path} — rerun with --resume to reuse downloads"
        )
        raise typer.Exit(code=EXIT_ERROR) from exc

    counts = ", ".join(f"{key} {value}" for key, value in sorted(result["objects"].items()))
    console.print(f"Exported: {counts or 'nothing'}")
    attachments_summary = ", ".join(
        f"{key} {value}" for key, value in sorted(result["attachments"].items())
    )
    if attachments_summary:
        console.print(f"Attachments: {attachments_summary}")
    reused = int(result.get("reused_attachments", 0))
    if reused:
        console.print(f"Reused: {reused} previously downloaded attachment(s)")
    for warning in result["warnings"]:
        console.print(f"  [yellow]WARN[/yellow] {warning}")
    store.finish(objects=result["objects"], attachments=result["attachments"])
    console.print(f"\nRun: portad validate {output}")


@app.command()
def validate(package: Annotated[Path, typer.Argument(help="Path to a .portad package.")]) -> None:
    """Validate a package (structural + integrity; more levels coming)."""
    report = validate_package(package)

    # ASCII markers: Rich's legacy Windows renderer pipes through cp1252,
    # which cannot encode ✓/✗/⚠ (see tests + manual runs on Windows).
    console.print(f"[bold]PortaD[/bold] validate — {report.package}")
    for check in report.checks:
        console.print(f"  [green]OK[/green]   {check}")
    for issue in report.issues:
        color = "red" if issue.level == "error" else "yellow"
        marker = "ERR " if issue.level == "error" else "WARN"
        console.print(f"  [{color}]{marker}[/{color}] {issue.message} [dim]({issue.code})[/dim]")

    levels = ", ".join(report.levels_run)
    console.print(f"\n[dim]Levels run: {levels}[/dim]")
    if PLANNED_LEVELS:
        console.print(f"[dim]Planned: {', '.join(PLANNED_LEVELS)}[/dim]")

    if report.ok:
        console.print("[bold green]Validation PASSED[/bold green]")
        raise typer.Exit(code=EXIT_OK)
    console.print("[bold red]Validation FAILED[/bold red]")
    raise typer.Exit(code=EXIT_ERROR)


@app.command("diff")
def diff_command(
    package_a: Annotated[Path, typer.Argument(help="First package.")],
    package_b: Annotated[Path, typer.Argument(help="Second package.")],
    match: Annotated[
        str,
        typer.Option("--match", help="Match key: source | id | title."),
    ] = "source",
    as_json: Annotated[
        bool, typer.Option("--json", help="Machine-readable output.")
    ] = False,
    exit_code: Annotated[
        bool,
        typer.Option("--exit-code", help="Exit 1 when packages differ."),
    ] = False,
) -> None:
    """Compare two .portad packages (Spec §20)."""
    from portad.core import MATCH_MODES, diff_packages

    if match not in MATCH_MODES:
        console.print(f"[red]ERROR[/red] --match must be one of: {', '.join(MATCH_MODES)}")
        raise typer.Exit(code=EXIT_ERROR)
    for path in (package_a, package_b):
        if not is_package_dir(Path(path)):
            console.print(f"[red]ERROR[/red] not a .portad package: {path}")
            raise typer.Exit(code=EXIT_ERROR)

    try:
        result = diff_packages(Path(package_a), Path(package_b), match=match)
    except (PackageError, ValueError) as exc:
        console.print(f"[red]ERROR[/red] {redact(str(exc))}")
        raise typer.Exit(code=EXIT_ERROR) from exc

    if as_json:
        console.print_json(json.dumps(result.to_dict()))
    else:
        console.print(
            f"[bold]PortaD[/bold] diff (match: {result.match}) — "
            f"{package_a} vs {package_b}"
        )
        for problem in result.load_problems:
            console.print(f"  [yellow]WARN[/yellow] {problem}")
        lines = result.summary_lines()
        if not lines:
            console.print("No differences.")
        for line in lines:
            if line in ("Added", "Modified", "Deleted", "Unchanged"):
                console.print(f"[bold]{line}[/bold]")
            else:
                console.print(line)

    if exit_code and result.has_changes:
        raise typer.Exit(code=EXIT_ERROR)


@app.command()
def transform(
    package: Annotated[Path, typer.Argument(help="Source .portad package.")],
    target: Annotated[str, typer.Option("--target", "-t", help="Target provider.")] = "",
) -> None:
    """Apply mapping rules: writes mappings.json + report.json, sets target."""
    if not target:
        console.print("[red]ERROR[/red] --target is required")
        raise typer.Exit(code=EXIT_ERROR)
    if not is_package_dir(Path(package)):
        console.print(f"[red]ERROR[/red] not a .portad package: {package}")
        raise typer.Exit(code=EXIT_ERROR)
    if not has_adapter(target):
        info = all_adapters().get(target)
        if info is not None:
            _stub(f"transform --target {target}", info.milestone)
        console.print(f"[red]unknown target[/red]: {target} — run `portad providers`")
        raise typer.Exit(code=EXIT_ERROR)

    try:
        manifest = PackageReader(Path(package)).load_manifest()
    except PackageError as exc:
        console.print(f"[red]ERROR[/red] {redact(str(exc))}")
        raise typer.Exit(code=EXIT_ERROR) from exc
    try:
        mapping = load_mapping(manifest.source.provider, target)
    except MappingNotFound as exc:
        console.print(f"[red]ERROR[/red] {redact(str(exc))}")
        raise typer.Exit(code=EXIT_ERROR) from exc

    loaded = load_entities(Path(package))
    if loaded.problems:
        for problem in loaded.problems[:5]:
            console.print(f"  [red]ERR[/red] {problem.message}")
        console.print("Fix the package first: portad validate <package>")
        raise typer.Exit(code=EXIT_ERROR)

    plan = build_plan(loaded.entities, mapping)
    writer = PackageWriter(Path(package))
    writer.write_json(
        "mappings.json",
        {
            "source": plan.source,
            "target": plan.target,
            "rules": mapping.rules,
            "generated_at": to_rfc3339_utc(datetime.now(UTC)),
        },
    )
    writer.write_json("report.json", plan.to_report())
    # Mark the package as target-bound without touching any entity data.
    writer.write_manifest(manifest.model_copy(update={"target": TargetRef(provider=target)}))
    writer.write_checksums()  # keep integrity green (Spec §12)

    console.print(f"[bold]PortaD[/bold] transform {manifest.source.provider} -> {target}")
    _render_classes(dict(plan.classes))
    _render_warnings(plan.warnings)
    console.print(f"\nWrote mappings.json + report.json in {package}")
    console.print(f"Run: portad import {target} {package}")


def _render_classes(classes: dict[str, int]) -> None:
    console.print(
        "Objects: "
        + " | ".join(
            f"{name} {classes.get(name, 0)}"
            for name in ("preserved", "transformed", "unsupported", "failed")
        )
    )


def _render_warnings(warnings: list[str], limit: int = 8) -> None:
    for warning in warnings[:limit]:
        console.print(f"  [yellow]WARN[/yellow] {warning}")
    if len(warnings) > limit:
        console.print(f"  [yellow]WARN[/yellow] ... {len(warnings) - limit} more (see report.json)")


@app.command("import")
def import_command(
    target: Annotated[str, typer.Argument(help="Target provider.")],
    package: Annotated[Path, typer.Argument(help="PortaD package to import.")],
    output: Annotated[
        Path, typer.Option("--output", "-o", help="Output directory for the target artifact.")
    ] = Path("huly-workspace"),
    resume: Annotated[
        bool,
        typer.Option("--resume", help="Continue an interrupted import, reusing its files."),
    ] = False,
) -> None:
    """Import a .portad package into a target provider."""
    if not is_package_dir(Path(package)):
        console.print(f"[red]ERROR[/red] not a .portad package: {package}")
        raise typer.Exit(code=EXIT_ERROR)
    if not has_adapter(target):
        info = all_adapters().get(target)
        if info is not None:
            _stub(f"import {target}", info.milestone)
        console.print(f"[red]unknown target[/red]: {target} — run `portad providers`")
        raise typer.Exit(code=EXIT_ERROR)

    adapter = create_adapter(target)
    if not hasattr(adapter, "import_data"):
        _stub(f"import {target}", all_adapters()[target].milestone)

    store, mode = _open_checkpoint("import", target, Path(output), resume, Path(package))
    if mode == "done":
        if Path(output).is_dir():
            summary = store.summary
            console.print(f"Already imported: {output} (checkpoint {store.updated_at})")
            if summary:
                console.print(
                    f"Files: {summary.get('files_written', 0)} "
                    f"({summary.get('projects', 0)} project(s))"
                )
            raise typer.Exit(code=EXIT_OK)
        console.print(
            "[yellow]checkpoint is complete[/yellow] but the output directory is "
            "missing — importing again"
        )
        mode = "resume"

    console.print(f"[bold]PortaD[/bold] import {target} <- {package}")
    try:
        summary = adapter.import_data(
            Path(package),
            Path(output),
            progress=_progress(),
            config={"resume": mode == "resume", "checkpoint": store},
        )
    except (MappingNotFound, PackageError, AdapterError) as exc:
        console.print(f"[red]ERROR[/red] {redact(str(exc))}")
        console.print(f"  checkpoint kept: {store.path} — rerun with --resume to reuse files")
        raise typer.Exit(code=EXIT_ERROR) from exc

    console.print(
        f"Workspace written: {summary['output']} "
        f"({summary['files_written']} files, {summary['projects']} project(s))"
    )
    reused = int(summary.get("reused_files", 0))
    if reused:
        console.print(f"Reused: {reused} file(s) from the interrupted run")
    _render_classes(summary.get("classes", {}))
    _render_warnings(summary.get("warnings", []))
    store.finish(
        files_written=summary["files_written"],
        projects=summary["projects"],
        reused_files=reused,
    )
    console.print(
        "\nNext: run Huly's official import tool against this directory "
        "(docs.huly.io -> Import Tool)."
    )


@app.command()
def report(
    package: Annotated[Path, typer.Argument(help="Path to a .portad package.")],
    html: Annotated[
        Path | None,
        typer.Option("--html", help="Also write a self-contained HTML report."),
    ] = None,
) -> None:
    """Show the migration readiness report written by `portad transform`."""
    if not is_package_dir(Path(package)):
        console.print(f"[red]ERROR[/red] not a .portad package: {package}")
        raise typer.Exit(code=EXIT_ERROR)
    report_path = Path(package) / "report.json"
    if not report_path.is_file():
        console.print(
            "[red]ERROR[/red] no report.json — run: "
            f"portad transform {package} --target <target>"
        )
        raise typer.Exit(code=EXIT_ERROR)
    data = json.loads(report_path.read_text(encoding="utf-8"))
    if html is not None:
        Path(html).write_text(render_report_html(data), encoding="utf-8")
        console.print(f"HTML report written: {html}")
    console.print(
        f"[bold]PortaD[/bold] report — {data.get('source')} -> {data.get('target')}"
    )
    console.print(f"Generated: {data.get('generated_at')}")
    _render_classes(data.get("classes", {}))
    _render_warnings(data.get("warnings", []))


@app.command()
def verify(
    package: Annotated[Path, typer.Argument(help="Source .portad package.")],
    target: Annotated[str, typer.Option("--target", "-t", help="Target provider.")] = "",
    workspace: Annotated[
        Path,
        typer.Option("--workspace", "-w", help="Target artifact directory."),
    ] = Path("huly-workspace"),
) -> None:
    """Verify a migration against the target artifacts (Spec §15 level 5)."""
    if not target:
        console.print("[red]ERROR[/red] --target is required")
        raise typer.Exit(code=EXIT_ERROR)
    if not is_package_dir(Path(package)):
        console.print(f"[red]ERROR[/red] not a .portad package: {package}")
        raise typer.Exit(code=EXIT_ERROR)
    if not has_adapter(target):
        info = all_adapters().get(target)
        if info is not None:
            _stub(f"verify --target {target}", info.milestone)
        console.print(f"[red]unknown target[/red]: {target} — run `portad providers`")
        raise typer.Exit(code=EXIT_ERROR)

    adapter = create_adapter(target)
    if not hasattr(adapter, "verify"):
        _stub(f"verify --target {target}", all_adapters()[target].milestone)

    result = adapter.verify(Path(package), Path(workspace))
    console.print(f"[bold]PortaD[/bold] verify {target} <- {package}")
    for check in result.get("checks", []):
        console.print(f"  [green]OK[/green]   {check}")
    for warning in result.get("warnings", []):
        console.print(f"  [yellow]WARN[/yellow] {warning}")
    for error in result.get("errors", []):
        console.print(f"  [red]ERR[/red]  {error}")
    console.print(
        f"\nArtifacts: {result.get('present', 0)}/{result.get('expected', 0)} present"
    )
    if result.get("ok"):
        console.print("[bold green]Verification PASSED[/bold green]")
        raise typer.Exit(code=EXIT_OK)
    console.print("[bold red]Verification FAILED[/bold red]")
    raise typer.Exit(code=EXIT_ERROR)


@app.command("migrate-manifest")
def migrate_manifest(
    package: Annotated[Path, typer.Argument(help="Legacy .portad package.")],
) -> None:
    """Rewrite a legacy `format: "openexit"` manifest to `format: "portad"` (Spec §16.3)."""
    manifest_path = Path(package) / MANIFEST_FILE
    if not manifest_path.is_file():
        console.print(f"[red]missing[/red] {manifest_path}")
        raise typer.Exit(code=EXIT_ERROR)

    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    fmt = data.get("format")
    if fmt == "portad":
        console.print("manifest already uses format \"portad\"")
        raise typer.Exit(code=EXIT_OK)
    if fmt != "openexit":
        console.print(f"[red]unknown format[/red]: {fmt!r}")
        raise typer.Exit(code=EXIT_ERROR)

    data["format"] = "portad"
    manifest_path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    # Keep integrity green after the rewrite (Spec §12).
    if (Path(package) / "checksums.json").is_file():
        PackageWriter(Path(package)).write_checksums()
    console.print('[green]rewritten[/green] — format is now "portad" (checksums refreshed)')
    raise typer.Exit(code=EXIT_OK)


if __name__ == "__main__":
    main()
