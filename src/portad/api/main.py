"""Minimal FastAPI service for the PortaD hosted plane (Railway, review §5)."""

from __future__ import annotations

import os
from importlib.metadata import PackageNotFoundError, version

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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
