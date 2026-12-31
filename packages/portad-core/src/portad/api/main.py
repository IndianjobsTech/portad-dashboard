"""Minimal FastAPI service for the PortaD hosted plane (Railway, review §5)."""

from __future__ import annotations

import os
from importlib.metadata import PackageNotFoundError, version

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from portad.adapters import AdapterInfo, all_adapters
from portad.api.schemas import CompatibilityMatrixResponse, CompatibilityPair

try:
    __version__ = version("portad")
except PackageNotFoundError:  # pragma: no cover - source checkout without install
    __version__ = "0.1.0"

app = FastAPI(title="PortaD API", version=__version__)

_extra_origins = [
    origin.strip()
    for origin in os.environ.get("PORTAD_EXTRA_ORIGINS", "").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "https://portad.vishmuka.in",
        *_extra_origins,
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "portad-api", "version": __version__}


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get(
    "/api/v1/capabilities",
    response_model=dict[str, list[AdapterInfo]],
)
def capabilities() -> dict[str, list[AdapterInfo]]:
    """Return registered source and target adapter metadata."""
    providers = sorted(
        all_adapters().values(),
        key=lambda adapter: adapter.name,
    )
    return {"providers": providers}


@app.get(
    "/api/v1/compatibility",
    response_model=CompatibilityMatrixResponse,
)
def compatibility() -> CompatibilityMatrixResponse:
    """Return the source-to-target compatibility matrix with fidelity ratings."""
    pairs = [
        CompatibilityPair(
            source="notion",
            target="huly",
            status="supported",
            fidelity="high",
            supported_entities=["Page", "Database", "DatabaseRecord", "Comment", "Attachment"],
            details="Direct mapping of Notion pages, databases, and attachments into Huly UIF.",
        ),
        CompatibilityPair(
            source="fixtures",
            target="huly",
            status="supported",
            fidelity="high",
            supported_entities=["Page", "Database", "DatabaseRecord", "Comment", "Attachment"],
            details="Synthetic fixtures for automated validation and zero-credential demos.",
        ),
        CompatibilityPair(
            source="trello",
            target="huly",
            status="planned",
            fidelity="planned",
            supported_entities=["Board", "List", "Card", "Checklist", "Attachment"],
            details="Planned for milestone v0.3.",
        ),
        CompatibilityPair(
            source="clickup",
            target="huly",
            status="planned",
            fidelity="planned",
            supported_entities=["Space", "Folder", "List", "Task", "CustomField"],
            details="Planned for milestone v0.4.",
        ),
        CompatibilityPair(
            source="asana",
            target="huly",
            status="planned",
            fidelity="planned",
            supported_entities=["Project", "Task", "Section", "Tag"],
            details="Planned for milestone v0.4.",
        ),
        CompatibilityPair(
            source="notion",
            target="notion",
            status="planned",
            fidelity="planned",
            supported_entities=["Page", "Database"],
            details="Round-trip Notion backup and workspace restore (planned).",
        ),
    ]
    return CompatibilityMatrixResponse(matrix=pairs, total_pairs=len(pairs))
