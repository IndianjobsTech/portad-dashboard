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


def test_redacts_notion_ntn_token_shape() -> None:
    token = "ntn_1234567890abcdefGHIJKL"
    output = redact(f"auth failed for {token}")
    assert token not in output
    assert "«REDACTED»" in output


def test_cli_error_output_redacts_tokens(monkeypatch: object) -> None:
    from typer.testing import CliRunner

    from portad.adapters.notion import NotionError
    from portad.cli.main import app

    class _FakeAdapter:
        def inspect(self, _cfg: dict[str, object]) -> dict[str, object]:
            raise NotionError("failed with ntn_1234567890abcdefGHIJKL", code="auth_error")

    monkeypatch.setattr(  # type: ignore[attr-defined]
        "portad.cli.main._adapter_or_exit", lambda *_a, **_kw: _FakeAdapter()
    )
    result = CliRunner().invoke(app, ["inspect", "notion"])
    assert result.exit_code == 1
    assert "ntn_1234567890abcdefGHIJKL" not in result.output
    assert "«REDACTED»" in result.output


def test_leaves_normal_text_alone() -> None:
    message = "Notion API returned 429 — attempt 3/5, backoff 8 seconds."
    assert redact(message) == message


def test_redact_mapping_masks_sensitive_keys() -> None:
    data = redact_mapping({"token": "abc", "provider": "notion"})
    assert data["token"] == REDACTED
    assert data["provider"] == "notion"
