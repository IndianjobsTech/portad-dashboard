"""Adapter SDK base classes — the contract every PortaD adapter implements.

Direction is fixed at class definition time (review §4.2):

* :class:`SourceAdapterBase` — ``inspect`` / ``export`` a provider into a
  ``.portad`` package.
* :class:`TargetAdapterBase` — ``validate`` / ``import_data`` a package into a
  provider.

Minimal source adapter::

    from portad.adapters.sdk import Capabilities, SourceAdapterBase

    class AcmeAdapter(SourceAdapterBase):
        name = "acme"
        version = "0.1.0"

        def capabilities(self) -> Capabilities:
            return Capabilities(supports={"pages": True, "comments": False})

        def inspect(self, config: dict) -> dict: ...
        def export(self, config: dict, sink, progress=None) -> ExportSummary: ...

Then register it with ``portad.adapters.sdk.registry.register(AcmeAdapter)``
(or publish a ``portad.adapters`` entry point) and it becomes available to the
CLI as ``portad export acme``.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar, Protocol, runtime_checkable

from portad.adapters import AdapterInfo, Capabilities
from portad.model import AdapterDirection, Manifest
from portad.storage import DEFAULT_CHECKSUMS_FILE, ChecksumsFile, PackageWriter

from .errors import UnsupportedOperation

ProgressCallback = Callable[[str, int, int], None]

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

#: What a source adapter's ``export`` must return (CLI consumes these keys).
ExportSummary = dict[str, Any]


@runtime_checkable
class PackageSink(Protocol):
    """Everything an adapter may write through — ``portad.storage.PackageWriter``.

    ``export`` receives this, so an adapter never has to know how the package
    is laid out on disk (Spec §2).
    """

    #: Package root, for adapters that build nested paths themselves.
    root: Path

    def write_json(self, name: str, payload: Any) -> Path: ...

    def write_jsonl(self, name: str, entities: list[Any]) -> Path: ...

    def write_bytes(self, name: str, data: bytes) -> Path: ...

    def write_manifest(self, manifest: Manifest) -> Path: ...

    def write_checksums(
        self, exclude: tuple[str, ...] = (DEFAULT_CHECKSUMS_FILE,)
    ) -> ChecksumsFile: ...


#: Compile-time proof that the real writer satisfies :class:`PackageSink`
#: (mypy checks structural conformance here; tests check it at runtime).
PACKAGE_WRITER_TYPE: type[PackageSink] = PackageWriter


def empty_export_summary() -> ExportSummary:
    """A zeroed :data:`ExportSummary` — the safe default for empty exports."""
    return {"objects": {}, "attachments": {}, "warnings": []}


class BaseAdapter(ABC):
    """Shared metadata for source and target adapters."""

    #: Provider slug, lowercase (``^[a-z0-9]+(?:-[a-z0-9]+)*$``).
    name: ClassVar[str]
    #: Adapter semantic version, used for ``SourceRef.adapter`` provenance.
    version: ClassVar[str] = "0.1.0"
    direction: ClassVar[AdapterDirection]
    #: Registry status shown by ``portad providers``.
    status: ClassVar[str] = "implemented"
    #: Milestone that delivered the adapter (``M3``, ``v0.3``, …).
    milestone: ClassVar[str] = "M8"

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        declared = cls.__dict__
        if "name" in declared:
            provider = declared["name"]
            if not isinstance(provider, str) or not _SLUG_RE.match(provider):
                raise TypeError(
                    f"{cls.__name__}.name must be a lowercase slug like 'acme', got {provider!r}"
                )
        if "direction" in declared and not isinstance(declared["direction"], AdapterDirection):
            raise TypeError(
                f"{cls.__name__}.direction must be an AdapterDirection "
                f"(AdapterDirection.SOURCE or AdapterDirection.TARGET)"
            )
        if getattr(cls, "direction", None) is None:
            raise TypeError(
                f"{cls.__name__} must set direction = AdapterDirection.SOURCE or .TARGET"
            )

    @classmethod
    def info(cls) -> AdapterInfo:
        """Registry entry for this adapter."""
        return AdapterInfo(
            name=cls.name,
            direction=cls.direction,
            status=cls.status,
            milestone=cls.milestone,
        )

    @classmethod
    def adapter_ref(cls) -> str:
        """Provenance string written to ``SourceRef.adapter`` (``name@semver``)."""
        return f"{cls.name}@{cls.version}"

    def capabilities(self) -> Capabilities:
        """What this adapter supports; override to drive pre-flight reports."""
        return Capabilities()

    def supports(self, feature: str) -> bool:
        return bool(self.capabilities().supports.get(feature, False))

    def require(self, feature: str) -> None:
        """Raise :class:`UnsupportedOperation` when a feature is declared off."""
        if not self.supports(feature):
            raise UnsupportedOperation(
                f"{self.name} does not support '{feature}'", provider=self.name
            )


class SourceAdapterBase(BaseAdapter):
    """Read side: ``inspect`` a provider, ``export`` it to a package."""

    direction: ClassVar[AdapterDirection] = AdapterDirection.SOURCE

    @abstractmethod
    def inspect(self, config: dict[str, Any]) -> dict[str, Any]:
        """Readiness summary (``provider``, ``counts``, ``compatibility``, …)."""

    @abstractmethod
    def export(
        self,
        config: dict[str, Any],
        sink: PackageSink,
        progress: ProgressCallback | None = None,
    ) -> ExportSummary:
        """Write a ``.portad`` package through ``sink``.

        Must return an :func:`empty_export_summary`-shaped dict:
        ``objects`` (per-type counts), ``attachments`` (per-status counts),
        ``warnings`` (human-readable strings).

        Resume contract: when ``config["resume"]`` is true, reuse local
        artifacts already written by *this* run (``config["checkpoint"]`` is
        the matching :class:`portad.core.checkpoint.CheckpointStore`, or
        ``None``) instead of producing them again. Never adopt a file whose
        provenance the checkpoint does not vouch for.
        """


class TargetAdapterBase(BaseAdapter):
    """Write side: ``validate`` a package, ``import_data`` it into a provider."""

    direction: ClassVar[AdapterDirection] = AdapterDirection.TARGET

    @abstractmethod
    def validate(self, package: Any) -> list[Any]:
        """Target-side acceptance checks for a package (empty list = fine)."""

    @abstractmethod
    def import_data(
        self,
        package: Any,
        output: Any,
        progress: ProgressCallback | None = None,
        config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Materialise the package in ``output``; return a summary dict.

        The summary should carry ``output``, ``files_written``, ``classes`` and
        ``warnings`` — the keys the CLI renders. ``config["resume"]`` asks for
        the same resume contract as :meth:`SourceAdapterBase.export`: reuse
        artifacts this run already produced rather than duplicating them, and
        report the count as ``reused_files``.
        """
