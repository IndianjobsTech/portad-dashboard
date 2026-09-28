"""portad-richtext → Markdown rendering (used by document-style targets)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}


def render_inline(spans: list[dict[str, Any]] | None) -> str:
    """Render spans with marks; wrappers apply in a fixed, documented order."""
    parts: list[str] = []
    for span in spans or []:
        text = str(span.get("text", ""))
        marks = {mark.get("type"): mark for mark in span.get("marks") or []}
        if "code" in marks:
            text = f"`{text}`"
        if "bold" in marks:
            text = f"**{text}**"
        if "italic" in marks:
            text = f"*{text}*"
        if "strikethrough" in marks:
            text = f"~~{text}~~"
        link = marks.get("link")
        if link and link.get("href"):
            text = f"[{text}]({link['href']})"
        parts.append(text)
    return "".join(parts)


def _fence(text: str, language: str | None) -> str:
    fence = "````" if "```" in text else "```"
    header = fence + (language or "")
    return f"{header}\n{text}\n{fence}"


def render_markdown(
    content: dict[str, Any] | None,
    image_paths: dict[str, str] | None = None,
) -> str:
    """Render a content object (Spec §8) to a Markdown body.

    ``image_paths`` maps attachment IDs to target-relative paths (``files/…``).
    """
    if not content:
        return ""
    if content.get("format") == "plain":
        return str(content.get("value") or "")
    if content.get("format") != "portad-richtext":
        return ""

    image_paths = image_paths or {}
    lines: list[str] = []
    ordered_run = 0

    for block in content.get("value") or []:
        block_type = block.get("type")
        if block_type == "paragraph":
            ordered_run = 0
            rendered = render_inline(block.get("spans"))
            if rendered:
                lines.append(rendered)
        elif block_type == "heading":
            ordered_run = 0
            level = int(block.get("level") or 1)
            lines.append(f"{'#' * level} {render_inline(block.get('spans'))}")
        elif block_type == "bulleted_list":
            ordered_run = 0
            lines.append(f"- {render_inline(block.get('spans'))}")
        elif block_type == "numbered_list":
            ordered_run += 1
            lines.append(f"{ordered_run}. {render_inline(block.get('spans'))}")
        elif block_type == "quote":
            ordered_run = 0
            lines.append(f"> {render_inline(block.get('spans'))}")
        elif block_type == "code":
            ordered_run = 0
            lines.append(_fence(str(block.get("text") or ""), block.get("language")))
        elif block_type == "divider":
            ordered_run = 0
            lines.append("---")
        elif block_type == "image":
            ordered_run = 0
            path = image_paths.get(str(block.get("attachment_id")))
            if path:
                label = Path(path).stem or "attachment"
                if Path(path).suffix.lower() in _IMAGE_SUFFIXES:
                    lines.append(f"![{label}]({path})")
                else:
                    lines.append(f"[{label}]({path})")
        else:
            ordered_run = 0

    return "\n\n".join(line for line in lines if line)
