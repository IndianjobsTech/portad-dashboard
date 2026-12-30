"""Credential redaction for logs and error messages (Spec §14)."""

from __future__ import annotations

import re

REDACTED = "«REDACTED»"

_PATTERNS = [
    # bearer tokens FIRST — otherwise the key/value pattern swallows just "Bearer"
    # and leaves the token behind
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"),
    # key=value / key: value style secrets
    re.compile(
        r"(?i)\b(token|secret|password|passwd|api[_-]?key|access[_-]?key|authorization)"
        r"\s*[=:]\s*[\"']?[^\s\"',;]+"
    ),
    # provider token shapes (Notion secret_/ntn_, Trello key/token pairs are values too)
    re.compile(r"\b(?:secret|ntn)_[A-Za-z0-9]{16,}"),
]


def redact(text: str) -> str:
    """Mask anything credential-shaped before it reaches a log or terminal."""
    result = text
    for pattern in _PATTERNS:
        result = pattern.sub(lambda match: _replace(match), result)
    return result


def _replace(match: re.Match[str]) -> str:
    group = match.group(0)
    separator_index = max(group.find("="), group.find(":"))
    if separator_index != -1 and not group.lower().startswith("bearer"):
        key = group[: separator_index + 1]
        return f"{key}{REDACTED}"
    return REDACTED


def redact_mapping(data: dict[str, object]) -> dict[str, object]:
    """Redact values under credential-looking keys."""
    sensitive = re.compile(r"(?i)token|secret|password|key|authorization|credential")
    return {
        key: (REDACTED if sensitive.search(str(key)) and value is not None else value)
        for key, value in data.items()
    }
