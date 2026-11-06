# PortaD Core: Baseline Audit & Technical Assessment
**Target Milestone:** Sprint 1 Baseline Evidence (Issue #4)  
**Date:** 05 November 2026 (Updated with Review Clarifications: 06 November 2026)  
**Auditor:** @sathwiktumma18  
**Repository:** `IndianjobsTech/PortaD` (Private Core Monorepo)  
**Audited Commit SHA:** `1a6b1c9` (`Add API endpoint for adapter capabilities (#16)`)

---

## 1. Executive Summary

This document fulfills the acceptance criteria for **Issue #4: "[Sprint 1] Audit CLI, adapters, package format, and current test baseline"**. It establishes an empirical baseline of the PortaD core CLI, adapter implementations, neutral data model, and end-to-end migration pipeline prior to expanding behavior for the December 2026 pilot scope.

All assertions in this document are backed by executed command outputs, code inspection, and test results.

---

## 2. Environment & Clean Installation Verification

### Environment Inventory
- **Operating System:** Windows 11 (AMD64)
- **Python Version:** 3.14.0 (CPython)
- **Package & Virtualenv Manager:** `uv 0.11.19`
- **Dependency Lockfile:** Committed `uv.lock` (strictly enforced, zero unpinned packages)
- **Playwright Package Version:** `playwright==1.48.0`
- **Playwright Browser Binaries:** Chromium Headless Shell 153.0.8010.12 (Playwright v1243)

### Installation & Quality Gate Results
The baseline was validated locally in a completely clean `.venv` environment initialized from `uv.lock`. Remote continuous integration was verified against the latest upstream GitHub Actions run.

| Check / Command | Environment | Outcome | Details / Metrics | Evidence Reference |
| :--- | :--- | :--- | :--- | :--- |
| `uv sync` | Local (Clean) | **PASSED** | Resolved 45 packages from `uv.lock` in 19ms; `.venv` populated cleanly. | Local execution log |
| `uv run ruff check .` | Local | **PASSED** | 0 errors, 0 warnings across all source trees and tests. | Local execution log |
| `uv run mypy src/portad` | Local | **PASSED** | Static type check passed across 45 source files. | Local execution log |
| `uv run pytest -v` | Local | **PASSED** | **182 / 182 tests passed** (unit + Playwright Chromium E2E) in 15.98s. | Local execution log |
| `uv run portad --version`| Local | **PASSED** | `portad 0.1.0 (spec 0.1)` | Local execution log |
| GitHub Actions CI | Remote | **PASSED** | `uv sync`, Ruff, mypy, Playwright install, pytest suite completed in 1m 9s. | CI Run `#41679981539` (commit `1a6b1c9`) |

---

## 3. Provider & Adapter Implementation Inventory

Inspecting the adapter registry (`portad.adapters.REGISTRY`) and CLI command `portad providers` confirms the following implementation status:

| Provider | Direction | Registry Status | Milestone | Code Evidence & Implementation Location |
| :--- | :--- | :--- | :--- | :--- |
| **`notion`** | Source | **`implemented`** | M3 | `src/portad/adapters/notion/` (REST client, block extraction, rate-limit retry, pagination, attachment streaming). |
| **`huly`** | Target | **`implemented`** | M6 | `src/portad/adapters/huly/` (UIF document & issue mapping, space YAML generation, attachment asset writer). |
| **`fixtures`** | Source | **`implemented`** | M8 | Synthetic sandbox fixtures (`SyntheticWorkspace` in `tests/unit/test_sdk_fixtures.py`) for zero-credential deterministic testing. |
| **`trello`** | Source | **`planned`** | v0.3 | Stubbed in `REGISTRY`; returns exit code 2 when invoked. |
| **`clickup`** | Source | **`planned`** | v0.4 | Stubbed in `REGISTRY`; returns exit code 2 when invoked. |
| **`asana`** | Source | **`planned`** | v0.4 | Stubbed in `REGISTRY`; returns exit code 2 when invoked. |

---

## 4. End-to-End Pipeline Trace & Evidence

We traced and executed the proposed migration path (`Source → .portad package → Validation → Transform → Huly UIF → Verification`) through live CLI execution:

```
┌──────────────────┐
│  Source Extract  │  portad export notion -o workspace.portad (or synthetic fixtures)
└────────┬─────────┘
         ▼
┌──────────────────┐
│ Package Validate │  portad validate workspace.portad (Levels 1–3: structural, referential, integrity)
└────────┬─────────┘
         ▼
┌──────────────────┐
│ Transform Mappings│ portad transform workspace.portad --target huly (Generates mappings.json + report.json)
└────────┬─────────┘
         ▼
┌──────────────────┐
│   Target Import  │  portad import huly workspace.portad -o huly_workspace/ (Generates Huly UIF files)
└────────┬─────────┘
         ▼
┌──────────────────┐
│ Artifact Verify  │  portad verify workspace.portad --target huly --workspace huly_workspace/ (Level 5)
└──────────────────┘
```

### Execution Log Evidence (Synthetic Fixture Run)
> **Note on Execution Scope:** The trace below was executed using **`fixtures.portad`** (the synthetic workspace fixture). This verifies the internal engine, schema parser, transformation rules, and asset generators without external network dependencies.
> 
> **Real Notion Path Status:** Adapter logic (`src/portad/adapters/notion/`) is unit-tested and implemented. However, end-to-end execution against a **real, live Notion workspace** requires production Notion API tokens/OAuth credentials and is scheduled for the live pilot phase in Sprint 3 / Sprint 5.

1. **`portad validate`:**
   ```text
   PortaD validate -> fixtures.portad
     OK   manifest.json present and valid
     OK   spec version 0.1 supported
     OK   entity files parsed (11 entities)
     OK   manifest object counts match files
     OK   9 references resolved
     OK   checksums verified (3 files)
   Levels run: structural, referential, integrity
   Validation PASSED
   ```
2. **`portad transform`:**
   ```text
   PortaD transform fixture -> huly
   Objects: preserved 5 | transformed 4 | unsupported 2 | failed 0
     WARN user carried as a name reference; accounts are not created
     WARN Huly unified format has no labels
     WARN label relations are not representable in Huly
     WARN copied into the space files/ folder and referenced from content
   Wrote mappings.json + report.json
   ```
3. **`portad import`:**
   ```text
   PortaD import huly <- fixtures.portad
     spaces: 2/2
     files: 1/1
     issues: 2/2
     documents: 1/1
   Workspace written: huly_workspace (8 files, 1 project(s))
   Next: run Huly's official import tool against this directory (docs.huly.io -> Import Tool).
   ```
4. **`portad verify`:**
   ```text
   PortaD verify huly <- fixtures.portad
     OK   7/7 expected artifacts present
     OK   6 titles match the package
     OK   1 attachment checksums verified
   Artifacts: 7/7 present
   Verification PASSED
   ```

---

## 5. Huly Import & Verification Boundary

- **Artifact Verification Boundary (7/7 Artifacts):**
  - The `portad verify` pass confirming **7/7 artifacts** refers strictly to the **filesystem artifacts generated in the Huly Unified Import Format (UIF) bundle directory**:
    - Space definition (`space.yaml`).
    - Project document files with YAML frontmatter.
    - Issue markdown records with status and dates.
    - Exported attachment files in `files/` with matching SHA-256 checksums.
  - **It does NOT indicate ingestion into a live running Huly database instance.**
- **Manual vs Automated Boundary:**
  - PortaD's automated responsibility ends with emitting and verifying the compliant UIF package.
  - Feeding this bundle into a running Huly instance is an administrative operation performed via Huly's official Import Tool (`docs.huly.io -> Import Tool`).

---

## 6. Known Unsupported Entities, Gaps & Pilot Limitations

### A. Format & Schema Limitations
1. **Labels & Tag Relations:** Huly's Unified Import Format does not support generic entity labels or label-relation graphs. These are classified as `UNSUPPORTED` in `report.json` and dropped with warning logs.
2. **User Accounts:** Users are carried as name and reference strings; PortaD does not provision new user accounts or invite team members on target platforms.
3. **Rich Callout Blocks:** Complex Notion-specific block layouts are transformed into standard blockquotes or plain markdown paragraphs (`TRANSFORMED` class).
4. **Planned Providers:** Trello, ClickUp, and Asana exist only as roadmap stubs in `AdapterInfo` and return exit code 2 if invoked.

### B. Pilot Readiness vs Synthetic Testing Boundary
- **Verified in Baseline (Sprint 1):**
  - Fully verified synthetic migration pipeline (export from fixtures, multi-level validation, transformation, UIF emission, and bundle checksum verification).
  - CLI commands, error exits, deterministic ID generation, and Playwright Chromium test suites.
- **Pending Live Validation (Sprint 3–5 Pilot Scope):**
  - Live Notion REST API rate-limit backoff under large workspaces (>500 pages).
  - OAuth token expiration and pagination handling with live external network delays.
  - Ingestion of the generated UIF bundle into a production or self-hosted Huly instance and user acceptance reconciliation.

---

## 7. Baseline Health Sign-Off

- **Code Quality:** 0 Ruff errors, 0 mypy type errors across all 45 source files.
- **Test Suite:** **182 / 182 tests passing** (unit, contract, diff, and Playwright E2E).
- **Core Stability:** Verified deterministic ID generation, SHA-256 checksumming, and level 1–5 validation pipelines.
- **Lockfile & Toolchain:** Clean `uv.lock` resolution with Python 3.14 and Playwright 1.48.0.
- **Exit Status:** Baseline requirements for **Sprint 1 (Issue #4)** are fully satisfied with verifiable evidence and explicit operational boundaries.
