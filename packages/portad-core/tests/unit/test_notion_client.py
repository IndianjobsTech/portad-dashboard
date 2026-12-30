"""Notion client tests: pagination, rate-limit retry, safe auth errors (M3)."""

from __future__ import annotations

import json
import socket

import httpx
import pytest

from portad.adapters.notion.client import (
    NotionAuthError,
    NotionClient,
    NotionError,
    NotionRateLimitError,
)
from tests.conftest import load_api, make_notion_client


def test_search_paginates_with_cursor(notion_client: NotionClient) -> None:
    results = list(notion_client.search())
    assert len(results) == 4  # 1 database + 3 pages across two cursor pages
    objects = {obj["object"] for obj in results}
    assert objects == {"database", "page"}


def test_users_list(notion_client: NotionClient) -> None:
    users = list(notion_client.users())
    assert len(users) == 2
    assert {user["name"] for user in users} == {"PortaD Bot", "Alice"}


def test_block_children(notion_client: NotionClient) -> None:
    blocks = list(notion_client.block_children("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa01"))
    assert len(blocks) == 5
    assert {block["type"] for block in blocks} == {
        "paragraph",
        "heading_1",
        "image",
        "child_page",
        "table",
    }


def test_rate_limit_retries_with_backoff() -> None:
    sleeps: list[float] = []
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/users":
            calls["count"] += 1
            if calls["count"] == 1:
                return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, json=load_api("users.json"))

    client = make_notion_client(handler=handler, sleep=sleeps.append)
    users = list(client.users())
    assert len(users) == 2
    assert calls["count"] == 2
    assert sleeps == [0.0]


def test_rate_limit_gives_up_after_max_attempts() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "0"})

    client = make_notion_client(handler=handler, sleep=lambda _: None)
    with pytest.raises(NotionRateLimitError) as excinfo:
        list(client.users())
    assert excinfo.value.code == "RATE_LIMITED"
    assert excinfo.value.retryable is True


def test_auth_error_never_leaks_token() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "API token is invalid: test-token"})

    client = make_notion_client(handler=handler, sleep=lambda _: None)
    with pytest.raises(NotionAuthError) as excinfo:
        list(client.users())
    message = str(excinfo.value)
    assert "NOTION_TOKEN" in message
    assert "test-token" not in message


def test_missing_token_rejected_upfront() -> None:
    with pytest.raises(NotionAuthError) as excinfo:
        NotionClient("")
    assert "NOTION_TOKEN" in str(excinfo.value)


def test_provider_error_is_safe_and_retryable_flagged() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"message": "bad request"})

    client = make_notion_client(handler=handler, sleep=lambda _: None)
    with pytest.raises(Exception) as excinfo:
        client.request("POST", "/search", json={})
    assert "400" in str(excinfo.value)
    assert getattr(excinfo.value, "retryable", None) is False


def test_search_filter_payload_shape() -> None:
    captured: dict = {}
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content or b"{}")
        calls["count"] += 1
        if calls["count"] == 1:
            captured.update(body)
            return httpx.Response(200, json=load_api("search-1.json"))
        return httpx.Response(200, json=load_api("search-2.json"))

    client = make_notion_client(handler=handler, sleep=lambda _: None)
    list(client.search(object_type="page"))
    assert captured["filter"] == {"property": "object", "value": "page"}
    assert captured["page_size"] == 100
    assert calls["count"] == 2  # paginated to the terminal cursor page


def test_stuck_cursor_raises_instead_of_looping() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "results": [{"object": "page", "id": "x"}],
                "has_more": True,
                "next_cursor": "same-cursor",
            },
        )

    client = make_notion_client(handler=handler, sleep=lambda _: None)
    with pytest.raises(Exception) as excinfo:
        list(client.search())
    assert "cursor did not advance" in str(excinfo.value)


def test_download_accepts_public_notion_media_host(monkeypatch: pytest.MonkeyPatch) -> None:
    def public_dns(host: str, port: int, *, type: int) -> list[tuple]:
        return [(socket.AF_INET, type, 6, "", ("8.8.8.8", port))]

    monkeypatch.setattr(socket, "getaddrinfo", public_dns)
    client = make_notion_client(
        handler=lambda request: httpx.Response(200, content=b"payload")
    )

    assert (
        client.download("https://prod-files-secure.s3.us-west-2.amazonaws.com/file")
        == b"payload"
    )


def test_download_rejects_untrusted_host() -> None:
    client = make_notion_client(handler=lambda request: httpx.Response(200, content=b"payload"))

    with pytest.raises(NotionError, match="not an allowed Notion media URL"):
        client.download("https://internal.example.test/file")


def test_download_rejects_private_media_host_resolution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def private_dns(host: str, port: int, *, type: int) -> list[tuple]:
        return [(socket.AF_INET, type, 6, "", ("10.0.0.5", port))]

    monkeypatch.setattr(socket, "getaddrinfo", private_dns)
    client = make_notion_client(handler=lambda request: httpx.Response(200, content=b"payload"))

    with pytest.raises(NotionError, match="non-public address"):
        client.download("https://prod-files-secure.s3.us-west-2.amazonaws.com/file")


def test_download_validates_redirect_target(monkeypatch: pytest.MonkeyPatch) -> None:
    def public_dns(host: str, port: int, *, type: int) -> list[tuple]:
        return [(socket.AF_INET, type, 6, "", ("8.8.8.8", port))]

    monkeypatch.setattr(socket, "getaddrinfo", public_dns)
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/private"})

    client = make_notion_client(handler=handler)
    with pytest.raises(NotionError, match="not an allowed Notion media URL"):
        client.download("https://prod-files-secure.s3.us-west-2.amazonaws.com/file")

    assert len(requests) == 1
@pytest.mark.parametrize(
    "url",
    [
        "http://prod-files-secure.s3.us-west-2.amazonaws.com/file",
        "https://prod-files-secure.s3.us-west-2.amazonaws.com:8443/file",
        "https://user:password@prod-files-secure.s3.us-west-2.amazonaws.com/file",
    ],
)
def test_download_rejects_unsafe_url_variants(url: str) -> None:
    client = make_notion_client(
        handler=lambda request: httpx.Response(200, content=b"payload")
    )

    with pytest.raises(NotionError):
        client.download(url)


def test_download_rejects_untrusted_https_redirect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def public_dns(host: str, port: int, *, type: int) -> list[tuple]:
        return [(socket.AF_INET, type, 6, "", ("8.8.8.8", port))]

    monkeypatch.setattr(socket, "getaddrinfo", public_dns)
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            302,
            headers={"Location": "https://internal.example.test/private"},
        )

    client = make_notion_client(handler=handler)

    with pytest.raises(NotionError, match="not an allowed Notion media URL"):
        client.download(
            "https://prod-files-secure.s3.us-west-2.amazonaws.com/file"
        )

    assert len(requests) == 1


def test_download_rejects_excessive_redirects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def public_dns(host: str, port: int, *, type: int) -> list[tuple]:
        return [(socket.AF_INET, type, 6, "", ("8.8.8.8", port))]

    monkeypatch.setattr(socket, "getaddrinfo", public_dns)
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            302,
            headers={
                "Location": "https://prod-files-secure.s3.us-west-2.amazonaws.com/file"
            },
        )

    client = make_notion_client(handler=handler)

    with pytest.raises(NotionError, match="invalid or excessive redirects"):
        client.download(
            "https://prod-files-secure.s3.us-west-2.amazonaws.com/file"
        )

    assert len(requests) == 6