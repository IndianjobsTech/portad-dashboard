"""Adapter SDK error hierarchy — one catchable base per failure mode.

Every SDK error carries a stable ``code`` so the CLI and hosted plane can
classify failures without string matching.
"""

from __future__ import annotations


class AdapterError(Exception):
    """Base class for every Adapter SDK failure."""

    code = "ADAPTER_ERROR"

    def __init__(self, message: str, *, provider: str | None = None) -> None:
        super().__init__(message)
        self.provider = provider

    @property
    def message(self) -> str:
        return str(self.args[0]) if self.args else ""

    def __str__(self) -> str:
        return self.message


class AdapterConfigError(AdapterError):
    """Bad or missing adapter configuration (credentials, paths, options)."""

    code = "ADAPTER_CONFIG"


class AdapterNotFoundError(AdapterError, KeyError):
    """No adapter registered under the requested name.

    Also a :class:`KeyError` so callers of the pre-SDK ``create_adapter`` keep
    working.
    """

    code = "ADAPTER_NOT_FOUND"


class DuplicateAdapterError(AdapterError):
    """Two adapters registered under the same name."""

    code = "ADAPTER_DUPLICATE"


class UnsupportedOperation(AdapterError):
    """The adapter exists but does not support this operation/direction."""

    code = "ADAPTER_UNSUPPORTED"


class AdapterExportError(AdapterError):
    """The source adapter failed while producing a package."""

    code = "ADAPTER_EXPORT"


class AdapterImportError(AdapterError):
    """The target adapter failed while consuming a package."""

    code = "ADAPTER_IMPORT"
