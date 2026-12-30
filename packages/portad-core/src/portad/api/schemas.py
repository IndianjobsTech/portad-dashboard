"""Schemas for the PortaD REST API."""

from __future__ import annotations

from pydantic import BaseModel, Field

from portad.adapters import AdapterInfo


class CapabilitiesResponse(BaseModel):
    """Response model for /api/v1/capabilities."""

    providers: list[AdapterInfo]


class CompatibilityPair(BaseModel):
    """A source-to-target compatibility relationship."""

    source: str
    target: str
    status: str = Field(
        ...,
        description="Support tier: 'supported', 'partial', or 'planned'",
    )
    fidelity: str = Field(
        ...,
        description="Expected mapping fidelity (e.g. 'high', 'planned')",
    )
    supported_entities: list[str] = Field(
        default_factory=list,
        description="Entities mapped between this pair",
    )
    details: str = Field(
        ...,
        description="Human-readable description of this integration pair",
    )


class CompatibilityMatrixResponse(BaseModel):
    """Response model for /api/v1/compatibility."""

    matrix: list[CompatibilityPair]
    total_pairs: int
