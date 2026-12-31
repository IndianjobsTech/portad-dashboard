"""End-to-end suite: CLI pipeline -> HTML report -> real browser (Playwright).

Skipped (not failed) when Playwright or Chromium is unavailable — see
``browser_skip_reason`` below.
"""

from __future__ import annotations

from pathlib import Path

import pytest


def browser_skip_reason() -> str | None:
    """Why the E2E suite cannot run right now, or ``None`` when it can."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "playwright is not installed (uv sync)"
    try:
        with sync_playwright() as pw:
            if not Path(pw.chromium.executable_path).exists():
                return "chromium is not installed (uv run playwright install chromium)"
    except Exception as exc:  # noqa: BLE001 — report any driver problem as a skip
        return f"playwright cannot start: {exc}"
    return None


_SKIP_REASON = browser_skip_reason()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if _SKIP_REASON is None:
        return
    for item in items:
        item.add_marker(pytest.mark.skip(reason=_SKIP_REASON))
