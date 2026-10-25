# PortaD Organization-Level Operating Model

**Status:** Proposed for maintainer approval  
**Applies to:** `IndianjobsTech/PortaD` (core/CLI and migration engine) and `IndianjobsTech/portad-dashboard` (web dashboard)  
**Delivery target:** 15 December 2026, 23:59 IST  
**Rule:** A plan, issue, green build, or demo is not by itself evidence of production readiness.

## 1. Governance and decision rights

| Role | Accountabilities | Decision rights |
|---|---|---|
| Product owner (maintainer-designated) | Scope, user outcomes, priorities, acceptance criteria | Approves scope and product acceptance |
| Technical lead / release captain | Architecture, sequencing, release checklist, go/no-go evidence | Recommends release; blocks unsafe releases |
| Security & privacy owner | Threat model, secrets, data handling, vulnerability response | Can block release for unresolved critical/high risk |
| Quality owner | Test strategy, CI evidence, regression triage | Can block release if critical integrity tests fail |
| Feature owner | One named owner per issue/PR, progress, demo, handover | Delivers agreed acceptance criteria |
| Mentor/reviewer | Coaching, review quality, safe task decomposition | Approves changes within assigned review scope |
| Contributor | Implementation, tests, docs, status updates | Does not self-approve protected changes |

Maintainers must assign actual people to roles before the controlled pilot. Do not infer role assignments from GitHub usernames or leave release-critical ownership implicit. One person may hold multiple roles in a small team, but security-sensitive changes require an independent reviewer where practical.

## 2. Source of truth

- **GitHub Issues:** work items, acceptance criteria, owner, priority, dependencies, evidence.
- **GitHub Project:** cross-repository workflow and delivery view; one item per issue/PR, not duplicate manually maintained tasks.
- **Milestones:** dated sprint/release goals, not generic buckets.
- **Pull requests:** change rationale, risk, tests, rollout/rollback notes.
- **Repository docs:** durable decisions, runbooks, architecture and product contracts.
- **Discussions:** open-ended design questions and community conversation; convert agreed actions into issues.
- **Release record:** signed-off evidence and decision, linked to the exact tag/commit.

If a decision changes scope, architecture, security posture, data format, or release acceptance, record it in an issue and (when durable) an ADR.

## 3. Workflow states

Use these project statuses consistently across both repositories:

1. **Inbox** — untriaged; no commitment.
2. **Backlog** — understood, not scheduled.
3. **Ready** — meets Definition of Ready and has an owner.
4. **In progress** — active work; WIP limits apply.
5. **In review** — PR open and checks running.
6. **Blocked** — blocker, owner, and next action are documented.
7. **Done** — acceptance criteria verified, CI green, docs updated, merged, and evidence linked.

Only Ready work may enter a sprint. Blocked work must not silently remain In progress. Close an issue only after the acceptance criteria are evidenced.

## 4. Definition of Ready

An issue is Ready only when it has:
- A clear user/problem statement and expected outcome.
- Acceptance criteria that can be observed or tested.
- Priority, size estimate (S/M/L), component and risk labels.
- One accountable owner and a reviewer/mentor for a fresher.
- Dependencies and affected repository/API/data contracts identified.
- A test/verification plan and documentation impact.
- A bounded scope that can usually finish within a sprint; split larger work.

## 5. Definition of Done

- All acceptance criteria pass with evidence linked in the issue/PR.
- Tests added/updated; relevant unit, integration, contract, and regression tests pass.
- No secrets, personal data, or real customer export fixtures are committed.
- Errors are actionable and do not leak credentials or sensitive payloads.
- Data integrity, idempotency, rollback/recovery, and compatibility are addressed where relevant.
- User-facing docs, examples, migration notes, and runbooks are updated.
- CI passes; at least one qualified reviewer approves; required security review is complete.
- The change is merged through the agreed protected-branch process.
- Follow-up work is recorded as a separate issue rather than hidden in comments.

## 6. Sprint and meeting cadence (IST)

Use two-week sprints, with dates and owners recorded in GitHub milestones. Keep the final 10 days before the 15 Dec decision for stabilization and evidence, not feature expansion.

- **Monday, 10:00 IST — planning (45 min):** review capacity, dependencies, sprint goal and owner.
- **Daily async by 11:00 IST:** yesterday, today, blocker; no status-only meetings required.
- **Wednesday, 16:00 IST — engineering/architecture clinic (30 min):** contracts, design decisions, fresher questions.
- **Friday, 16:00 IST — demo + review (30 min):** demonstrate accepted outcomes; capture defects and decisions.
- **Friday, 16:30 IST — risk/quality review (20 min):** test trends, open high risks, dependency alerts, release evidence.
- **Sprint end:** review outcome, carryover reason, retro actions with owners/dates.
- **Incident/security event:** follow the incident process immediately; do not wait for the next ceremony.

Meeting times are defaults and may be adjusted by the team; decisions and actions must be documented.

## 7. Work sizing and fresher mentoring

- S: up to one day; M: 2–3 days; L: split before sprint commitment.
- New contributors start with docs, test additions, isolated bugs, and low-risk UI tasks.
- Every fresher task must include context, file/module pointers, acceptance criteria, a test command, and a named mentor.
- Use pair programming for first changes to serialization, authentication, secrets, destructive operations, retry/resume, or import/write paths.
- Reviewers explain the reason for requested changes and identify learning resources; do not approve code only because CI passes.
- No contributor should be sole owner of a release-critical component without backup/knowledge transfer.

## 8. Cross-repository contract

- Core/CLI owns package format, validation, migration semantics, adapters, integrity guarantees and CLI behavior.
- Dashboard owns presentation, user workflow, client-side validation/accessibility and API integration only where the API contract exists.
- Do not duplicate migration logic in the dashboard.
- Any shared behavior change must link a core issue/PR and dashboard issue/PR, state compatibility impact, and define coordinated release order.
- Version and document the package/API contract. A dashboard must not promise a capability absent from the core/API.
- Use synthetic fixtures in both repositories and keep a shared, documented compatibility matrix.

## 9. Release and operational controls

Before any production claim, maintainers must verify:
- Scope and supported source/destination combinations are explicit; unsupported paths fail clearly.
- Export/import integrity is measured using counts and stable identifiers/checksums where applicable.
- Malformed input, partial failure, interruption, retries and resume behavior are tested.
- Secrets, authentication, authorization, logging, temporary files, retention and deletion are reviewed.
- CI is green on the release commit; dependency/licence/security findings are reviewed.
- Package build/install and documented clean-environment steps work.
- Pilot has written consent, a rollback/recovery plan, monitoring/owner, and sanitized evidence.
- Known limitations and support/escalation path are published.
- Release captain records GO, LIMITED PILOT, or NO-GO with evidence and dissent.

## 10. Risk and incident management

Each material risk has likelihood, impact, mitigation, owner, due date and trigger. Critical/high risks need an explicit maintainer disposition; do not accept them by silence. For suspected data loss, exposure, or integrity failure: stop the affected migration, preserve minimal safe diagnostics, notify maintainers/security owner privately, assess affected data, and document recovery before resuming. Never put secrets or customer exports in public issues.

## 11. Metrics reviewed weekly

Track only metrics that drive action:
- Sprint goal completion and carryover reason.
- Open blockers and age of critical/high risks.
- CI pass rate and flaky-test count.
- Coverage of critical data-integrity/recovery paths (not just aggregate coverage).
- Pilot reconciliation discrepancy count.
- Review turnaround and PR age.
- Dependency/security alerts and time to disposition.
- User-reported defects and recovery time.

Metrics are diagnostic, not individual performance scores.

## 12. Initial organization setup checklist

Maintainers must complete these manually where GitHub permissions/UI support is required:
- [ ] Create an organization-owned GitHub Project named **PortaD Delivery** and add issues/PRs from both repositories.
- [ ] Configure statuses above plus fields: Priority, Size, Sprint/Milestone, Component, Risk, Owner.
- [ ] Create dated milestones through 15 Dec 2026; use two-week iterations and reserve stabilization time.
- [ ] Create/standardize labels: `priority:p0`, `priority:p1`, `priority:p2`, `type:bug`, `type:feature`, `type:task`, `type:docs`, `area:core`, `area:dashboard`, `risk:security`, `risk:data-integrity`, `good first issue`, `blocked`.
- [ ] Assign a named owner, reviewer/mentor, and backup for every release-critical area.
- [ ] Enable branch protection/rulesets on default branches: PR required, required CI checks, no force-push/deletion, and at least one approval (two for high-risk changes where team capacity permits).
- [ ] Enable secret scanning, push protection, dependency alerts and automated security updates where available.
- [ ] Configure CODEOWNERS only after valid GitHub usernames/teams are confirmed.
- [ ] Enable Discussions if the team wants public design/support conversations; publish categories and moderation owner.
- [ ] Confirm private vulnerability reporting and incident contact.
- [ ] Review repo permissions and remove unnecessary write/admin access.
- [ ] Run a tabletop rehearsal for interrupted migration/data discrepancy and record actions.

**Permission note:** Repository files and issues can be prepared in a branch, but organization Projects, milestone creation, branch rules, security settings, team assignments and Discussions require an authorized maintainer and may not be configurable through the current integration. Do not mark these boxes complete without verifying them in GitHub.
