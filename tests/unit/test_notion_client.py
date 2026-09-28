"""Notion client tests: pagination, rate-limit retry, safe auth errors (M3)."""

from __future__ import annotations

import json

import httpx
import pytest

from portad.adapters.notion.client import NotionAuthError, NotionClient, NotionRateLimitError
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
