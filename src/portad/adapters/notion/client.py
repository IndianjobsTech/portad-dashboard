"""Notion API client: authentication, rate limiting, pagination (M3).

- Auth: ``NOTION_TOKEN`` bearer header — the token is never logged (Spec §14).
- Rate limits: 429/5xx retried with exponential backoff honouring Retry-After.
- Pagination: unified cursor iterator for search / users / block children.
"""

from __future__ import annotations

import ipaddress
import socket
import time
from collections.abc import Iterator
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from portad.security import redact

DEFAULT_BASE_URL = "https://api.notion.com/v1"
DOWNLOAD_HOSTS = frozenset(
    {
        "prod-files-secure.s3.us-west-2.amazonaws.com",
        "s3.us-west-2.amazonaws.com",
        "secure.notion-static.com",
    }
)
NOTION_VERSION = "2022-06-28"
DEFAULT_PAGE_SIZE = 100
MAX_ATTEMPTS = 5
MAX_DOWNLOAD_REDIRECTS = 5


class NotionError(Exception):
    """Provider error with a safe, redacted message (Spec §14)."""

    def __init__(self, message: str, *, code: str = "PROVIDER_ERROR", retryable: bool = False):
        super().__init__(redact(message))
        self.code = code
        self.retryable = retryable


class NotionAuthError(NotionError):
    def __init__(self, message: str, *, code: str = "AUTH"):
        super().__init__(message, code=code, retryable=False)


class NotionRateLimitError(NotionError):
    def __init__(self, message: str):
        super().__init__(message, code="RATE_LIMITED", retryable=True)


def _retry_delay(response: httpx.Response, fallback: float) -> float:
    raw = response.headers.get("Retry-After")
    if raw:
        try:
            return max(float(raw), 0.0)
        except ValueError:
            pass
    return fallback


def _safe_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
        message = payload.get("message") or payload.get("code") or ""
        return redact(str(message))
    except ValueError:
        return ""


class NotionClient:
    """Small Notion REST wrapper. Inject ``http_client`` for tests (MockTransport)."""

    def __init__(
        self,
        token: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        http_client: httpx.Client | None = None,
        sleep: Any = time.sleep,
        max_attempts: int = MAX_ATTEMPTS,
        page_size: int = DEFAULT_PAGE_SIZE,
    ):
        if not token:
            raise NotionAuthError(
                "NOTION_TOKEN is not set — run `export NOTION_TOKEN=...` (never commit it)",
                code="MISSING_TOKEN",
            )
        self._token = token
        self._sleep = sleep
        self._max_attempts = max_attempts
        self._page_size = page_size
        self._client = http_client or httpx.Client(
            base_url=base_url, timeout=30.0, follow_redirects=False
        )

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
        }

    def request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        delay = 1.0
        last_status = ""
        for attempt in range(1, self._max_attempts + 1):
            try:
                response = self._client.request(
                    method, path, json=json, params=params, headers=self._headers()
                )
            except httpx.HTTPError as exc:
                raise NotionError(
                    f"network error calling Notion ({type(exc).__name__})",
                    code="NETWORK",
                    retryable=True,
                ) from exc

            if response.status_code == 429 or response.status_code >= 500:
                last_status = f"HTTP {response.status_code}"
                if attempt == self._max_attempts:
                    break
                self._sleep(_retry_delay(response, delay))
                delay = min(delay * 2, 8.0)
                continue
            if response.status_code in (401, 403):
                raise NotionAuthError(
                    f"Notion rejected the credentials (HTTP {response.status_code}) — "
                    "check NOTION_TOKEN"
                )
            if response.status_code >= 400:
                detail = _safe_detail(response)
                raise NotionError(
                    f"Notion API {method} {path} failed: HTTP {response.status_code} {detail}",
                    code=f"HTTP_{response.status_code}",
                )
            return response.json() if response.content else {}

        raise NotionRateLimitError(
            f"Notion rate limit persisted after {self._max_attempts} attempts ({last_status})"
        )

    def _paginate(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Iterator[dict[str, Any]]:
        payload = dict(json or {})
        query = dict(params or {})
        payload.setdefault("page_size", self._page_size)
        query.setdefault("page_size", self._page_size)
        cursor: str | None = None
        while True:
            if cursor is not None:
                if method.upper() == "POST":
                    payload["start_cursor"] = cursor
                else:
                    query["start_cursor"] = cursor
            data = self.request(
                method,
                path,
                json=payload if method.upper() == "POST" else None,
                params=query if method.upper() == "GET" else None,
            )
            yield from data.get("results", [])
            if not data.get("has_more"):
                return
            next_cursor = data.get("next_cursor")
            if not next_cursor or next_cursor == cursor:
                raise NotionError(
                    "pagination cursor did not advance",
                    code="PAGINATION",
                    retryable=False,
                )
            cursor = next_cursor

    def search(self, object_type: str | None = None) -> Iterator[dict[str, Any]]:
        """All pages/databases visible to the integration (POST /search)."""
        payload: dict[str, Any] = {}
        if object_type:
            payload["filter"] = {"property": "object", "value": object_type}
        yield from self._paginate("POST", "/search", json=payload)

    def users(self) -> Iterator[dict[str, Any]]:
        yield from self._paginate("GET", "/users")

    def block_children(self, block_id: str) -> Iterator[dict[str, Any]]:
        yield from self._paginate("GET", f"/blocks/{block_id}/children")

    def download(self, url: str) -> bytes:
        """Fetch a payload URL without the API Authorization header."""
        current_url = url
        for redirect_count in range(MAX_DOWNLOAD_REDIRECTS + 1):
            self._validate_download_url(current_url)
            try:
                response = self._client.get(current_url, follow_redirects=False)
            except httpx.HTTPError as exc:
                raise NotionError(
                    f"download failed ({type(exc).__name__})", code="DOWNLOAD", retryable=True
                ) from exc
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("Location")
                if not location or redirect_count == MAX_DOWNLOAD_REDIRECTS:
                    raise NotionError(
                        "download failed: invalid or excessive redirects",
                        code="DOWNLOAD",
                        retryable=False,
                    )
                current_url = urljoin(current_url, location)
                continue
            if 300 <= response.status_code < 400:
                raise NotionError(
                    f"download failed: HTTP {response.status_code}",
                    code="DOWNLOAD",
                    retryable=False,
                )
            if response.status_code >= 400:
                raise NotionError(
                    f"download failed: HTTP {response.status_code}",
                    code="DOWNLOAD",
                    retryable=True,
                )
            return response.content

        raise NotionError("download failed: excessive redirects", code="DOWNLOAD")

    @staticmethod
    def _validate_download_url(url: str) -> None:
        try:
            parsed = urlsplit(url)
            hostname = (parsed.hostname or "").rstrip(".").lower()
            port = parsed.port
        except ValueError as exc:
            raise NotionError(
                "download failed: malformed media URL",
                code="DOWNLOAD",
                retryable=False,
            ) from exc
        if (
            parsed.scheme != "https"
            or hostname not in DOWNLOAD_HOSTS
            or parsed.username is not None
            or parsed.password is not None
            or port not in (None, 443)
        ):
            raise NotionError(
                "download failed: URL is not an allowed Notion media URL",
                code="DOWNLOAD",
                retryable=False,
            )
        try:
            addresses = socket.getaddrinfo(hostname, port or 443, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise NotionError(
                f"download failed ({type(exc).__name__})", code="DOWNLOAD", retryable=True
            ) from exc
        if not addresses or any(
            not ipaddress.ip_address(address[4][0]).is_global for address in addresses
        ):
            raise NotionError(
                "download failed: media host resolved to a non-public address",
                code="DOWNLOAD",
                retryable=False,
            )

    def close(self) -> None:
        self._client.close()
