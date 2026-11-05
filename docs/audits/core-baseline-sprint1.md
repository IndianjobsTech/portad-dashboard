# PortaD Core: Baseline Audit & Technical Assessment
**Target Milestone:** Sprint 1 Baseline Evidence (Issue #4)  
**Date:** 05 November 2026  
**Auditor:** @sathwiktumma18  
**Repository:** `IndianjobsTech/PortaD` (Private Core Monorepo)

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
- **Playwright Chromium:** Headless Shell 153.0.8010.12 (Playwright v1243)

### Installation & Quality Gate Results
| Command | Outcome | Details / Metrics |
| :--- | :--- | :--- |
| `uv sync` | **PASSED** | Resolved 45 packages in 19ms; virtualenv `.venv` created and populated cleanly. |
| `uv run ruff check .` | **PASSED** | 0 errors across all source trees and tests. |
| `uv run mypy src/portad` | **PASSED** | Static type check passed across 45 source files. |
| `uv run pytest -v` | **PASSED** | **182 / 182 tests passed** (unit + Playwright E2E browser tests) in 15.98s. |
| `uv run portad --version`| **PASSED** | `portad 0.1.0 (spec 0.1)` |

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
│  Source Extract  │  portad export notion -o workspace.portad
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

### Execution Log Evidence (Synthetic Test Run)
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

## 5. Huly Import Boundary: Manual vs Automated

- **Current Implementation Boundary:**
  - PortaD's `portad import huly` generates a standard **Huly Unified Import Format (UIF)** directory on local disk containing:
    - Space configurations (`space.yaml`).
    - Project documents and issues formatted as markdown with YAML frontmatter.
    - Attachments organized under `files/` with intact SHA-256 integrity.
  - **The final ingestion step into a running Huly instance is manual**: An administrator feeds this exported directory into Huly's official Import Tool (`docs.huly.io -> Import Tool`).
  - **Conclusion:** PortaD does not directly call Huly's internal database or REST APIs; it produces a verified, compliant import bundle.

---

## 6. Known Unsupported Entities, Gaps & Limitations

Based on `portad.mapping.engine` and test traces:
1. **Labels & Tag Relations:** Huly's Unified Import Format does not support generic entity labels or label-relation graphs. These are classified as `UNSUPPORTED` in `report.json` and dropped with warning logs.
2. **User Accounts:** Users are carried as name and reference strings; PortaD does not provision new user accounts or invite team members on target platforms.
3. **Rich Callout Blocks:** Complex Notion-specific block layouts are transformed into standard blockquotes or plain markdown paragraphs (`TRANSFORMED` class).
4. **Planned Providers:** Trello, ClickUp, and Asana exist only as roadmap stubs in `AdapterInfo` and cannot be run.

---

## 7. Baseline Health Sign-Off

- **Code Quality:** 0 Ruff errors, 0 mypy type errors.
- **Test Suite:** 182 / 182 tests passing (unit, contract, diff, and Playwright E2E).
- **Core Stability:** Verified deterministic ID generation, SHA-256 checksumming, and level 1–5 validation pipelines.
- **Exit Status:** Baseline requirements for **Sprint 1 (Issue #4)** are fully satisfied with verifiable evidence.
