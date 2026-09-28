"""Adapter SDK (M8) — base contract, registry, and a full sample adapter pair."""

from __future__ import annotations

import importlib
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from portad.adapters import Capabilities, create_adapter, has_adapter, sdk
from portad.adapters.sdk import (
    AdapterNotFoundError,
    AdapterRegistry,
    SourceAdapterBase,
    TargetAdapterBase,
    UnsupportedOperation,
    register,
    registry,
)
from portad.cli.main import app
from portad.model import AdapterDirection, Manifest, ManifestOrigin, Producer, deterministic_id
from portad.storage import PackageWriter, is_package_dir
from portad.validation import validate_package

_STAMP = datetime(2026, 9, 28, 12, 0, tzinfo=UTC)
runner = CliRunner()


# --- sample adapters ---------------------------------------------------------


class MemorySource(SourceAdapterBase):
    """Two-page workspace held in memory — the reference source adapter."""

    name = "memsource"
    version = "1.2.3"

    def capabilities(self) -> Capabilities:
        return Capabilities(
            supports={"pages": True, "databases": False, "comments": False},
            limits={"max_depth": 6},
        )

    def inspect(self, config: dict) -> dict:
        return {
            "provider": self.name,
            "counts": {"page": 2},
            "compatibility": {"preserved_pct": 100},
            "readiness": "ready",
            "warnings": [],
        }

    def export(self, config: dict, sink, progress=None) -> dict:
        workspace_id = deterministic_id("workspace", "acme")
        page_ids = [deterministic_id("page", f"acme-{n}") for n in (1, 2)]

        def provenance(source_id: str) -> dict:
            return {
                "provider": self.name,
                "source_id": source_id,
                "adapter": self.adapter_ref(),
            }

        entities = [
            {
                "id": workspace_id,
                "type": "workspace",
                "title": "Acme",
                "created_at": _STAMP.isoformat(),
                "updated_at": _STAMP.isoformat(),
                "source": provenance("acme"),
            },
            *[
                {
                    "id": page_id,
                    "type": "page",
                    "title": f"Page {number}",
                    "created_at": _STAMP.isoformat(),
                    "updated_at": _STAMP.isoformat(),
                    "source": provenance(f"acme-{number}"),
                }
                for number, page_id in enumerate(page_ids, start=1)
            ],
        ]
        sink.write_json("entities.json", entities)
        sink.write_manifest(
            Manifest(
                version="0.1",
                created_at=_STAMP,
                producer=Producer(tool="portad", version="0.1.0"),
                source=ManifestOrigin(provider=self.name, adapter=self.adapter_ref()),
                objects={"workspace": 1, "page": 2},
            )
        )
        if progress:
            progress("entities", len(entities), len(entities))
        sink.write_checksums()
        return {
            "objects": {"workspace": 1, "page": 2},
            "attachments": {},
            "warnings": [] if config.get("strict") else ["comments are not exported"],
        }


class MemoryTarget(TargetAdapterBase):
    """Copies a package into a flat directory — the reference target adapter."""

    name = "memtarget"

    def capabilities(self) -> Capabilities:
        return Capabilities(supports={"pages": True, "relations": True})

    def validate(self, package) -> list:
        return [] if is_package_dir(Path(package)) else ["not a package"]

    def import_data(self, package, output=None, progress=None, config=None) -> dict:
        output = Path(output or "out")
        output.mkdir(parents=True, exist_ok=True)
        files = sorted(path.name for path in Path(package).glob("*.json"))
        for name in files:
            (output / name).write_bytes((Path(package) / name).read_bytes())
        if progress:
            progress("copy", len(files), len(files))
        return {
            "output": str(output),
            "files_written": len(files),
            "projects": 1,
            "classes": {"preserved": 3, "transformed": 0, "unsupported": 0, "failed": 0},
            "warnings": [],
        }


@pytest.fixture
def isolated_registry() -> AdapterRegistry:
    """A private registry so tests never pollute the process-wide one."""
    return AdapterRegistry("test")


@pytest.fixture
def registered_sample():
    """Register the sample adapters in the CLI-facing registry, then clean up."""
    registry.register(MemorySource, replace=True)
    registry.register(MemoryTarget, replace=True)
    yield registry
    registry.unregister(MemorySource.name)
    registry.unregister(MemoryTarget.name)


def export_sample(tmp_path: Path) -> Path:
    package = tmp_path / "sample.portad"
    writer = PackageWriter(package)
    writer.create()
    MemorySource().export({}, writer)
    return package


# --- base contract -----------------------------------------------------------


def test_export_produces_a_valid_package(tmp_path: Path) -> None:
    package = export_sample(tmp_path)

    assert is_package_dir(package)
    report = validate_package(package)
    assert report.ok, [issue.message for issue in report.errors]
    assert "manifest object counts match files" in report.checks


def test_export_reports_progress_and_summary(tmp_path: Path) -> None:
    seen: list[tuple[str, int, int]] = []
    package = tmp_path / "sample.portad"
    writer = PackageWriter(package)
    writer.create()

    summary = MemorySource().export({}, writer, progress=lambda *step: seen.append(step))

    assert seen == [("entities", 3, 3)]
    assert summary["objects"] == {"workspace": 1, "page": 2}
    assert summary["warnings"] == ["comments are not exported"]


def test_adapter_ref_and_info_carry_provenance() -> None:
    assert MemorySource.adapter_ref() == "memsource@1.2.3"
    info = MemorySource.info()
    assert info.name == "memsource"
    assert info.direction is AdapterDirection.SOURCE
    assert MemoryTarget.info().direction is AdapterDirection.TARGET


def test_capabilities_drive_feature_guards() -> None:
    adapter = MemorySource()
    assert adapter.supports("pages")
    assert not adapter.supports("comments")

    with pytest.raises(UnsupportedOperation) as excinfo:
        adapter.require("comments")
    assert excinfo.value.code == "ADAPTER_UNSUPPORTED"
    assert "memsource" in str(excinfo.value)


def test_incomplete_adapter_cannot_be_instantiated() -> None:
    class HalfBuilt(SourceAdapterBase):
        name = "halfbuilt"

        def inspect(self, config: dict) -> dict:
            return {}

    with pytest.raises(TypeError):
        HalfBuilt()  # type: ignore[abstract]


def test_adapter_requires_a_valid_name_and_direction() -> None:
    with pytest.raises(TypeError, match="lowercase slug"):

        class BadName(SourceAdapterBase):
            name = "Not A Slug"

    with pytest.raises(TypeError, match="must set direction"):

        class NoDirection(sdk.BaseAdapter):
            name = "nodirection"

    with pytest.raises(TypeError, match="AdapterDirection"):

        class StringDirection(SourceAdapterBase):
            name = "stringdirection"
            direction = "source"  # type: ignore[assignment]


# --- registry ----------------------------------------------------------------


def test_registry_register_get_and_create(isolated_registry: AdapterRegistry) -> None:
    isolated_registry.register(MemorySource)

    assert "memsource" in isolated_registry
    assert isolated_registry.names() == ["memsource"]
    assert isolated_registry.get("memsource") is MemorySource
    assert isinstance(isolated_registry.create("memsource"), MemorySource)
    assert [entry.name for entry in isolated_registry.entries()] == ["memsource"]


def test_registry_rejects_duplicates(isolated_registry: AdapterRegistry) -> None:
    isolated_registry.register(MemorySource)
    isolated_registry.register(MemorySource)  # idempotent for the same class

    class Impostor(SourceAdapterBase):
        name = "memsource"

        def inspect(self, config: dict) -> dict:
            return {}

        def export(self, config: dict, sink, progress=None) -> dict:
            return {}

    with pytest.raises(sdk.DuplicateAdapterError) as excinfo:
        isolated_registry.register(Impostor)
    assert excinfo.value.code == "ADAPTER_DUPLICATE"
    assert isolated_registry.register(Impostor, replace=True) is Impostor


def test_registry_rejects_non_adapters(isolated_registry: AdapterRegistry) -> None:
    with pytest.raises(TypeError, match="BaseAdapter subclass"):
        isolated_registry.register(dict)  # type: ignore[arg-type]


def test_registry_unknown_name_raises_keyerror_compatible_error(
    isolated_registry: AdapterRegistry,
) -> None:
    with pytest.raises(AdapterNotFoundError) as excinfo:
        isolated_registry.get("nope")
    assert excinfo.value.code == "ADAPTER_NOT_FOUND"
    assert isinstance(excinfo.value, KeyError)


def test_module_level_register_helper() -> None:
    try:
        register(MemorySource)
        assert MemorySource.name in registry
    finally:
        registry.unregister(MemorySource.name)


def test_entry_point_discovery_isolates_broken_plugins(
    isolated_registry: AdapterRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    class GoodPlugin:
        name = "good"

        def load(self):
            return MemorySource

    class BrokenPlugin:
        name = "broken"

        def load(self):
            raise ImportError("wheel is garbage")

    # `portad.adapters.sdk.registry` is the instance (the package re-exports it),
    # so resolve the real module for patching.
    module = importlib.import_module("portad.adapters.sdk.registry")
    monkeypatch.setattr(module, "entry_points", lambda group=None: [GoodPlugin(), BrokenPlugin()])

    discovered = isolated_registry.load_entry_points()

    assert discovered == ["memsource"]
    assert "memsource" in isolated_registry


# --- CLI integration ---------------------------------------------------------


def test_cli_lists_and_inspects_registered_adapters(registered_sample) -> None:
    providers = runner.invoke(app, ["providers"])
    assert providers.exit_code == 0
    assert "memsource" in providers.stdout
    assert "memtarget" in providers.stdout

    capabilities = runner.invoke(app, ["inspect", "memtarget"])
    assert capabilities.exit_code == 0, capabilities.stdout
    assert "capabilities" in capabilities.stdout
    assert "pages" in capabilities.stdout

    readiness = runner.invoke(app, ["inspect", "memsource"])
    assert readiness.exit_code == 0, readiness.stdout
    assert "ready" in readiness.stdout


def test_cli_export_and_import_through_registered_adapters(
    registered_sample, tmp_path: Path
) -> None:
    package = tmp_path / "cli.portad"
    exported = runner.invoke(app, ["export", "memsource", "-o", str(package)])
    assert exported.exit_code == 0, exported.stdout
    assert "page 2" in exported.stdout
    assert validate_package(package).ok

    output = tmp_path / "target"
    imported = runner.invoke(app, ["import", "memtarget", str(package), "-o", str(output)])
    assert imported.exit_code == 0, imported.stdout
    assert (output / "manifest.json").is_file()

    assert has_adapter("memsource") and has_adapter("memtarget")
    assert isinstance(create_adapter("memtarget"), MemoryTarget)


# --- built-ins on the SDK contract -------------------------------------------


def test_built_in_adapters_subclass_the_sdk(notion_client) -> None:
    import portad.adapters as portad_adapters
    from portad.adapters import SourceAdapter, TargetAdapter
    from portad.adapters.huly import HulyAdapter
    from portad.adapters.notion import NotionAdapter

    notion = NotionAdapter(notion_client)
    huly = HulyAdapter()

    assert isinstance(notion, SourceAdapterBase)
    assert isinstance(huly, TargetAdapterBase)
    # The pre-SDK protocols keep accepting them (CLI, isinstance checks).
    assert isinstance(notion, SourceAdapter)
    assert isinstance(huly, TargetAdapter)

    assert notion.info().milestone == "M3"
    assert huly.info().milestone == "M6"
    assert notion.adapter_ref() == "notion@0.1.0"
    assert notion.direction is AdapterDirection.SOURCE
    assert huly.direction is AdapterDirection.TARGET
    assert notion.supports("pages") and not notion.supports("comments")
    assert portad_adapters.REGISTRY["notion"].milestone == "M3"


def test_package_writer_satisfies_the_sink_contract(tmp_path: Path) -> None:
    from portad.adapters.sdk import PackageSink

    root = tmp_path / "sink.portad"
    writer = PackageWriter(root)

    assert isinstance(writer, PackageSink)
    assert writer.root == root


# --- entry-point discovery ---------------------------------------------------


def test_cli_discovers_entry_point_adapters(monkeypatch: pytest.MonkeyPatch) -> None:
    import portad.adapters as portad_adapters

    class PluginSource(MemorySource):
        name = "pluggy"

    class Plugin:
        def load(self):
            return PluginSource

    registry_module = importlib.import_module("portad.adapters.sdk.registry")
    monkeypatch.setattr(registry_module, "entry_points", lambda group=None: [Plugin()])
    monkeypatch.setattr(portad_adapters, "_DISCOVERED", False)

    try:
        providers = runner.invoke(app, ["providers"])
        assert providers.exit_code == 0, providers.stdout
        assert "pluggy" in providers.stdout

        assert has_adapter("pluggy")
        assert isinstance(create_adapter("pluggy"), PluginSource)
    finally:
        registry.unregister("pluggy")
