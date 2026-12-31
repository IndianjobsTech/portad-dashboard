"""End-to-end: synthetic workspace -> CLI pipeline -> HTML report -> browser.

The Notion side is fixture-mocked (Spec §36 — synthetic data only); everything
from ``portad validate`` onward runs through the real CLI, and the human-facing
report is asserted in a real Chromium page.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import pytest
from playwright.sync_api import expect
from typer.testing import CliRunner

from portad.adapters.notion import NotionAdapter
from portad.cli.main import app
from portad.model import CompatibilityClass
from portad.storage import PackageWriter

pytestmark = pytest.mark.e2e

runner = CliRunner()
CLASS_ORDER: tuple[str, ...] = tuple(member.value for member in CompatibilityClass)


@dataclass
class Pipeline:
    html: Path
    report: dict
    package: Path
    workspace: Path
    output: dict[str, str]


@pytest.fixture
def pipeline(notion_client, tmp_path: Path) -> Pipeline:
    """Export, validate, transform, import, verify, and render the report."""
    package = tmp_path / "e2e.portad"
    writer = PackageWriter(package)
    writer.create()
    NotionAdapter(notion_client).export({"attachments": True}, writer)

    output: dict[str, str] = {}

    def run(stage: str, *args: str) -> None:
        result = runner.invoke(app, [*args])
        output[stage] = result.stdout
        assert result.exit_code == 0, f"stage '{stage}' failed:\n{result.stdout}"

    workspace = tmp_path / "workspace"
    html = tmp_path / "report.html"

    run("validate", "validate", str(package))
    run("transform", "transform", str(package), "--target", "huly")
    run("import", "import", "huly", str(package), "-o", str(workspace))
    run("verify", "verify", str(package), "-t", "huly", "-w", str(workspace))
    run("report", "report", str(package), "--html", str(html))

    report = json.loads((package / "report.json").read_text(encoding="utf-8"))
    return Pipeline(
        html=html,
        report=report,
        package=package,
        workspace=workspace,
        output=output,
    )


def test_pipeline_verifies_every_stage(pipeline: Pipeline) -> None:
    assert "Validation PASSED" in pipeline.output["validate"]
    assert "Verification PASSED" in pipeline.output["verify"]
    assert "HTML report written" in pipeline.output["report"]
    assert any(pipeline.workspace.rglob("*.yaml"))

    classes = pipeline.report["classes"]
    assert sum(classes.values()) == pipeline.report["objects_total"] > 0
    assert classes["preserved"] > 0
    assert classes["failed"] == 0


def test_report_renders_in_browser(pipeline: Pipeline, page, tmp_path: Path) -> None:
    page_errors: list[str] = []
    page.on("pageerror", lambda error: page_errors.append(str(error)))

    page.goto(pipeline.html.as_uri())
    report = pipeline.report

    expect(page).to_have_title(re.compile(r"PortaD migration readiness"))
    expect(page.locator("h1#route")).to_have_text(f"{report['source']} → {report['target']}")
    expect(page.locator("#objects-total")).to_have_text(str(report["objects_total"]))
    expect(page.locator("#generated-at")).to_have_text(str(report["generated_at"]))

    # Every compatibility class card shows the number written to report.json.
    for name in CLASS_ORDER:
        expect(page.locator(f'.stat[data-class="{name}"] .count')).to_have_text(
            str(report["classes"][name])
        )
        expect(page.locator(f'.stat[data-class="{name}"] .label')).to_have_text(name)

    # One table row per entity type, with the same per-class counts.
    expect(page.locator("#by-type tbody tr")).to_have_count(len(report["by_type"]))
    rows = page.locator("#by-type tbody tr")
    for index, (entity_type, counts) in enumerate(report["by_type"].items()):
        row = rows.nth(index)
        expect(row.locator("th")).to_have_text(entity_type)
        for cell_index, name in enumerate(CLASS_ORDER):
            expect(row.locator("td").nth(cell_index)).to_have_text(str(counts.get(name, 0)))

    if report["warnings"]:
        expect(page.locator("#warnings li")).to_have_count(len(report["warnings"]))
        expect(page.locator("#warnings li").first).to_contain_text(report["warnings"][0])
    else:
        expect(page.locator("#no-warnings")).to_be_visible()

    expect(page.locator("footer")).to_contain_text("migration_readiness")
    assert page_errors == []
    page.screenshot(path=str(tmp_path / "report.png"), full_page=True)


def test_report_matches_console_expectations(pipeline: Pipeline) -> None:
    """The terminal report and report.json tell the same story."""
    for name in CLASS_ORDER:
        expected = f"{name} {pipeline.report['classes'][name]}"
        assert expected in pipeline.output["transform"]
        assert expected in pipeline.output["report"]
    assert f"-> {pipeline.report['target']}" in pipeline.output["report"]
