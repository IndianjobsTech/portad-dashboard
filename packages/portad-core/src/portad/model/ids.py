"""PortaD identifiers: ``<type>_<26-char Crockford base32 ULID>`` (Spec §4.1)."""

from __future__ import annotations

import hashlib
import re
import secrets
import time

#: Crockford base32 — excludes I, L, O, U
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

_ULID_BODY = "[0-9A-HJKMNP-TV-Z]{26}"


def _encode(value: int, length: int) -> str:
    chars: list[str] = []
    for _ in range(length):
        chars.append(ALPHABET[value & 31])
        value >>= 5
    return "".join(reversed(chars))


def new_ulid() -> str:
    """Generate a lexicographically sortable 26-char ULID."""
    millis = int(time.time() * 1000)
    randomness = secrets.randbits(80)
    return _encode((millis << 80) | randomness, 26)


def new_id(entity_type: str) -> str:
    """Generate a spec-conformant ID for the given entity type."""
    return f"{entity_type}_{new_ulid()}"


def id_pattern(entity_type: str) -> re.Pattern[str]:
    return re.compile(rf"^{re.escape(entity_type)}_{_ULID_BODY}$")


def is_valid_id(entity_type: str, value: str) -> bool:
    return bool(id_pattern(entity_type).match(value))


def deterministic_id(entity_type: str, *key_parts: str) -> str:
    """Derive a stable, spec-format ID from source identity (Spec §4.1 SHOULD).

    Adapters use this so re-exporting unchanged objects yields the same IDs,
    which makes ``portad diff`` and idempotent imports possible.
    """
    material = "\x00".join(key_parts).encode("utf-8")
    digest = hashlib.sha256(material).digest()
    return f"{entity_type}_{_encode(int.from_bytes(digest[:16], 'big'), 26)}"
