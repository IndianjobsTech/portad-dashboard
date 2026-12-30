"""Notion block → portad-richtext conversion (pure functions, Spec §8).

Loss is explicit: unknown or unrepresentable block types are reported, never
silently dropped (review §3.3 "transparent loss").
"""

from __future__ import annotations

from typing import Any

from portad.model import deterministic_id

NOTION_PAGE_BASE = "https://www.notion.so"

#: Media blocks we can represent via the Spec §8 ``image`` block.
MEDIA_BLOCKS = {"image", "file", "pdf"}

#: Blocks whose children are exported as standalone objects — no recursion.
NESTED_OBJECT_BLOCKS = {"child_page", "child_database"}

_EXT_MIME = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".zip": "application/zip",
    ".txt": "text/plain",
    ".csv": "text/csv",
}


def guess_mime(url: str) -> str:
    path = url.split("?", 1)[0].lower()
    for ext, mime in _EXT_MIME.items():
        if path.endswith(ext):
            return mime
    return "application/octet-stream"


def extension_for(mime: str) -> str:
    for ext, known in _EXT_MIME.items():
        if known == mime:
            return ext
    return ""


def spans(rich_text: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Notion rich_text array → portad-richtext spans with marks (Spec §8)."""
    result: list[dict[str, Any]] = []
    for item in rich_text or []:
        annotations = item.get("annotations") or {}
        marks = [
            {"type": flag}
            for flag in ("bold", "italic", "strikethrough", "code")
            if annotations.get(flag)
        ]
        href = item.get("href")
        if not href:
            link = (item.get("text") or {}).get("link") or {}
            href = link.get("url")
        if href:
            marks.append({"type": "link", "href": href})
        result.append({"text": item.get("plain_text", ""), "marks": marks})
    return result


def _caption(data: dict[str, Any]) -> str:
    return "".join(
        item.get("plain_text", "") for item in data.get("caption") or []
    ).strip()


def convert_block(
    block: dict[str, Any],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str | None]:
    """Convert one block.

    Returns ``(value_block, attachment_descriptor, unsupported_type)`` — exactly
    one of the three is set (divider yields a value block with no spans).
    """
    kind = block.get("type") or ""
    data = block.get(kind) or {}
    block_id = block.get("id", "")

    if kind == "paragraph":
        return {"type": "paragraph", "spans": spans(data.get("rich_text"))}, None, None
    if kind in ("heading_1", "heading_2", "heading_3"):
        return (
            {"type": "heading", "level": int(kind[-1]), "spans": spans(data.get("rich_text"))},
            None,
            None,
        )
    if kind == "bulleted_list_item":
        return {"type": "bulleted_list", "spans": spans(data.get("rich_text"))}, None, None
    if kind == "numbered_list_item":
        return {"type": "numbered_list", "spans": spans(data.get("rich_text"))}, None, None
    if kind == "to_do":
        prefix = "[x] " if data.get("checked") else "[ ] "
        items = spans(data.get("rich_text"))
        if items:
            items[0] = {**items[0], "text": prefix + items[0]["text"]}
        else:
            items = [{"text": prefix, "marks": []}]
        return {"type": "bulleted_list", "spans": items}, None, None
    if kind in ("quote", "callout"):
        return {"type": "quote", "spans": spans(data.get("rich_text"))}, None, None
    if kind == "code":
        text = "".join(item.get("plain_text", "") for item in data.get("rich_text") or [])
        return {"type": "code", "text": text, "language": data.get("language")}, None, None
    if kind == "divider":
        return {"type": "divider"}, None, None
    if kind in MEDIA_BLOCKS:
        source = data.get("file") or data.get("external") or {}
        url = source.get("url") or ""
        mime = guess_mime(url)
        attachment_id = deterministic_id("attachment", block_id)
        descriptor = {
            "id": attachment_id,
            "source_id": block_id,
            "source_reference": url or f"notion:block:{block_id}",
            "url": url,
            "mime_type": mime,
            "filename": _caption(data) or block_id,
        }
        return {"type": "image", "attachment_id": attachment_id}, descriptor, None
    if kind in NESTED_OBJECT_BLOCKS:
        title = data.get("title") or block_id
        href = f"{NOTION_PAGE_BASE}/{block_id.replace('-', '')}"
        span = {"text": title, "marks": [{"type": "link", "href": href}]}
        return {"type": "paragraph", "spans": [span]}, None, None
    return None, None, kind or "unknown"
