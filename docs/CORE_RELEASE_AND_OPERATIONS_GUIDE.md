# PortaD Core Release Candidate & Operations Guide

**Sprint Milestone:** Sprint 4 — Release Candidate: CI, Packaging & Dependency Review  
**Applicable Issue:** [PortaD Core Issue #10](https://github.com/IndianjobsTech/PortaD/issues/10)  
**Package Version:** `0.1.0` (Specification `0.1`)  
**Target Window:** 19–25 November 2026 (IST)  
**Author:** Sathwik Tumma (`@sathwiktumma18`)  
**Reviewed by:** Dileep Kumar (`@Dileep3015`), IndianjobsTech (`@IndianjobsTech`)

---

## 1. Executive Summary & Release Scope

This runbook establishes operational instructions, packaging validation, quality gates, scale envelopes, and rollback procedures for the **PortaD Core Release Candidate (`v0.1.0`)**.

PortaD Core is a local-first data portability and migration engine with a dual CLI and HTTP API capability surface. For Sprint 4 and the upcoming Sprint 5 pilot (26 Nov–2 Dec 2026), the production boundary is bounded to:

$$\text{Notion Source (M3)} \longrightarrow \text{Neutral } .portad \text{ Package} \longrightarrow \text{Transform/Mapping Engine} \longrightarrow \text{Huly Target (M6)}$$

### Supported Components
- **CLI Subcommands:** `providers`, `inspect`, `export`, `validate`, `diff`, `transform`, `import`, `report`, `verify`, `migrate-manifest`.
- **Core Engine:** Neutral `.portad` package storage (ZIP archive), manifest integrity, SHA-256 checksums, schema conformance.
- **Adapters:**
  - `notion` (Source, implemented, Milestone M3)
  - `huly` (Target, implemented, Milestone M6)
  - `asana`, `clickup`, `trello` (Declared as `planned`, visible in `portad providers` but unmounted for production execution)
- **API Server:** FastAPI capabilities endpoint (`/api/v1/capabilities`) hosted on Railway.

---

## 2. Distributable Packaging & Verification

PortaD Core uses `uv` as its standard build frontend and package manager. The release candidate build is deterministic and reproducible.

### 2.1 Build Workflow
From the repository root with Python 3.12+ and `uv` installed:

```bash
# 1. Clean previous build artifacts
rm -rf dist/ build/ *.egg-info

# 2. Build distributable artifacts
uv build
```

This outputs two verifiable distribution artifacts in `dist/`:
- **Source Distribution (sdist):** `dist/portad-0.1.0.tar.gz`
- **Binary Wheel:** `dist/portad-0.1.0-py3-none-any.whl`

### 2.2 Clean Environment Install Verification
To verify that the release package can be installed and executed by operators in a clean environment without dev dependencies:

```bash
# 1. Create temporary isolated virtual environment
uv venv .test-install-env
source .test-install-env/bin/activate  # On Windows: .test-install-env\Scripts\activate

# 2. Install from the built wheel
uv pip install dist/portad-0.1.0-py3-none-any.whl

# 3. Verify CLI execution and version metadata
portad --version
# Expected output: portad 0.1.0 (spec 0.1)

# 4. Verify provider discovery
portad providers
# Expected: notion (source, implemented), huly (target, implemented)

# 5. Clean up
deactivate
rm -rf .test-install-env
```

---

## 3. Mandatory Quality Gates

Every Release Candidate must satisfy all 5 automated quality gates before release sign-off:

| Gate | Description | Command | Exit Criteria |
|---|---|---|---|
| **Gate 1: Lint & Code Style** | Ruff code style & AST linting | `uv run ruff check .` | 0 errors, 0 warnings |
| **Gate 2: Static Type Checking** | Mypy static analysis | `uv run mypy src` | 0 type errors across 45+ source files |
| **Gate 3: Test Suite** | Pytest unit, integration & resilience suite | `uv run pytest tests/` | 100% pass (182+ tests, 0 failures) |
| **Gate 4: Package Integrity** | Reproducible wheel and sdist build | `uv build` | Artifacts generated without warnings |
| **Gate 5: Secret & Credential Safety** | Safe logging audit & secret scanning | Git diff & log audit | No unredacted tokens (`secret_*`, `bearer_*`) in logs or exceptions |

---

## 4. Scale Envelope & Known Operational Limitations

The release candidate is engineered for bounded migration pilots within the following envelope:

### 4.1 Scale Limits for Sprint 5 Pilot

| Dimension | Supported Envelope | Warning Threshold | Hard Stop Condition |
|---|---|---|---|
| **Page / Database Count** | 1 to 50 items | > 50 items | > 200 items (pilot out of scope) |
| **Single Attachment Size** | $\le 50 \text{ MB}$ | $> 25 \text{ MB}$ | $> 50 \text{ MB}$ (rejected by adapter) |
| **Total Package Size** | $\le 250 \text{ MB}$ | $> 150 \text{ MB}$ | $> 500 \text{ MB}$ |
| **Notion Rate Limiting** | 3 req/sec average | Burst > 3 req/sec | Automatic 429 backoff with jitter |
| **Process Memory** | $\le 512 \text{ MB}$ RSS | $> 350 \text{ MB}$ | $> 1 \text{ GB}$ |

### 4.2 Known Limitations & Divergence Handling
1. **Formula Fields:** Exported as static computed values at export time. Live recalculation requires target-native formula re-binding.
2. **Rollups & Complex Relations:** Preserved in `manifest.json` entities; target mapping emits warnings if target provider lacks reciprocal relation fields.
3. **SSRF Guard:** Notion media downloads are restricted to approved Amazon S3 / Notion CDN hostnames. Private IP ranges (`10.0.0.0/8`, `127.0.0.0/8`, `192.168.0.0/16`) are blocked at DNS resolution.
4. **Huly Path Containment:** Attachment imports enforce strict canonical resolution inside the package directory; symlinked attachments are rejected for security.

---

## 5. End-to-End Operator Smoke Test Runbook

This sequence is designed to be executable by any operator or reviewer to validate the end-to-end migration pipeline.

```mermaid
flowchart LR
    A["1. Inspect Provider"] --> B["2. Export Package"]
    B --> C["3. Validate Package"]
    C --> D["4. Transform Data"]
    D --> E["5. Import to Target"]
    E --> F["6. Verify Migration"]
```

### Step 1: Pre-flight Readiness Check
Verify provider connection, credentials, and entity counts:
```bash
portad inspect notion --config '{"api_key": "secret_demo"}'
```
*Expected Result:* Returns JSON payload with `status: "ready"` and estimated entity counts.

### Step 2: Package Export
Export data into a signed neutral `.portad` package:
```bash
portad export notion --config '{"api_key": "secret_demo"}' --out workspace.portad
```
*Expected Result:* Creates `workspace.portad` containing `manifest.json`, `checksums.txt`, `entities/`, and `attachments/`.

### Step 3: Package Validation (Integrity Gate)
Verify package structure, schema conformance, and SHA-256 hashes:
```bash
portad validate workspace.portad
```
*Expected Result:* `[PASS] Package workspace.portad conforms to PortaD Spec 0.1.`

### Step 4: Neutral Transformation & Mapping
Apply mapping rules to convert neutral entities to target representations:
```bash
portad transform workspace.portad --target huly
```
*Expected Result:* Emits `report.json` and `mappings.json` showing preserved, transformed, and unsupported entity percentages.

### Step 5: Target Import
Import the transformed package into Huly format:
```bash
portad import huly workspace.portad --dest ./huly-workspace/
```
*Expected Result:* Generates valid Huly workspace artifacts and attachment binaries.

### Step 6: Target Artifact Verification (Level 5)
Verify that the output workspace matches the source manifest checksums:
```bash
portad verify ./huly-workspace/ --manifest workspace.portad
```
*Expected Result:* `[PASS] All entities and attachments accounted for with 0 referential integrity violations.`

---

## 6. Diagnostic Logging, Redaction & Machine Codes

PortaD Core implements structured logging with strict credential redaction to ensure that log files can be safely shared for debugging without leaking user data.

### 6.1 Redaction Guarantee
- Header values containing `Bearer`, `secret_`, or `Token` are masked as `[REDACTED]`.
- Local filesystem paths outside the current package directory are stripped or relativized.
- Database connection strings with inline passwords are scrubbed.

### 6.2 Standard Machine-Parseable Error Codes

| Error Code | HTTP Status | Cause | Operator Recovery Action |
|---|---|---|---|
| `PORTAD_AUTH_EXPIRED` | 401 | API token invalid or revoked | Re-authenticate source provider via dashboard or CLI |
| `PORTAD_RATE_LIMITED` | 429 | Source provider rate limit hit | Automatic backoff; wait retry-after seconds |
| `PORTAD_INTEGRITY_FAIL` | 422 | Checksum mismatch in package | Re-run export; inspect `checksums.txt` |
| `PORTAD_PATH_TRAVERSAL` | 403 | Attachment filename escaped root | Malicious or corrupt package; reject import |
| `PORTAD_SCHEMA_MISMATCH`| 400 | Package spec version unsupported | Run `portad migrate-manifest` or update Core |

---

## 7. Emergency Rollback & Disablement Procedures

If a regression or data anomaly is identified during pilot execution:

### 7.1 Backend API Rollback (Railway)
1. **Access Railway Dashboard:** Navigate to the PortaD Core project (`https://railway.com/project/...`).
2. **Trigger Instant Rollback:** Under **Deployments**, locate the last healthy deployment hash and click **Rollback**.
3. **Verify Health:** Send health probe:
   ```bash
   curl -s -o /dev/null -w "%{http_code}" https://api.portad.vishmuka.in/api/v1/capabilities
   # Expected: 200 OK
   ```

### 7.2 CLI & Local Execution Rollback
1. **Clean Partial Output:** If a migration process was aborted mid-stream, remove incomplete workspaces atomically:
   ```bash
   rm -rf ./huly-workspace/*.tmp *.portad.part
   ```
2. **Revert Installed Package:** If an upgraded wheel introduced regressions, pin to the previously verified release:
   ```bash
   uv pip install dist/portad-0.0.9-py3-none-any.whl --reinstall
   ```

### 7.3 Adapter Kill-Switch
If a third-party API begins failing or corrupting data, operators can disable an adapter instantly via environment variable:
```bash
export PORTAD_DISABLED_ADAPTERS="notion"
portad providers
# notion will report Status: disabled
```

---

## 8. Support Escalation Matrix

| Role | Responsibility | Point of Contact | Escalation SLA |
|---|---|---|---|
| **Release Maintainer** | Final go/no-go decision, deployment authorization | `@IndianjobsTech` | < 1 hour (Critical) |
| **Delivery Lead & Core Reviewer** | Security oversight, adapter resilience | `@Dileep3015` | < 2 hours (High) |
| **Dashboard & Packaging Lead** | Packaging, CLI runbooks, contract alignment | `@sathwiktumma18` | < 2 hours (High) |
| **Pilot Operators** | Execution of bounded migration test cases | Assigned per pilot | < 4 hours |
