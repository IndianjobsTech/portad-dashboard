"""Adapter retry, throttling, interruption, and resume safety tests (Issue #8, Spec §14).

Verifies that provider failures are visible, transient errors back off safely,
unauthorized calls fail fast without leaking credentials, and interrupted
operations can be resumed without duplicating records or corrupting packages.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from portad.adapters.notion import NotionAdapter
from portad.adapters.notion.client import (
    MAX_ATTEMPTS,
    NotionAuthError,
    NotionError,
    NotionRateLimitError,
)
from portad.core import CheckpointStore
from portad.storage import PackageWriter
from portad.validation import validate_package
from tests.conftest import (
    FIXED_BINARY,
    load_api,
    make_notion_client,
    notion_handler,
)


def _store(tmp_path: Path, output: Path) -> CheckpointStore:
    return CheckpointStore.create("export", "notion", output, root=tmp_path / "state")


def test_rate_limit_backoff_is_bounded_and_monotonic() -> None:
    """Verifies that 429 retries are bounded to MAX_ATTEMPTS and backoffs are recorded."""
    sleeps: list[float] = []
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(429, headers={"Retry-After": "0.5"})

    client = make_notion_client(handler=handler, sleep=sleeps.append)
    with pytest.raises(NotionRateLimitError) as exc_info:
        list(client.users())

    assert calls["count"] == MAX_ATTEMPTS
    assert len(sleeps) == MAX_ATTEMPTS - 1
    assert all(delay == 0.5 for delay in sleeps)
    assert exc_info.value.retryable is True


def test_transient_503_recovers_on_retry() -> None:
    """Verifies that transient 503 errors recover transparently on the next attempt."""
    calls = {"count": 0}
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(503, json={"message": "Service unavailable"})
        return httpx.Response(200, json=load_api("users.json"))

    client = make_notion_client(handler=handler, sleep=sleeps.append)
    users = list(client.users())
    assert len(users) == 2
    assert calls["count"] == 2
    assert len(sleeps) == 1


def test_persistent_500_fails_after_max_attempts_with_safe_message() -> None:
    """Verifies that persistent 5xx errors give up after MAX_ATTEMPTS with a safe error."""
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(500, json={"message": "Internal server crash"})

    client = make_notion_client(handler=handler, sleep=lambda _: None)
    with pytest.raises(NotionError) as exc_info:
        list(client.users())

    assert calls["count"] == MAX_ATTEMPTS
    assert exc_info.value.retryable is True
    assert "Notion rate limit persisted after 5 attempts (HTTP 500)" in str(exc_info.value)


def test_auth_401_fails_immediately_without_retry() -> None:
    """Verifies that 401 Unauthorized fails immediately on first attempt and never retries."""
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(401, json={"message": "Invalid token secret_key_12345"})

    client = make_notion_client(handler=handler, sleep=lambda _: None)
    with pytest.raises(NotionAuthError) as exc_info:
        list(client.users())

    assert calls["count"] == 1
    assert exc_info.value.retryable is False
    assert "secret_key_12345" not in str(exc_info.value)


def test_forbidden_403_fails_immediately_without_retry() -> None:
    """Verifies that 403 Forbidden fails on the first attempt with retryable=False."""
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(403, json={"message": "Restricted integration permissions"})

    client = make_notion_client(handler=handler, sleep=lambda _: None)
    with pytest.raises(NotionAuthError) as exc_info:
        list(client.users())

    assert calls["count"] == 1
    assert exc_info.value.retryable is False
    assert "Notion rejected the credentials (HTTP 403)" in str(exc_info.value)


def test_interrupted_export_resumes_without_duplicate_entities(tmp_path: Path) -> None:
    """Verifies that resuming an interrupted export produces a valid package without duplicates."""
    package = tmp_path / "resume_test.portad"
    store = _store(tmp_path, package)
    client = make_notion_client()
    adapter = NotionAdapter(client)

    writer = PackageWriter(package)
    writer.create()

    # Simulate crash before manifest write
    def _crash_before_manifest(*_args):
        raise RuntimeError("simulated crash before manifest")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(PackageWriter, "write_manifest", _crash_before_manifest)
        with pytest.raises(RuntimeError, match="simulated crash"):
            adapter.export({"attachments": True, "resume": False, "checkpoint": store}, writer)

    assert not (package / "manifest.json").exists()

    # Resume the interrupted export
    resumed_store = _store(tmp_path, package)
    assert resumed_store.adopted

    result = adapter.export(
        {"attachments": True, "resume": True, "checkpoint": resumed_store},
        PackageWriter(package),
    )

    report = validate_package(package)
    assert report.ok, [issue.message for issue in report.errors]

    # Check entities are not duplicated
    pages = json.loads((package / "pages.json").read_text(encoding="utf-8"))
    ids = [p["id"] for p in pages]
    assert len(ids) == len(set(ids)), "Entities must not be duplicated on resume"
    assert len(pages) == result["objects"]["page"]


def test_partial_attachment_download_does_not_redownload(tmp_path: Path) -> None:
    """Verifies that attachments already downloaded in a previous run are preserved."""
    package = tmp_path / "partial_download.portad"
    store = _store(tmp_path, package)
    download_calls = {"count": 0}

    def counting_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "prod-files-secure.s3.us-west-2.amazonaws.com":
            download_calls["count"] += 1
            return httpx.Response(200, content=FIXED_BINARY)
        return notion_handler(request)

    client = make_notion_client(handler=counting_handler)
    adapter = NotionAdapter(client)

    writer = PackageWriter(package)
    writer.create()

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            PackageWriter,
            "write_manifest",
            lambda *_: (_ for _ in ()).throw(RuntimeError("crash")),
        )
        with pytest.raises(RuntimeError):
            adapter.export({"attachments": True, "resume": False, "checkpoint": store}, writer)

    first_downloads = download_calls["count"]
    assert first_downloads > 0

    resumed_store = _store(tmp_path, package)
    assert resumed_store.adopted

    adapter.export(
        {"attachments": True, "resume": True, "checkpoint": resumed_store},
        PackageWriter(package),
    )

    assert download_calls["count"] == first_downloads, "Resume must not re-download attachments"


def test_checkpoint_change_in_parameters_refuses_unsafe_resume(tmp_path: Path) -> None:
    """Verifies that changing target path or provider rejects adopting the old checkpoint."""
    output1 = tmp_path / "pkg1.portad"
    output2 = tmp_path / "pkg2.portad"

    store1 = _store(tmp_path, output1)
    store1.mark("started")
    store1.finish()

    # Reopening with different output path must not adopt store1
    store2 = _store(tmp_path, output2)
    assert not store2.adopted
    assert not store2.complete
