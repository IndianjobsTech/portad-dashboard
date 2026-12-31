"""CLI tests (review Â§1.1 command surface)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from portad.cli.main import app
from portad.core import CheckpointStore

runner = CliRunner()


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert "portad 0.1.0" in result.stdout


def test_providers_lists_registry() -> None:
    result = runner.invoke(app, ["providers"])
    assert result.exit_code == 0
    assert "notion" in result.stdout
    assert "huly" in result.stdout


def test_validate_passes_on_clean_package(package_dir: Path) -> None:
    result = runner.invoke(app, ["validate", str(package_dir)])
    assert result.exit_code == 0, result.stdout
    assert "Validation PASSED" in result.stdout
    assert "checksums verified" in result.stdout


def test_validate_fails_on_tampering(tampered_package: Path) -> None:
    result = runner.invoke(app, ["validate", str(tampered_package)])
    assert result.exit_code == 1
    assert "Validation FAILED" in result.stdout
    assert "checksum mismatch" in result.stdout


def test_validate_missing_path(tmp_path: Path) -> None:
    result = runner.invoke(app, ["validate", str(tmp_path / "nope.portad")])
    assert result.exit_code == 1
    assert "no such path" in result.stdout


def test_export_planned_provider_is_stub() -> None:
    result = runner.invoke(app, ["export", "trello"])
    assert result.exit_code == 2
    assert "not implemented" in result.stdout


def test_inspect_planned_provider_is_stub() -> None:
    result = runner.invoke(app, ["inspect", "trello"])
    assert result.exit_code == 2
    assert "v0.3" in result.stdout


def test_export_requires_notion_token() -> None:
    result = runner.invoke(app, ["export", "notion"], env={"NOTION_TOKEN": ""})
    assert result.exit_code == 1
    assert "NOTION_TOKEN" in result.stdout


def test_inspect_requires_notion_token() -> None:
    result = runner.invoke(app, ["inspect", "notion"], env={"NOTION_TOKEN": ""})
    assert result.exit_code == 1
    assert "NOTION_TOKEN" in result.stdout


def test_inspect_unknown_provider() -> None:
    result = runner.invoke(app, ["inspect", "nope"])
    assert result.exit_code == 1
    assert "unknown provider" in result.stdout


def test_inspect_package_shows_manifest(package_dir: Path) -> None:
    result = runner.invoke(app, ["inspect", str(package_dir)])
    assert result.exit_code == 0, result.stdout
    assert "notion" in result.stdout
    assert "spec version" in result.stdout


def test_transform_requires_target(package_dir: Path) -> None:
    result = runner.invoke(app, ["transform", str(package_dir)])
    assert result.exit_code == 1
    assert "--target is required" in result.stdout


def test_transform_unknown_target(package_dir: Path) -> None:
    result = runner.invoke(app, ["transform", str(package_dir), "--target", "jira"])
    assert result.exit_code == 1
    assert "unknown target" in result.stdout


def test_transform_planned_target_is_stub(package_dir: Path) -> None:
    result = runner.invoke(app, ["transform", str(package_dir), "--target", "clickup"])
    assert result.exit_code == 2
    assert "not implemented" in result.stdout


def test_transform_writes_report_and_keeps_integrity(package_dir: Path) -> None:
    result = runner.invoke(app, ["transform", str(package_dir), "--target", "huly"])
    assert result.exit_code == 0, result.stdout
    assert (package_dir / "report.json").is_file()
    assert (package_dir / "mappings.json").is_file()
    report = json.loads((package_dir / "report.json").read_text(encoding="utf-8"))
    assert report["report_type"] == "migration_readiness"
    assert report["target"] == "huly"
    manifest = json.loads((package_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["target"] == {"provider": "huly", "adapter": None}
    # checksums regenerated so the package still validates (Spec Â§12)
    validated = runner.invoke(app, ["validate", str(package_dir)])
    assert validated.exit_code == 0, validated.stdout


def test_import_huly_generates_workspace(package_dir: Path, tmp_path: Path) -> None:
    output = tmp_path / "workspace"
    result = runner.invoke(
        app, ["import", "huly", str(package_dir), "--output", str(output)]
    )
    assert result.exit_code == 0, result.stdout
    assert "Workspace written" in result.stdout
    assert (output / "Workspace.yaml").is_file()
    assert (output / "portad-import-report.json").is_file()
    assert "Huly's official import tool" in result.stdout


def test_import_planned_target_is_stub(package_dir: Path, tmp_path: Path) -> None:
    result = runner.invoke(app, ["import", "clickup", str(package_dir)])
    assert result.exit_code == 2
    assert "not implemented" in result.stdout


def test_inspect_target_provider_shows_capabilities() -> None:
    result = runner.invoke(app, ["inspect", "huly"])
    assert result.exit_code == 0, result.stdout
    assert "capabilities" in result.stdout
    assert "records" in result.stdout


def test_migrate_manifest_rewrites_legacy(package_dir: Path) -> None:
    manifest_path = package_dir / "manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["format"] = "openexit"
    manifest_path.write_text(json.dumps(data), encoding="utf-8")

    result = runner.invoke(app, ["migrate-manifest", str(package_dir)])
    assert result.exit_code == 0, result.stdout
    assert json.loads(manifest_path.read_text(encoding="utf-8"))["format"] == "portad"

    # checksums refreshed â†’ package still validates
    validated = runner.invoke(app, ["validate", str(package_dir)])
    assert validated.exit_code == 0, validated.stdout


def test_export_resume_short_circuits_on_complete_checkpoint(
    package_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    store = CheckpointStore.create("export", "notion", package_dir)
    store.finish(objects={"page": 1})

    result = runner.invoke(
        app,
        ["export", "notion", "-o", str(package_dir), "--resume"],
        env={"NOTION_TOKEN": "test-token"},
    )
    assert result.exit_code == 0, result.stdout
    assert "Already exported" in result.stdout


def test_import_resume_short_circuits_on_complete_checkpoint(
    package_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    output = tmp_path / "workspace"
    output.mkdir()
    store = CheckpointStore.create("import", "huly", output, detail=package_dir)
    store.finish(files_written=3, projects=1)

    result = runner.invoke(
        app, ["import", "huly", str(package_dir), "--output", str(output), "--resume"]
    )
    assert result.exit_code == 0, result.stdout
    assert "Already imported" in result.stdout


def test_import_resume_without_checkpoint_starts_fresh(
    package_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    output = tmp_path / "workspace"

    result = runner.invoke(
        app, ["import", "huly", str(package_dir), "--output", str(output), "--resume"]
    )
    assert result.exit_code == 0, result.stdout
    assert "no checkpoint" in result.stdout
    assert "Workspace written" in result.stdout
    assert (output / "Workspace.yaml").is_file()
