"""Diff engine tests (Spec §20)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from portad.cli.main import app
from portad.core import DiffResult, diff_packages
from portad.model import Manifest, ManifestOrigin, Producer
from portad.storage import PackageWriter

runner = CliRunner()


def _page(title: str, *, provider: str = "notion", source_id: str | None = None, **extra) -> dict:
    data = {
        "id": extra.pop("id", None) or f"page_{title.replace(' ', '_')}",
        "type": "page",
        "title": title,
        "created_at": "2026-09-24T10:00:00.000Z",
        "updated_at": "2026-09-24T12:00:00.000Z",
        "source": {"provider": provider, "source_id": source_id or title},
    }
    data.update(extra)
    return data


def _package(root: Path, entities: list[dict]) -> Path:
    writer = PackageWriter(root)
    writer.create()
    writer.write_json("entities.json", entities)
    writer.write_manifest(
        Manifest(
            version="0.1",
            created_at=datetime(2026, 9, 28, tzinfo=UTC),
            producer=Producer(tool="portad", version="0.1.0"),
            source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
            objects={"page": len(entities)} if entities else {},
        )
    )
    writer.write_checksums()
    return root


def test_added_deleted_modified_unchanged(tmp_path: Path) -> None:
    a = _package(
        tmp_path / "a.portad",
        [
            _page("Same page", id="page_same", source_id="s1"),
            _page("Old title", id="page_changed", source_id="s2"),
            _page("Gone page", id="page_gone", source_id="s3"),
        ],
    )
    b = _package(
        tmp_path / "b.portad",
        [
            _page("Same page", id="page_same", source_id="s1"),
            _page("New title", id="page_changed", source_id="s2"),
            _page("Fresh page", id="page_new", source_id="s4"),
        ],
    )
    result = diff_packages(a, b)

    # source keys (s1..s4) are stable, so a title change is a modification,
    # not a delete+add pair.
    assert result.added == {"page": 1}
    assert result.deleted == {"page": 1}
    assert result.modified == {"page": ["Old title"]}
    assert result.unchanged == {"page": 1}


def test_unchanged_when_identical(tmp_path: Path) -> None:
    entities = [_page("Stable", id="page_stable")]
    a = _package(tmp_path / "a.portad", list(entities))
    b = _package(tmp_path / "b.portad", list(entities))
    result = diff_packages(a, b)
    assert not result.has_changes
    assert result.unchanged == {"page": 1}
    assert result.summary_lines() == ["Unchanged", "    1 page"]


def test_title_mode_matches_across_providers(tmp_path: Path) -> None:
    a = _package(tmp_path / "a.portad", [_page("Roadmap", provider="notion")])
    b = _package(
        tmp_path / "b.portad",
        [_page("Roadmap", provider="huly", id="page_huly_1", source_id="Roadmap.md")],
    )

    source_result = diff_packages(a, b, match="source")
    assert source_result.added == {"page": 1}
    assert source_result.deleted == {"page": 1}

    title_result = diff_packages(a, b, match="title")
    assert title_result.added == {}
    assert title_result.deleted == {}
    assert title_result.modified == {"page": ["Roadmap"]}


def test_invalid_match_mode(tmp_path: Path) -> None:
    a = _package(tmp_path / "a.portad", [])
    with pytest.raises(ValueError, match="match must be"):
        diff_packages(a, a, match="nope")


def test_duplicate_source_keys_do_not_crash(tmp_path: Path) -> None:
    twins = [_page("Twin", id="page_1"), _page("Twin", id="page_2")]
    a = _package(tmp_path / "a.portad", list(twins))
    b = _package(tmp_path / "b.portad", list(twins))
    result = diff_packages(a, b)
    assert result.unchanged == {"page": 2}


def test_to_dict_shape(tmp_path: Path) -> None:
    a = _package(tmp_path / "a.portad", [_page("One", id="page_one")])
    payload = diff_packages(a, a).to_dict()
    assert payload["match"] == "source"
    assert payload["totals"] == {
        "added": 0,
        "modified": 0,
        "deleted": 0,
        "unchanged": 1,
    }
    json.dumps(payload)  # must be JSON-serializable


# --- CLI -------------------------------------------------------------------


def test_cli_diff_identical(package_dir: Path) -> None:
    result = runner.invoke(app, ["diff", str(package_dir), str(package_dir)])
    assert result.exit_code == 0, result.stdout
    assert "No differences." in result.stdout


def test_cli_diff_json(package_dir: Path) -> None:
    result = runner.invoke(app, ["diff", str(package_dir), str(package_dir), "--json"])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    assert payload["totals"]["unchanged"] == 0


def test_cli_diff_bad_match(package_dir: Path) -> None:
    result = runner.invoke(app, ["diff", str(package_dir), str(package_dir), "--match", "x"])
    assert result.exit_code == 1
    assert "--match must be one of" in result.stdout


def test_cli_diff_not_a_package(tmp_path: Path, package_dir: Path) -> None:
    result = runner.invoke(app, ["diff", str(tmp_path), str(package_dir)])
    assert result.exit_code == 1
    assert "not a .portad package" in result.stdout


def test_cli_diff_exit_code_flag(tmp_path: Path) -> None:
    a = _package(tmp_path / "a.portad", [_page("One", id="page_one")])
    b = _package(tmp_path / "b.portad", [_page("Two", id="page_two")])
    changed = runner.invoke(app, ["diff", str(a), str(b), "--exit-code"])
    assert changed.exit_code == 1
    clean = runner.invoke(app, ["diff", str(a), str(a), "--exit-code"])
    assert clean.exit_code == 0


def test_diff_result_dataclass_defaults() -> None:
    result = DiffResult(match="source")
    assert not result.has_changes
    assert result.totals == {"added": 0, "modified": 0, "deleted": 0, "unchanged": 0}
