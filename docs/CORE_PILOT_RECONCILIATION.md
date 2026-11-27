# PortaD Core — Pilot Fixtures & Reconciliation Report (Issue #9)

**Sprint Window:** Sprint 3 / Sprint 5 Pilot Readiness  
**Tracking Issue:** [IndianjobsTech/PortaD#9](https://github.com/IndianjobsTech/PortaD/issues/9)  
**Author:** `@sathwiktumma18`  
**Tooling Baseline:** `portad 0.1.0 (spec 0.1)` · Python `3.12` · `uv`

---

## 1. Purpose & Scope Boundary

This report documents the repeatable end-to-end synthetic pilot for the bounded migration path:

$$\text{Notion Source (M3)} \longrightarrow .portad \text{ Package} \longrightarrow \text{Validate \& Transform} \longrightarrow \text{Huly Workspace Output (M6)}$$

### Explicit Verification Boundary (Issue #9 Acceptance Criteria)
- **Output generated:** Local Huly YAML workspace artifacts are generated deterministically via `portad import huly <package.portad> -o <workspace>`.
- **Target import performed:** Local filesystem import generation is executed and tested; no live remote SaaS Huly API ingestion is claimed in this offline synthetic pilot.
- **Target verified:** `portad verify <package.portad> -t huly -w <workspace>` verifies generated target artifacts against `manifest.json` and `report.json` (`Verification PASSED`).

---

## 2. Synthetic Pilot Coverage (`tests/e2e/test_pilot_reconciliation.py`)

All pilot data is 100% synthetic (Spec §36 — no real customer tokens or workspace data).

| Scenario | Covered Edge Cases & Behaviors | Outcome |
|---|---|---|
| **Normal Workspace Pilot** | Nested parent/child pages, database records, select tags, relations, Unicode & emoji (`Édition日本語 🚀`), >4,400-char long text, ISO-8601 UTC timestamps, binary PDF attachment, unsupported `rollup` property & `table` block | **Passed** |
| **Repeated Clean Run** | Second independent export/validate/transform compared via `portad diff` | **Passed** |
| **Empty Workspace** | 0 pages, 0 databases, 0 users (`workspace: 1` root); validates, transforms, imports, and verifies cleanly (`objects_total: 1`, `failed: 0`) | **Passed** |
| **Interruption & Recovery** | Simulated transient HTTP `503` on first attachment download (auto-retried) + repeated `portad import huly ... --resume` | **Passed** |

---

## 3. Inventory Reconciliation Summary

| Layer | Check Performed | Result |
|---|---|---|
| **Source Export $\leftrightarrow$ Manifest** | `manifest["objects"] == export_summary["objects"]` | Exact match |
| **Manifest $\leftrightarrow$ Report Totals** | `sum(report["classes"].values()) == report["objects_total"]` | Exact match |
| **Failed Items** | `report["classes"]["failed"]` | `0` across normal, empty, and recovery runs |
| **Target Artifact Verification** | `portad verify <pkg> -t huly -w <ws>` | `Verification PASSED` |

Unsupported Notion constructs (`rollup` database property, `table` block) are surfaced transparently in transformation reports/warnings rather than silently dropped.

---

## 4. Reproducible Clean Execution Command

From the `PortaD` Core repository root:

```bash
uv run pytest tests/e2e/test_pilot_reconciliation.py -v
```
