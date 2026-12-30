# Core Log-Redaction & Dependency Audit

**Date:** 2026-12-01  
**Scope:** `IndianjobsTech/PortaD` (`src/portad/**`, `uv.lock`)

## 1. Dependency Vulnerability Audit (`pip-audit`)

- **Initial scan** (`uvx pip-audit -r portad-reqs.txt`):
  - Flagged `certifi==2026.7.22` (`PYSEC-2026-4320`, fix version `2026.10.18`).
- **Remediation:**
  - Upgraded `certifi` in `uv.lock` via `uv lock --upgrade-package certifi` and synced the environment with `uv sync`.
- **Verification:**
  - Re-ran `uvx pip-audit` against the updated exported requirements: **No known vulnerabilities found** (only local package `portad 0.1.0` skipped as expected).

## 2. Log & Error Redaction Hardening

- **Notion `ntn_` token pattern (`src/portad/security/__init__.py`):**
  - Extended `_PATTERNS` from `\bsecret_[A-Za-z0-9]{16,}` to `\b(?:secret|ntn)_[A-Za-z0-9]{16,}` so modern Notion integration tokens (`ntn_...`) are masked alongside legacy `secret_...` tokens.
- **CLI error output (`src/portad/cli/main.py`):**
  - Imported `redact` from `portad.security` and wrapped `{exc}` in `redact(str(exc))` on CLI `ERROR` console outputs (`inspect`, `export`, and `import` error handlers) so exception strings containing bearer tokens or credentials are never printed unredacted.
- **Regression tests (`tests/unit/test_security.py`):**
  - Added `test_redacts_notion_ntn_token_shape` and `test_cli_error_output_redacts_tokens`.
