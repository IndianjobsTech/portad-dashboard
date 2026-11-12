"""Shared fixtures — synthetic packages only, never real user data (Spec §36)."""

from __future__ import annotations

import json
import socket
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from portad.adapters.notion.client import NotionClient
from portad.model import Manifest, ManifestOrigin, Producer
from portad.storage import PackageWriter

# --- Notion golden API fixtures -------------------------------------------

API_DIR = (
    Path(__file__).resolve().parents[1] / "fixtures" / "notion" / "basic-workspace" / "api"
)

NOTION_DB = "dddddddd-dddd-4ddd-8ddd-dddddddddd01"
PAGE_1 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa01"  # top-level page
PAGE_2 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa02"  # database record
PAGE_3 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa03"  # child of PAGE_1
USER_1 = "11111111-1111-4111-8111-111111111101"
USER_2 = "11111111-1111-4111-8111-111111111102"

FIXED_BINARY = b"%PDF-1.4 synthetic fixture payload"


def load_api(name: str) -> dict:
    return json.loads((API_DIR / name).read_text(encoding="utf-8"))


def notion_handler(request: httpx.Request) -> httpx.Response:
    """MockTransport route table for the synthetic workspace."""
    path = request.url.path
    if request.url.host == "prod-files-secure.s3.us-west-2.amazonaws.com":
        return httpx.Response(200, content=FIXED_BINARY)
    if path == "/v1/search":
        body = json.loads(request.content or b"{}")
        if body.get("start_cursor"):
            return httpx.Response(200, json=load_api("search-2.json"))
        return httpx.Response(200, json=load_api("search-1.json"))
    if path == "/v1/users":
        return httpx.Response(200, json=load_api("users.json"))
    if path.startswith("/v1/blocks/") and path.endswith("/children"):
        block_id = path.split("/")[3]
        fixture = API_DIR / f"blocks-{block_id}.json"
        if fixture.is_file():
            return httpx.Response(200, json=json.loads(fixture.read_text(encoding="utf-8")))
        return httpx.Response(404, json={"message": "no blocks fixture"})
    return httpx.Response(404, json={"message": "not found"})


def make_notion_client(
    *, token: str = "test-token", handler=notion_handler, sleep=None
) -> NotionClient:
    http = httpx.Client(
        transport=httpx.MockTransport(handler), base_url="https://api.notion.com/v1"
    )
    kwargs: dict = {"http_client": http}
    if sleep is not None:
        kwargs["sleep"] = sleep
    return NotionClient(token, **kwargs)


@pytest.fixture
def notion_client(monkeypatch: pytest.MonkeyPatch) -> NotionClient:
    mock_notion_media_dns(monkeypatch)
    return make_notion_client()


def mock_notion_media_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    getaddrinfo = socket.getaddrinfo

    def public_media_dns(host: str, port: int, *args, **kwargs):
        if host == "prod-files-secure.s3.us-west-2.amazonaws.com":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", port))]
        return getaddrinfo(host, port, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", public_media_dns)


def make_manifest() -> Manifest:
    return Manifest(
        version="0.1",
        created_at=datetime(2026, 9, 28, 12, 0, tzinfo=UTC),
        producer=Producer(tool="portad", version="0.1.0"),
        source=ManifestOrigin(provider="notion", adapter="notion@0.1.0"),
        objects={},
    )


@pytest.fixture
def package_dir(tmp_path: Path) -> Path:
    """A minimal, fully valid .portad package."""
    root = tmp_path / "demo.portad"
    writer = PackageWriter(root)
    writer.create()
    writer.write_json("pages.json", [])
    writer.write_manifest(make_manifest())
    writer.write_checksums()
    return root


@pytest.fixture
def tampered_package(package_dir: Path) -> Path:
    """A package whose payload changed after checksums were written."""
    (package_dir / "pages.json").write_text(
        json.dumps([{"id": "page_tampered"}]), encoding="utf-8"
    )
    return package_dir
