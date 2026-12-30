"""Adapter contracts and registry (Spec §14–§15 of the review doc, §4.2)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field

from portad.model import AdapterDirection


class Capabilities(BaseModel):
    """Capability declaration driving pre-flight compatibility (review §4.2)."""

    supports: dict[str, bool] = Field(default_factory=dict)
    limits: dict[str, int | str] = Field(default_factory=dict)


class AdapterInfo(BaseModel):
    """Registry entry — a known adapter and its delivery milestone."""

    name: str
    direction: AdapterDirection
    status: str = "planned"
    milestone: str


@runtime_checkable
class SourceAdapter(Protocol):
    def capabilities(self) -> Capabilities: ...

    def inspect(self, config: dict) -> dict: ...

    def export(self, config: dict, sink: object) -> object: ...


@runtime_checkable
class TargetAdapter(Protocol):
    def capabilities(self) -> Capabilities: ...

    def validate(self, package: object) -> list: ...

    def import_data(self, package: object) -> object: ...


#: Known adapters (review §6.2 MVP roadmap)
REGISTRY: dict[str, AdapterInfo] = {
    "notion": AdapterInfo(
        name="notion", direction=AdapterDirection.SOURCE, status="implemented", milestone="M3"
    ),
    "huly": AdapterInfo(
        name="huly", direction=AdapterDirection.TARGET, status="implemented", milestone="M6"
    ),
    "trello": AdapterInfo(
        name="trello", direction=AdapterDirection.SOURCE, status="planned", milestone="v0.3"
    ),
    "clickup": AdapterInfo(
        name="clickup", direction=AdapterDirection.SOURCE, status="planned", milestone="v0.4"
    ),
    "asana": AdapterInfo(
        name="asana", direction=AdapterDirection.SOURCE, status="planned", milestone="v0.4"
    ),
}

#: Adapters with a working implementation in this build.
AVAILABLE = ("notion", "huly")

#: Entry-point discovery runs at most once per process.
_DISCOVERED = False


def _sdk_registry():  # noqa: ANN202 — lazy import avoids a package cycle
    from portad.adapters.sdk import registry

    return registry


def discover_adapters() -> list[str]:
    """Load third-party adapters from ``portad.adapters`` entry points once.

    A plugin that fails to import is skipped (see ``AdapterRegistry``), so
    discovery can never take the CLI down. Returns the newly registered names.
    """
    global _DISCOVERED
    if _DISCOVERED:
        return []
    _DISCOVERED = True
    try:
        return _sdk_registry().load_entry_points()
    except Exception:  # noqa: BLE001 — metadata errors must not break lookups
        return []


def has_adapter(name: str) -> bool:
    if name in AVAILABLE:
        return True
    discover_adapters()
    return name in _sdk_registry()


def all_adapters() -> dict[str, AdapterInfo]:
    """Built-in registry plus every adapter registered in the SDK registry."""
    discover_adapters()
    merged = dict(REGISTRY)
    for info in _sdk_registry().entries():
        merged.setdefault(info.name, info)
    return merged


def create_adapter(name: str):  # noqa: ANN201 — concrete adapter type varies
    """Instantiate an adapter by provider name (lazy imports, no cycles)."""
    if name == "notion":
        from portad.adapters.notion import NotionAdapter

        return NotionAdapter.from_env()
    if name == "huly":
        from portad.adapters.huly import HulyAdapter

        return HulyAdapter()
    discover_adapters()
    return _sdk_registry().create(name)
