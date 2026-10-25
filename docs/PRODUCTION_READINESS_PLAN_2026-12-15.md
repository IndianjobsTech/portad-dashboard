# PortaD Production-Readiness Plan — 15 December 2026 (IST)

**Plan window:** 25 October–15 December 2026, India Standard Time (IST, UTC+05:30)  
**Decision deadline:** 15 December 2026, 23:59 IST  
**Status:** Proposed execution plan. This is not a production certification or a promise that all SaaS providers will be supported by the deadline.  
**Primary repository:** PortaD core/CLI and migration toolkit. The dashboard is maintained separately.

## 1. Executive goal

By the deadline, aim to make a **production-readiness decision for one explicitly bounded end-to-end migration path**: initially Notion source → PortaD package → validation/transformation → Huly target import format, provided code inspection and a pilot confirm this path is implemented. Confirm whether the final Huly import is an official manual step or an automated operation, and document the boundary.

The target is not “all SaaS migrations are production-ready.” Readiness is earned per provider, direction, entity type, and capability. Every provider must declare supported, transformed, unsupported, and failed classes honestly.

On 15 December, the valid outcomes are:
1. **GO for a bounded pilot:** all mandatory gates in §10 pass for the declared scope; or
2. **LIMITED PILOT / NO-GO:** any mandatory gate fails, with evidence, owner, remediation issue, and a new decision date.

Never waive data-integrity, security, recovery, or privacy gates to meet the calendar.

## 2. Scope and non-goals

### In scope
- CLI setup, provider discovery, inspect, export, package validation, diff/report, transformation/mapping, target import-format generation, resumability where implemented, and operator-facing errors.
- A documented, tested Notion → PortaD package → Huly output pilot, only to the extent supported by the implementation and target's official import workflow.
- Neutral package format, manifests, provenance, deterministic IDs, checksums, referential integrity, attachments, mappings, compatibility classes, and migration reports.
- Credential/secret handling, safe logging, cancellation/retry semantics, recovery procedures, fixtures, CI, release process, documentation, and incident handling.
- Dashboard integration only where an API contract is verified. The dashboard must not claim a migration ran or succeeded when it only generated a preview or import package.

### Explicitly out of scope unless separately approved
- Claiming support for every SaaS provider, entity type, or source-target pair.
- Building an unverified API/orchestrator integration just to make the dashboard appear end-to-end.
- Guarantees of zero data loss, automatic rollback, exactly-once writes, or lossless conversion without implementation evidence and tests.
- Broad redesigns, unrelated dependency upgrades, or analytics collection without privacy review.
- Large migrations at arbitrary scale before a measured and documented scale envelope exists.

## 3. System boundaries

- **Core CLI/package engine:** inspect, export, validate, diff, transform, report, and generate/import target data according to implemented contracts.
- **Source adapter:** authentication/readiness, discovery, pagination, rate limits, extraction, attachments, provenance, checkpoints, and source-side warnings.
- **Neutral package/validator:** schema and version conformance, manifest counts, safe paths, checksums, referential integrity, required fields, timestamps, and malformed-input handling.
- **Mapping/transform layer:** explicit mapping, type conversion, identifier mapping, preserved/transformed/unsupported/failed outcomes, reproducible reports.
- **Target adapter/import workflow:** capability checks, deterministic output, duplicate-safe behavior where supported, output verification, and clear instructions for any official target-side import step.
- **Dashboard:** setup, compatibility, progress and reports only to the extent backed by verified core/API contracts. The dashboard is not the authority for migration success.
- **Operations:** versioning, redacted logs, metrics, support triage, release artifacts, recovery instructions, and security response.

## 4. Production migration lifecycle and acceptance requirements

Every applicable stage must be represented in the CLI, docs, reports, and tests. Mark a stage “not applicable” only with a documented reason.

### A. Pre-flight and access
- Verify provider credentials and required scopes without exposing credentials.
- Check connectivity, permissions, provider API limits, and local disk prerequisites.
- Report object counts, supported/unsupported capabilities, attachment volume when measurable, and blocking warnings.
- Fail safely when required permissions or critical preconditions are missing.

### B. Discovery and migration plan
- Enumerate selected scope and dependencies; show inclusions and exclusions.
- Declare capability per entity, field, relationship, and attachment class.
- Identify unsupported fields and potentially lossy mappings before execution.
- Provide a reviewable plan/report before any destination-changing operation.

### C. Export and package safety
- Handle pagination, throttling, transient errors, and interrupted downloads.
- Use stable source provenance and deterministic IDs where the spec requires them.
- Preserve attachments and safe original-filename metadata where supported.
- Keep manifest counts and checksums consistent; never mark an incomplete export complete.
- Prevent path traversal, unsafe archive extraction, symlink surprises, unbounded decompression, and unsafe filenames.
- Test resume/restart behavior where implemented; do not silently duplicate or omit data after restart.

### D. Validation and transformation
- Validate package structure, spec version, manifest counts, checksums, schema, required fields, and referential integrity.
- Distinguish blocking errors from warnings that require acknowledgement.
- Validate mappings before generating target output.
- Report preserved, transformed, unsupported, skipped, and failed counts with reasons and stable object references.
- Never silently drop unsupported content.

### E. Target preparation and import
- Verify target capability and required inputs before writing or generating target output.
- Where target import is an official external/manual step, document that boundary; generating files alone is not a completed migration.
- Make repeated runs safe where possible; document non-idempotent operations.
- Define behavior for timeouts after a write, duplicate submissions, partial output, and restart.
- Require explicit confirmation for destructive or irreversible operations if such operations are introduced.

### F. Verification and reconciliation
- Verify output structure and checksums where applicable.
- Compare expected and produced object counts, relationships, and attachment inventory.
- Report missing, duplicated, skipped, transformed, unsupported, and failed records separately.
- Provide record-level or sample-level verification appropriate to provider API access.
- State verification limits honestly; generated files do not prove that the target accepted or rendered them correctly.

### G. Recovery, report, and closeout
- Define retryable versus permanent errors and bounded backoff for provider calls.
- Keep checkpoints/state safe, scoped to the local user, and protected from accidental disclosure.
- Define resume behavior for each supported operation and test interruptions at meaningful boundaries.
- Produce a durable report with tool/spec/adapter versions, source/target, scope, timestamps, counts, warnings, failures, verification result, and recovery guidance—without secrets or unnecessary sensitive content.
- Document manual recovery and escalation where automated rollback is unavailable.

## 5. Workstreams and accountability

Maintainers must assign real GitHub usernames at kickoff. Roles may be combined in a small team, but security-sensitive work needs an independent review.

| Workstream | Accountable role | Required deliverables |
|---|---|---|
| Product/scope | Product owner / maintainer | Pilot scope, explicit non-goals, acceptance criteria, go/no-go decision |
| Core lifecycle | Core maintainer | Lifecycle behavior, error semantics, recovery and CLI UX |
| Adapter conformance | Adapter lead | Capability declarations, fixtures, adapter contract tests, provider limitations |
| Data integrity | Verification owner | Checksums, references, counts, reconciliation, recovery evidence |
| Security/privacy | Security reviewer | Threat model, secret/log review, dependency disposition, data-handling guidance |
| Quality/CI | QA/CI owner | Required automated checks, failure tests, reproducible test instructions |
| Dashboard/API boundary | Dashboard/API owner | Verified contract and honest UI states; no unsupported success claims |
| Docs/release | Release captain | User guide, limitations, release notes, support and rollback procedure |

## 6. Delivery schedule (all dates IST)

Each phase ends with a review and a written decision. Re-scope if team capacity cannot meet exit criteria.

### Phase 0 — Baseline and scope freeze (25–28 October)
**Goal:** know what is real before promising what is next.
- [ ] Run clean install; capture tests, lint, type-check, CLI smoke-test, and package-build baseline.
- [ ] Inventory CLI commands/adapters; classify each as implemented, partial, stubbed, or planned based on code and tests.
- [ ] Trace Notion → package → validation → transform → Huly output through the actual code path.
- [ ] Confirm whether the official Huly import is manual or automated and document PortaD's boundary.
- [ ] Record open bugs, known dependency/security findings, and unsupported data classes.
- [ ] Assign workstream owners and identify pilot operator/reviewer.
**Exit:** signed-off scope and capability inventory; no unsupported claim is treated as already delivered.

### Phase 1 — Contracts and threat model (29 October–4 November)
**Goal:** define what “correct” means.
- [ ] Review package specification against code; record conformance gaps.
- [ ] Define adapter contract tests for inspect/export/validate/import-data, progress, warnings, and failures.
- [ ] Define stable error categories and CLI exit-code behavior.
- [ ] Document idempotency, checkpoint, retry, cancellation, and partial-failure semantics for each pilot step.
- [ ] Threat-model tokens, local package contents, archive/path handling, logs, malicious inputs, permissions, and dependency/supply-chain risk.
- [ ] Define a supported pilot scale envelope (object count, attachment size/volume, runtime, disk assumptions) based on measurements, not guesses.
**Exit:** reviewed contracts, threat model, test matrix; blocking ambiguities have owners.

### Phase 2 — Integrity and failure-path hardening (5–11 November)
**Goal:** make failures visible and recovery predictable.
- [ ] Test manifest/count mismatches, checksum mismatch, malformed JSON/JSONL, missing referenced objects, and unsafe paths.
- [ ] Test large JSONL/sharded data and deterministic package output where required by the spec.
- [ ] Test provider pagination, throttling, timeouts, expired credentials, partial downloads, and interrupted export.
- [ ] Verify resume behavior does not duplicate or silently omit records; if not proven, remove the resume claim and document safe restart behavior.
- [ ] Test transformations for known fields, unknown fields, relationships, attachments, and unsupported content.
- [ ] Test target-output validation and repeated generation/import behavior.
- [ ] Review secret redaction; ensure no token or sensitive payload leaks into errors, reports, or logs.
**Exit:** critical data-integrity and credential-handling tests pass; failures are actionable.

### Phase 3 — End-to-end pilot and reconciliation (12–18 November)
**Goal:** demonstrate the declared migration path with repeatable evidence.
- [ ] Create synthetic, non-sensitive fixtures with nested objects, relationships, Unicode, long text, timestamps, attachments, unsupported fields, and edge cases.
- [ ] Run inspect → export → validate → transform → target output/import procedure → verification/report.
- [ ] Include empty workspace, normal workspace, and failure/interruption scenarios.
- [ ] Compare source inventory, package inventory, target output inventory, and report counts.
- [ ] Rehearse recovery after interruption and repeated run.
- [ ] Capture a redacted, reproducible test report with versions and environment assumptions.
- [ ] Ensure the operator can distinguish “output generated,” “target import performed,” and “target verified.”
**Exit:** pilot repeats from a clean environment; discrepancies are explained or block release.

### Phase 4 — Operational readiness and release candidate (19–25 November)
**Goal:** prepare a bounded candidate, not an “all providers” release.
- [ ] Make CI required for PRs where repository settings allow; run lint, type checks, unit/integration/E2E tests, and CLI smoke tests.
- [ ] Review flaky tests, critical-path coverage, and dependency advisories.
- [ ] Review the dependency override and document compatibility evidence, accepted risk, owner, and revisit date—or remove it safely.
- [ ] Verify install from built package and documented uv workflow on supported OSes.
- [ ] Verify structured, redacted logs and stable error/report identifiers.
- [ ] Document recovery assumptions, known limitations, supported versions, scale envelope, and support escalation.
- [ ] Prepare release notes, compatibility matrix, changelog, versioning decision, and rollback/disablement procedure.
**Exit:** reproducible build/test evidence and no unresolved release-blocking defect.

### Phase 5 — Controlled pilot / release rehearsal (26 November–2 December)
**Goal:** validate the candidate with controlled, consented, non-critical data.
- [ ] Run only with explicit operator consent and a workspace that can tolerate failure.
- [ ] Do not use real customer data in fixtures, logs, or screenshots; protect any real pilot package as sensitive.
- [ ] Record runtime, object/attachment counts, warnings, failures, resource use, and verification results.
- [ ] Exercise cancellation, credential expiry, retry, and recovery runbooks where safe.
- [ ] Triage findings by severity; fix critical/high issues before repeating the pilot.
- [ ] Collect operator feedback on setup, warnings, and report usefulness.
**Exit:** pilot findings are resolved or scope is narrowed; remaining limitations are documented.

### Phase 6 — Final hardening and go/no-go (3–9 December)
**Goal:** prove gates and make a defensible decision.
- [ ] Repeat full pilot on candidate build from a clean environment.
- [ ] Run security/dependency checks; resolve or formally accept non-blocking findings with a named owner and revisit date.
- [ ] Verify package corruption, partial failure, retry, and recovery tests.
- [ ] Review docs, examples, provider status, and all claims against observed behavior.
- [ ] Review logs/reports for accidental secrets or unnecessary sensitive data.
- [ ] Hold go/no-go review with core, adapter, QA, security, and product owners.
**Exit:** written decision, evidence links, exact scope, and named residual risks.

### Phase 7 — Contingency, docs, and final decision (10–15 December)
**Goal:** protect the deadline without bypassing gates.
- [ ] Reserve capacity for regressions found during final validation.
- [ ] Publish supported-capability matrix, setup guide, migration runbook, limitations, recovery guide, and release notes.
- [ ] Confirm issue triage, maintainer availability, and incident/security reporting path.
- [ ] Verify the release artifact and version can be reproduced.
- [ ] On 15 December, record GO for the exact declared scope or NO-GO with blockers and next decision date.
**Exit:** decision recorded by 23:59 IST on 15 December 2026.

## 7. Mandatory quality and security gates

Any failed mandatory gate means **NO-GO** for the affected scope.

### Gate 1 — Correctness and integrity
- Package validation detects checksum, schema, manifest count, and referential-integrity failures.
- Unsupported/failed objects are visible; no silent drops.
- Repeated runs and resume behavior are tested for operations that claim support.
- Reconciliation accounts for all in-scope objects or explains discrepancies.
- Corrupt or malicious package inputs fail safely.

### Gate 2 — Security and privacy
- No secrets in repository, logs, reports, fixtures, screenshots, or release artifacts.
- Credentials use documented secure configuration and are redacted in errors.
- Local packages/checkpoints are treated as potentially sensitive; permissions and retention guidance exist.
- Archive/path handling and untrusted inputs are tested.
- Dependency findings are reviewed; accepted residual risk has an owner, rationale, and revisit date.
- No unauthorized destructive remote operation is introduced.

### Gate 3 — Reliability and recovery
- Transient and permanent errors are distinguishable.
- Retry/backoff is bounded and does not blindly repeat unsafe writes.
- Interruption/restart behavior is documented and tested for supported steps.
- Partial failures never appear as full success.
- Recovery steps are executable and rehearsed.

### Gate 4 — Test and build evidence
- Clean install and package build/install succeed on documented environments.
- Lint, type checks, unit, integration, and critical end-to-end tests pass.
- CI is green for the release commit.
- No open blocker/high-severity defect affecting data integrity or credential safety remains.
- Skipped tests are explained and accepted by QA; critical-path tests cannot be waived.

### Gate 5 — User honesty and operations
- Supported provider/direction/entity/capability scope is published.
- “Preview,” “output generated,” “imported,” and “verified” are distinct states.
- Known limitations and manual steps are prominent.
- Logs/reports are diagnostic without leaking sensitive data.
- Maintainers have release, support, incident, and security-reporting paths.

## 8. Definition of Done for each migration capability

A capability is Done only when all applicable items are true:
- [ ] Adapter declares support and limits explicitly.
- [ ] Valid, empty, malformed, partial, and failure fixtures exist.
- [ ] Authentication and permission failures are handled.
- [ ] Pagination, rate limits, timeouts, and retries are handled or explicitly unsupported.
- [ ] Provenance and stable identifiers meet the package contract.
- [ ] Relationships and attachments are tested where claimed.
- [ ] Transformations and lossy behavior are reported.
- [ ] Checksum/count/reference validation is covered.
- [ ] Resume/restart semantics are tested or not advertised.
- [ ] Reconciliation/report has useful counts and failure reasons.
- [ ] User docs match implementation and include limitations.
- [ ] Independent review and CI checks pass.

## 9. Risk register

| Risk | Impact | Mitigation / trigger |
|---|---|---|
| Deadline interpreted as support for all providers | Misleading claims and unsafe migrations | Gate by provider + direction + entity class; publish only tested capabilities |
| Spec and implementation diverge | Corrupt/incompatible packages | Conformance tests and tracked gap list; version spec independently |
| Retry repeats successful remote write | Duplicate records/content | Idempotency keys or remote ID mapping where supported; test timeout-after-write |
| Resume skips or duplicates objects | Silent loss or duplication | Checkpoint invariant tests; conservative restart if correctness is unproven |
| Provider API changes or rate limits | Incomplete export | Bounded retries, throttling detection, API error recording, representative fixtures |
| Target import is manual | Dashboard overstates completion | Document boundary; separate output-generated from target-verified states |
| Sensitive packages/logs exposed | Data breach | Local-first default, restrictive permissions, redaction, retention guidance |
| Small team overload | Unfinished gates/low-quality merges | Freeze pilot scope, split tasks, reserve final contingency window |
| CI green but critical behavior untested | False confidence | Map gates to evidence; rehearse manual target-side steps |
| Security/dependency finding remains unresolved | Supply-chain risk | Review severity/reachability; named risk owner and revisit date |

## 10. Release decision record (complete on 15 December)

**Decision:** GO / LIMITED PILOT / NO-GO  
**Decision timestamp (IST):**  
**Release commit/tag:**  
**Declared supported scope (provider, direction, entity types, limits):**  
**Evidence links (CI, test report, pilot report, security review):**  
**Verification coverage and known blind spots:**  
**Open defects and accepted risks (owner + revisit date):**  
**Recovery/incident owner:**  
**Approvers:**  

A GO authorizes only the exact scope listed in this record. It does not certify every provider, entity type, arbitrary data volume, or all future versions.

## 11. Weekly operating cadence

- Monday planning: confirm sprint goal, owners, dependencies, and top risks.
- Daily async update: progress, next step, blocker, and whether a gate is at risk.
- Midweek review: inspect evidence for integrity/security work and unblock cross-repo dependencies.
- Friday demo/review: show merged behavior, test results, reports, and decisions.
- Weekly retro: choose at most two process improvements with owners.
- Every PR: link issue, identify risk level, show test evidence, and document user-visible behavior changes.

Track delivery and quality trends, not individual commit counts. Maintain one GitHub issue per deliverable with acceptance criteria and evidence links.


## 12. GitHub execution issue map

These issues were created to turn the phases above into trackable work. Maintainers should assign owners and mentors after confirming capacity.

- [Execution umbrella and release gates](https://github.com/IndianjobsTech/PortaD/issues/3)
- [Sprint 1 — Baseline audit](https://github.com/IndianjobsTech/PortaD/issues/4)
- [Sprint 1 — Adapter/package contracts and error semantics](https://github.com/IndianjobsTech/PortaD/issues/5)
- [Sprint 1 — Threat model and security review](https://github.com/IndianjobsTech/PortaD/issues/6)
- [Sprint 2 — Package integrity and malformed-input tests](https://github.com/IndianjobsTech/PortaD/issues/7)
- [Sprint 2 — Retry, throttling, interruption, and resume safety](https://github.com/IndianjobsTech/PortaD/issues/8)
- [Sprint 3 — End-to-end pilot and reconciliation](https://github.com/IndianjobsTech/PortaD/issues/9)
- [Sprint 4 — Release candidate, CI, packaging, and runbooks](https://github.com/IndianjobsTech/PortaD/issues/10)
- [Sprint 5 — Controlled pilot](https://github.com/IndianjobsTech/PortaD/issues/11)
- [Sprint 6 — Final hardening and go/no-go](https://github.com/IndianjobsTech/PortaD/issues/12)
- [Weekly review and sprint planning template issue](https://github.com/IndianjobsTech/PortaD/issues/13)

These issues are not yet assigned to people, and sprint milestones/project-board fields are not yet configured. Do not treat them as committed capacity until owners and due dates are confirmed.
