"""Adapter registry — registration, lookup, and third-party discovery.

Built-ins (``notion``, ``huly``) stay in :data:`portad.adapters.REGISTRY`;
this registry is the extension point for community adapters (M8).

Two ways in:

1. ``registry.register(MyAdapter)`` at import time, or
2. a ``[project.entry-points."portad.adapters"]`` entry in the plugin's
   ``pyproject.toml`` pointing at the class (or a zero-arg factory).
"""

from __future__ import annotations

from collections.abc import Iterator
from importlib.metadata import entry_points
from typing import Any

from portad.adapters import AdapterInfo

from .base import BaseAdapter
from .errors import AdapterNotFoundError, DuplicateAdapterError

#: Entry-point group community adapters publish under.
ENTRY_POINT_GROUP = "portad.adapters"


def _adapter_class(loaded: Any) -> type[BaseAdapter]:
    """Resolve an entry point: the adapter class, or a zero-arg factory."""
    candidate = loaded if isinstance(loaded, type) else loaded()
    if not isinstance(candidate, type) or not issubclass(candidate, BaseAdapter):
        raise TypeError(f"entry point did not resolve to an adapter class: {loaded!r}")
    return candidate


class AdapterRegistry:
    """A named collection of adapters keyed by provider slug."""

    def __init__(self, name: str = "default") -> None:
        self.name = name
        self._adapters: dict[str, type[BaseAdapter]] = {}

    def register(
        self, adapter_cls: type[BaseAdapter], *, replace: bool = False
    ) -> type[BaseAdapter]:
        """Register an adapter class (decorator-friendly; returns the class)."""
        if not isinstance(adapter_cls, type) or not issubclass(adapter_cls, BaseAdapter):
            raise TypeError(f"{self.name}: expected a BaseAdapter subclass, got {adapter_cls!r}")
        provider = getattr(adapter_cls, "name", None)
        if not isinstance(provider, str) or not provider:
            raise TypeError(
                f"{self.name}: {adapter_cls.__name__} must define a lowercase `name` "
                "class attribute"
            )
        existing = self._adapters.get(provider)
        if existing is not None and existing is not adapter_cls and not replace:
            raise DuplicateAdapterError(
                f"an adapter named '{provider}' is already registered "
                f"({existing.__module__}.{existing.__qualname__})",
                provider=provider,
            )
        self._adapters[provider] = adapter_cls
        return adapter_cls

    def unregister(self, name: str) -> type[BaseAdapter] | None:
        """Drop an adapter; returns it (or ``None`` if it was not registered)."""
        return self._adapters.pop(name, None)

    def clear(self) -> None:
        self._adapters.clear()

    def get(self, name: str) -> type[BaseAdapter]:
        try:
            return self._adapters[name]
        except KeyError:
            raise AdapterNotFoundError(
                f"no adapter registered for '{name}'", provider=name
            ) from None

    def create(self, name: str, *args: Any, **kwargs: Any) -> BaseAdapter:
        """Instantiate a registered adapter."""
        return self.get(name)(*args, **kwargs)

    def names(self) -> list[str]:
        return sorted(self._adapters)

    def entries(self) -> list[AdapterInfo]:
        """Registry entries sorted by provider name (``portad providers`` view)."""
        return [cls.info() for cls in (self._adapters[key] for key in self.names())]

    def __contains__(self, name: object) -> bool:
        return name in self._adapters

    def __len__(self) -> int:
        return len(self._adapters)

    def __iter__(self) -> Iterator[str]:
        return iter(self.names())

    def load_entry_points(self, group: str = ENTRY_POINT_GROUP) -> list[str]:
        """Discover adapters published as entry points; returns registered names.

        A broken plugin is skipped, never fatal — one bad wheel must not take
        the CLI down with it.
        """
        discovered: list[str] = []
        for ep in entry_points(group=group):
            try:
                adapter_cls = _adapter_class(ep.load())
                self.register(adapter_cls, replace=True)
            except Exception:  # noqa: BLE001 — isolate third-party failures
                continue
            discovered.append(adapter_cls.name)
        return discovered


#: Process-wide registry used by the CLI and by ``@register``.
registry = AdapterRegistry("sdk")


def register(adapter_cls: type[BaseAdapter]) -> type[BaseAdapter]:
    """Register ``adapter_cls`` in the process-wide SDK registry."""
    return registry.register(adapter_cls)


def discover(group: str = ENTRY_POINT_GROUP) -> list[str]:
    """Load third-party adapters from entry points into the SDK registry."""
    return registry.load_entry_points(group)
