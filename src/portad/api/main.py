"""Minimal FastAPI service for the PortaD hosted plane (Railway, review §5)."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from fastapi import FastAPI

try:
    __version__ = version("portad")
except PackageNotFoundError:  # pragma: no cover - source checkout without install
    __version__ = "0.1.0"

app = FastAPI(title="PortaD API", version=__version__)


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "portad-api", "version": __version__}


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
