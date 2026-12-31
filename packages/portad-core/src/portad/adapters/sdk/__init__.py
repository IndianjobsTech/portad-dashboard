"""PortaD Adapter SDK (M8) — build, register, and ship your own adapters.

Public surface::

    from portad.adapters.sdk import (
        Capabilities, SourceAdapterBase, TargetAdapterBase, register,
    )

See :mod:`portad.adapters.sdk.base` for the contract and
:mod:`portad.adapters.sdk.registry` for discovery.
"""

from __future__ import annotations

from portad.adapters import AdapterInfo, Capabilities

from .base import (
    BaseAdapter,
    ExportSummary,
    PackageSink,
    ProgressCallback,
    SourceAdapterBase,
    TargetAdapterBase,
    empty_export_summary,
)
from .errors import (
    AdapterConfigError,
    AdapterError,
    AdapterExportError,
    AdapterImportError,
    AdapterNotFoundError,
    DuplicateAdapterError,
    UnsupportedOperation,
)
from .fixtures import (
    ATTACHMENT_PAYLOAD,
    SyntheticWorkspace,
    assert_valid_package,
    load_ids,
    write_package,
)
from .registry import ENTRY_POINT_GROUP, AdapterRegistry, discover, register, registry

__all__ = [
    "ENTRY_POINT_GROUP",
    "ATTACHMENT_PAYLOAD",
    "AdapterConfigError",
    "AdapterError",
    "AdapterExportError",
    "AdapterInfo",
    "AdapterImportError",
    "AdapterNotFoundError",
    "AdapterRegistry",
    "BaseAdapter",
    "Capabilities",
    "DuplicateAdapterError",
    "ExportSummary",
    "PackageSink",
    "ProgressCallback",
    "SourceAdapterBase",
    "SyntheticWorkspace",
    "TargetAdapterBase",
    "UnsupportedOperation",
    "assert_valid_package",
    "discover",
    "empty_export_summary",
    "load_ids",
    "register",
    "registry",
    "write_package",
]
