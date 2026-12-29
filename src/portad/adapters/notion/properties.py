"""Notion property conversion: schema fields, values, tags, relations (Spec §10)."""

from __future__ import annotations

import re
from typing import Any

#: Notion property type → PortaD field_type (Spec §10 vocabulary).
FIELD_BY_TYPE = {
    "title": "text",
    "rich_text": "text",
    "number": "number",
    "select": "select",
    "status": "select",
    "multi_select": "multi_select",
    "checkbox": "checkbox",
    "url": "url",
    "email": "email",
    "phone_number": "text",
    "date": "date",
    "people": "person",
    "relation": "relation",
    "formula": "formula",
    "created_time": "text",
    "last_edited_time": "text",
    "created_by": "person",
    "last_edited_by": "person",
    "unique_id": "text",
}

#: Types the v0.1 model cannot represent (reported, never silently dropped).
UNSUPPORTED_PROPERTY_TYPES = {"rollup", "button"}

#: Handled outside custom_fields (files → attachments, relations → relations).
NON_FIELD_TYPES = {"files", "relation"}


def slug(value: str) -> str:
    """Property name → a safe ``custom:`` relation type suffix (Spec §6.1)."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return f"custom:{cleaned or 'property'}"


def plain_text(items: list[dict[str, Any]] | None) -> str:
    return "".join(item.get("plain_text", "") for item in items or [])


def title_from_properties(properties: dict[str, Any]) -> str:
    for definition in properties.values():
        if (definition or {}).get("type") == "title":
            return plain_text(definition.get("title"))
    return ""


def schema_field(definition: dict[str, Any]) -> tuple[str, list[dict[str, Any]]] | None:
    """Map a schema property definition → ``(field_type, options)`` or ``None``.

    ``options`` entries look like ``{"name": ..., "color": ...}``.
    """
    prop_type = definition.get("type") or ""
    if prop_type in UNSUPPORTED_PROPERTY_TYPES:
        return None
    field_type = FIELD_BY_TYPE.get(prop_type)
    if field_type is None:
        return None
    options: list[dict[str, Any]] = []
    container = definition.get(prop_type) or {}
    for option in container.get("options") or []:
        options.append({"name": option.get("name", ""), "color": option.get("color")})
    return field_type, options


def _tag_key(database_uuid: str | None, prop_key: str, name: str) -> tuple[str, str, str]:
    return (database_uuid or "", prop_key, name)


def record_property(
    prop_key: str,
    prop: dict[str, Any],
    *,
    record_uuid: str,
    database_uuid: str | None,
    id_map: dict[str, str],
    tag_ids: dict[tuple[str, str, str], str],
) -> dict[str, Any]:
    """Convert one record property.

    Returns::

        {"field": {...} | None,
         "relations": [{"to", "type", "source_key"}],
         "tags": [tag_id],
         "attachments": [{"name", "url", "source_key"}],
         "unsupported": bool}
    """
    result: dict[str, Any] = {
        "field": None,
        "relations": [],
        "tags": [],
        "attachments": [],
        "unsupported": False,
    }
    prop_type = prop.get("type") or ""
    value: Any = None

    if prop_type in UNSUPPORTED_PROPERTY_TYPES:
        result["unsupported"] = True
        return result

    if prop_type in ("title", "rich_text"):
        value = plain_text(prop.get(prop_type))
    elif prop_type == "number":
        value = prop.get("number")
    elif prop_type in ("select", "status"):
        option = prop.get(prop_type) or {}
        name = option.get("name")
        value = name
        if name:
            tag = tag_ids.get(_tag_key(database_uuid, prop_key, name))
            if tag:
                result["tags"].append(tag)
    elif prop_type == "multi_select":
        names = [item.get("name", "") for item in prop.get("multi_select") or []]
        value = names
        for name in names:
            tag = tag_ids.get(_tag_key(database_uuid, prop_key, name))
            if tag:
                result["tags"].append(tag)
    elif prop_type == "checkbox":
        value = prop.get("checkbox")
    elif prop_type in ("url", "email", "phone_number", "created_time", "last_edited_time"):
        value = prop.get(prop_type)
    elif prop_type == "date":
        value = prop.get("date")
    elif prop_type == "formula":
        value = (prop.get("formula") or {}).get("result")
        if isinstance(value, (dict, list)):
            value = str(value)
    elif prop_type == "unique_id":
        ident = prop.get("unique_id") or {}
        value = f"{ident.get('prefix', '')}{ident.get('number', '')}" or None
    elif prop_type in ("people", "created_by", "last_edited_by"):
        if prop_type == "people":
            for person in prop.get("people") or []:
                target = id_map.get(person.get("id", ""))
                if target:
                    result["relations"].append(
                        {
                            "to": target,
                            "type": slug(prop_key),
                            "source_key": f"{record_uuid}:{prop_key}:{person.get('id', '')}",
                        }
                    )
            return result
        user = prop.get(prop_type) or {}
        value = id_map.get(user.get("id", "")) or user.get("name")
    elif prop_type == "relation":
        for item in prop.get("relation") or []:
            target = id_map.get(item.get("id", ""))
            if target:
                result["relations"].append(
                    {
                        "to": target,
                        "type": slug(prop_key),
                        "source_key": f"{record_uuid}:{prop_key}:{item.get('id', '')}",
                    }
                )
        return result
    elif prop_type == "files":
        for index, item in enumerate(prop.get("files") or []):
            source = item.get("file") or item.get("external") or {}
            url = source.get("url") or ""
            if url:
                result["attachments"].append(
                    {
                        "name": item.get("name") or f"file-{index}",
                        "url": url,
                        "source_id": record_uuid,
                        "source_key": f"{record_uuid}:{prop_key}:{index}",
                        "source_reference": url,
                    }
                )
        return result
    else:
        result["unsupported"] = True
        return result

    result["field"] = {
        "name": prop_key,
        "type": FIELD_BY_TYPE.get(prop_type, "text"),
        "value": value,
    }
    return result
