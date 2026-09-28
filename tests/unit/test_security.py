"""Credential redaction tests (Spec §14)."""

from __future__ import annotations

from portad.security import REDACTED, redact, redact_mapping


def test_redacts_key_value_secrets() -> None:
    output = redact("NOTION token=secret_abc123def456ghi789 failed")
    assert "secret_abc123def456ghi789" not in output
    assert REDACTED in output


def test_redacts_bearer_tokens() -> None:
    output = redact("Authorization: Bearer abcdef1234567890")
    assert "abcdef1234567890" not in output
    assert REDACTED in output


def test_redacts_provider_secret_shape() -> None:
    output = redact("retrying with secret_abcdefghijklmnopqrstuvwxyz012345")
    assert "secret_abcdefghijklmnopqrstuvwxyz012345" not in output


def test_leaves_normal_text_alone() -> None:
    message = "Notion API returned 429 — attempt 3/5, backoff 8 seconds."
    assert redact(message) == message


def test_redact_mapping_masks_sensitive_keys() -> None:
    data = redact_mapping({"token": "abc", "provider": "notion"})
    assert data["token"] == REDACTED
    assert data["provider"] == "notion"
