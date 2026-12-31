"""Notion block → portad-richtext mapping tests (Spec §8)."""

from __future__ import annotations

from portad.adapters.notion.blocks import convert_block, extension_for, guess_mime, spans


def _block(kind: str, data: dict) -> dict:
    return {"id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb99", "type": kind, kind: data}


def test_spans_bold_and_link() -> None:
    result = spans(
        [
            {
                "plain_text": "hi",
                "annotations": {"bold": True},
                "href": None,
                "text": {"link": None},
            },
            {"plain_text": "there", "annotations": {}, "href": "https://x.test", "text": {}},
        ]
    )
    assert result[0]["marks"] == [{"type": "bold"}]
    assert result[1]["marks"] == [{"type": "link", "href": "https://x.test"}]


def test_paragraph_conversion() -> None:
    value, descriptor, unsupported = convert_block(
        _block("paragraph", {"rich_text": [{"plain_text": "hello", "annotations": {}}]})
    )
    assert value == {"type": "paragraph", "spans": [{"text": "hello", "marks": []}]}
    assert descriptor is None and unsupported is None


def test_heading_levels() -> None:
    for level in (1, 2, 3):
        value, _, unsupported = convert_block(
            _block(f"heading_{level}", {"rich_text": [{"plain_text": "T", "annotations": {}}]})
        )
        assert value["type"] == "heading" and value["level"] == level
        assert unsupported is None


def test_to_do_prefix() -> None:
    value, _, _ = convert_block(
        _block("to_do", {"checked": True, "rich_text": [{"plain_text": "done", "annotations": {}}]})
    )
    assert value["spans"][0]["text"] == "[x] done"


def test_code_block() -> None:
    value, _, _ = convert_block(
        _block("code", {"language": "python", "rich_text": [{"plain_text": "print(1)"}]})
    )
    assert value == {"type": "code", "text": "print(1)", "language": "python"}


def test_image_yields_attachment_descriptor() -> None:
    value, descriptor, unsupported = convert_block(
        _block(
            "image",
            {
                "type": "file",
                "file": {"url": "https://prod-files-secure.s3.us-west-2.amazonaws.com/x.pdf"},
                "caption": [{"plain_text": "X"}],
            },
        )
    )
    assert value["type"] == "image"
    assert value["attachment_id"].startswith("attachment_")
    assert descriptor is not None
    assert descriptor["mime_type"] == "application/pdf"
    assert descriptor["filename"] == "X"
    assert descriptor["source_id"] == "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbb99"
    assert descriptor["source_reference"] == "https://prod-files-secure.s3.us-west-2.amazonaws.com/x.pdf"
    assert unsupported is None


def test_child_page_becomes_link() -> None:
    block = {
        "id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa03",
        "type": "child_page",
        "child_page": {"title": "Milestones"},
    }
    value, descriptor, unsupported = convert_block(block)
    assert value["spans"][0]["text"] == "Milestones"
    expected_href = "https://www.notion.so/" + block["id"].replace("-", "")
    assert value["spans"][0]["marks"][0]["href"] == expected_href
    assert descriptor is None and unsupported is None


def test_unsupported_block_reported_not_dropped_silently() -> None:
    value, descriptor, unsupported = convert_block(_block("table", {"has_column_header": True}))
    assert value is None and descriptor is None
    assert unsupported == "table"


def test_video_is_unsupported_in_v01() -> None:
    _, _, unsupported = convert_block(
        _block("video", {"type": "external", "external": {"url": "https://x.test/v.mp4"}})
    )
    assert unsupported == "video"


def test_mime_and_extension_helpers() -> None:
    assert guess_mime("https://x.test/a/b.PNG?sig=1") == "image/png"
    assert guess_mime("https://x.test/unknown") == "application/octet-stream"
    assert extension_for("application/pdf") == ".pdf"
    assert extension_for("application/octet-stream") == ""
