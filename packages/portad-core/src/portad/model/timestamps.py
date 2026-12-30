"""RFC 3339 UTC timestamps with ``Z`` suffix (Spec §7)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from pydantic import PlainSerializer


def to_rfc3339_utc(value: datetime) -> str:
    """Serialize as RFC 3339 UTC with millisecond precision and ``Z`` suffix."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


#: Timestamps serialize JSON-side as ``2026-09-28T12:00:00.000Z``.
RFC3339UTC = Annotated[datetime, PlainSerializer(to_rfc3339_utc, return_type=str, when_used="json")]
