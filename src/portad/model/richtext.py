"""Portable rich text (Spec §8) — ``portad-richtext`` and ``plain`` formats."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field


class Mark(BaseModel):
    type: Literal["bold", "italic", "strikethrough", "code", "link"]
    href: str | None = None


class Span(BaseModel):
    text: str
    marks: list[Mark] = Field(default_factory=list)


class Paragraph(BaseModel):
    type: Literal["paragraph"] = "paragraph"
    spans: list[Span] = Field(default_factory=list)


class Heading(BaseModel):
    type: Literal["heading"] = "heading"
    level: int = Field(ge=1, le=6)
    spans: list[Span] = Field(default_factory=list)


class BulletedList(BaseModel):
    type: Literal["bulleted_list"] = "bulleted_list"
    spans: list[Span] = Field(default_factory=list)


class NumberedList(BaseModel):
    type: Literal["numbered_list"] = "numbered_list"
    spans: list[Span] = Field(default_factory=list)


class Quote(BaseModel):
    type: Literal["quote"] = "quote"
    spans: list[Span] = Field(default_factory=list)


class Code(BaseModel):
    type: Literal["code"] = "code"
    text: str
    language: str | None = None


class Divider(BaseModel):
    type: Literal["divider"] = "divider"


class Image(BaseModel):
    type: Literal["image"] = "image"
    attachment_id: str  # MUST reference an attachment in the package (Spec §8)


Block = Annotated[
    Paragraph | Heading | BulletedList | NumberedList | Quote | Code | Divider | Image,
    Field(discriminator="type"),
]


class RichText(BaseModel):
    format: Literal["portad-richtext"] = "portad-richtext"
    value: list[Block] = Field(default_factory=list)


class PlainText(BaseModel):
    format: Literal["plain"] = "plain"
    value: str = ""


PortableContent = Annotated[RichText | PlainText, Field(discriminator="format")]
