"""HTML migration report rendering (Spec §13.2) + `portad report --html`."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from portad.cli.main import app
from portad.reporting import render_report_html

runner = CliRunner()

REPORT = {
    "report_type": "migration_readiness",
    "source": "notion",
    "target": "huly",
    "generated_at": "2026-09-28T12:00:00Z",
    "objects_total": 7,
    "classes": {"preserved": 5, "transformed": 1, "unsupported": 1, "failed": 0},
    "by_type": {"page": {"preserved": 3}, "database_record": {"preserved": 2, "transformed": 1}},
    "warnings": ["Comments are not supported by huly"],
}


def test_render_includes_route_totals_and_classes() -> None:
    html = render_report_html(REPORT)

    assert "<!DOCTYPE html>" in html
    assert 'id="route">notion &rarr; huly</h1>' in html
    assert '<span id="objects-total">7</span>' in html
    assert 'id="generated-at">2026-09-28T12:00:00Z</span>' in html
    for name, count in REPORT["classes"].items():
        assert f'data-class="{name}"' in html
        assert f'<span class="count">{count}</span>' in html
        assert f'<span class="label">{name}</span>' in html


def test_render_lists_every_entity_type_row() -> None:
    html = render_report_html(REPORT)

    assert '<th scope="row">page</th><td>3</td><td>0</td><td>0</td><td>0</td>' in html
    assert '<th scope="row">database_record</th><td>2</td><td>1</td><td>0</td><td>0</td>' in html
    assert "<th>preserved</th><th>transformed</th><th>unsupported</th><th>failed</th>" in html


def test_render_escapes_hostile_text() -> None:
    html = render_report_html({**REPORT, "warnings": ['<script>alert("x")</script> & "quotes"']})

    assert "<script>alert" not in html
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in html


def test_render_without_warnings_shows_empty_state() -> None:
    html = render_report_html({**REPORT, "warnings": []})

    assert 'id="no-warnings">No warnings.' in html
    assert 'id="warnings"' not in html


def test_render_tolerates_missing_sections() -> None:
    html = render_report_html({"report_type": "migration_readiness"})

    assert 'id="route">unknown &rarr; unknown</h1>' in html
    assert "No classified objects." in html


def test_report_command_writes_html(package_dir: Path, tmp_path: Path) -> None:
    transformed = runner.invoke(app, ["transform", str(package_dir), "--target", "huly"])
    assert transformed.exit_code == 0, transformed.stdout

    out = tmp_path / "report.html"
    result = runner.invoke(app, ["report", str(package_dir), "--html", str(out)])

    assert result.exit_code == 0, result.stdout
    assert "HTML report written" in result.stdout
    html = out.read_text(encoding="utf-8")
    assert "PortaD migration readiness" in html
    assert "notion &rarr; huly" in html


def test_report_command_without_flag_skips_html(package_dir: Path, tmp_path: Path) -> None:
    runner.invoke(app, ["transform", str(package_dir), "--target", "huly"])

    result = runner.invoke(app, ["report", str(package_dir)])

    assert result.exit_code == 0, result.stdout
    assert "HTML report written" not in result.stdout
