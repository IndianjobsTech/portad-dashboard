# PortaD — Architecture & Design Review Document

**Status:** Review Draft v0.1
**Date:** 2026-09-28
**Supersedes:** OpenExit prototype specification (all references renamed — see §1)
**Project:** PortaD
**Tagline:** Your data should not be trapped inside the software you use.
**Type:** Community-driven, developer-first, local-first open-source data portability and migration toolkit
**Primary artifact:** CLI + neutral data model + adapter SDK + validation/reporting engine
**License (decided):** MIT — VishMuKa TechWorks Private Limited, 2026
**Planned infra:** Vercel (web/docs), Railway (API + workers), Firebase (auth/storage/realtime)

---

## 0. Purpose of this document

This is a review document, not implementation code. It consolidates:

1. The **rename** OpenExit → PortaD and everything it touches (§1)
2. An understanding of the **data** — the neutral model, package format, compatibility semantics (§2)
3. The **plan** — scope, milestones, 30-day sequence, community rollout (§6)
4. The **architecture** — components, data flow, hosted vs. local (§3)
5. The **design** — engines, adapters, mapping, validation, error model, security (§4)
6. The **infrastructure** — concrete layout on Vercel, Railway, Firebase (§5)
7. Risks, open decisions, and a review checklist (§7–§9)

Reviewers should be able to approve or challenge each section independently.

---

## 1. Rename ledger: OpenExit → PortaD

The rename is total. No user-visible identifier may retain the old name except in the compatibility note in §1.3.

| Item | Old | New |
|---|---|---|
| Project name | OpenExit | **PortaD** |
| CLI binary | `openexit` | `portad` |
| Package (directory) | `workspace.openexit/` | `workspace.portad/` |
| Package (archive) | `backup.openexit.zip` | `backup.portad.zip` |
| Manifest magic | `"format": "openexit"` | `"format": "portad"` |
| Rich-text format token | `openexit-richtext` | `portad-richtext` |
| Manifest version field | `version: "0.1"` | unchanged (independent spec version) |
| Specification | OpenExit Specification | **PortaD Specification** |
| Enhancement proposals | OEP | **PDEP** (PortaD Enhancement Proposal) |
| Local state dir | `.openexit/` | `.portad/` (checkpoints, state.json) |
| Credential env prefix | `NOTION_TOKEN` etc. | unchanged for providers; PortaD-owned vars use `PORTAD_*` |
| Progress bar / branding | "OpenExit" | "PortaD" |
| Repo / org (placeholder) | `<org>/openexit` | `<org>/portad` |
| Package file extension claim | `.openexit` | `.portad` |
| Log/JSONL fields carrying project name | `openexit_version` | `portad_version` |

### 1.1 CLI surface after rename

```bash
portad --help
portad providers
portad inspect <source>
portad export <source>
portad validate <package>
portad diff <package-a> <package-b>
portad transform <package> --target <target>
portad import <target> <package>
portad report <package>
```

### 1.2 Manifest after rename

```json
{
  "format": "portad",
  "version": "0.1",
  "created_at": "2026-09-28T12:00:00Z",
  "source": { "provider": "notion", "adapter": "notion@0.1.0" },
  "objects": { "pages": 4832, "databases": 87, "attachments": 2194, "relations": 8421 },
  "checksums": "checksums.json"
}
```

### 1.3 Backward compatibility with pre-rename artifacts

Packages produced by pre-release OpenExit builds are rare (nothing has shipped), but the rule is cheap to keep:

- `portad validate` **accepts** `"format": "openexit"` in 0.x with a loud deprecation warning and a suggested `portad migrate-manifest` rewrite.
- `"format": "portad"` is the only value accepted at 1.0.
- Because no public release exists, this compatibility window can be dropped in 0.2 if it costs anything.

### 1.4 Rename acceptance criteria

- [ ] No occurrence of `openexit` (case-insensitive) outside `docs/` history and §1.3 of this document
- [ ] CLI binary, package extension, manifest magic, spec name all say PortaD
- [ ] CI, issue templates, labels, README badges updated
- [ ] GitHub repo redirect from old name if it was ever created

---

## 2. Data understanding

### 2.1 The core insight

Without a neutral model, N sources × M targets require N×M integrations. With one, they require **N + M**. PortaD's central hypothesis:

```text
Notion ──┐
Trello ──┤
ClickUp ─┤
Asana ───┼──►  PortaD Neutral Model  ◄── Huly
Jira ────┤                          ◄── ClickUp
         └──────────────────────────► ◄── any target
```

Everything else (CLI, adapters, reports) exists to prove this model survives real data.

### 2.2 Neutral entity set (initial)

| Entity | Purpose | Key links |
|---|---|---|
| Workspace | top-level container | root of everything |
| User | identity (source-resolved, never credentials) | member_of → Team |
| Team | grouping of users | belongs_to → Workspace |
| Folder | structural nesting | parent_id |
| Project | work container | parent_id, members |
| Collection | logical grouping (db-like) | parent_id |
| Page | document-ish node | parent_id, content |
| Document | content node | parent_id, content |
| Database | schema definition | fields → CustomField |
| DatabaseRecord | row in a Database | record_of → Database |
| Task | unit of work | assignee, project, status |
| Comment | threaded note | on → any object |
| Attachment | binary blob | parent_id, sha256 |
| Tag | label | applied_to |
| Relation | first-class edge | from, to, type |
| CustomField | user-defined property | owner |
| Activity | audit/event stream | actor, target |
| Permission | access grant | subject, object |
| ExternalReference | out-of-URL/link | target |

**Invariant:** every entity preserves `source.provider` + `source.source_id` so any object can be traced back to the origin platform (§10 of the original spec).

### 2.3 Package format

```text
workspace.portad/
├── manifest.json          # format, version, counts, adapter versions
├── workspace.json
├── users.json
├── teams.json
├── projects.json
├── collections.json
├── pages.json
├── documents/
├── databases.json
├── records/               # JSONL shards
├── tasks.json
├── comments.json
├── attachments/           # binaries + per-file checksums
├── relations.json
├── permissions.json
├── mappings.json          # declarative source→target rules applied
├── checksums.json         # sha256 per file
└── report.json            # last validation/migration report
```

Rules:

- **JSON** for small entity sets, **JSONL** for large ones (streaming, append-only, resumable).
- **ZIP** packaging with stable entry ordering → reproducible checksums.
- **Schema versioning** independent of CLI version (Spec v0.1, v0.2, …).
- **No credentials, ever.** Secrets are environment-only (§4.9).

### 2.4 Compatibility semantics (the product's honesty layer)

Every object-level outcome is classified as exactly one of:

| Class | Meaning |
|---|---|
| **PRESERVED** | target represents the source info without meaningful semantic loss |
| **TRANSFORMED** | representable, but structure changes (e.g. Notion property → target custom field) |
| **UNSUPPORTED** | target cannot represent the source feature (reported *before* migration) |
| **FAILED** | PortaD attempted and could not complete — with object ID, cause, retryability |

Percentages in the readiness report are **derived from documented, deterministic rules** — never a black-box score.

### 2.5 Validation layers

1. **Structural** — package conforms to PortaD schema
2. **Referential** — every `parent_id` / `from` / `to` resolves
3. **Integrity** — checksums match `checksums.json`
4. **Compatibility** — target capabilities vs. package contents (pre-flight)
5. **Migration** — post-import verification that expected objects landed

### 2.6 Report & diff

- `portad report <package>` → machine-readable `report.json` + human summary (counts by class, failures, warnings).
- `portad diff a b` → added / modified / deleted by entity, plus attachment deltas. Used for backup drift, round-trip testing, and post-migration verification.

---

## 3. Architecture

### 3.1 System overview

Two planes, deliberately separated (the spec's "hosted services must be explicitly separate from the core" principle):

```text
┌────────────────────────────── LOCAL PLANE (default) ──────────────────────────────┐
│                                                                                   │
│   PortaD CLI (Python)                                                             │
│   ├── inspect │ export │ validate │ transform │ import │ diff │ report            │
│   └── Core Engine                                                                 │
│       ├── Parser → Normalizer → Mapper → Validator → Reporter → Checksummer        │
│                    │                                                              │
│                    ▼                                                              │
│          PortaD Neutral Model  ──►  workspace.portad/ (JSON/JSONL/ZIP)            │
│                    │                                                              │
│         Source Adapters      Target Adapters       File Formats                   │
│         (Notion, …)          (Huly, …)             (JSON, JSONL, ZIP, MD, HTML)   │
│                                                                                   │
│   Data never leaves the machine. Provider tokens come from env/OS keychain.       │
└───────────────────────────────────────────────────────────────────────────────────┘

┌────────────────────────────── HOSTED PLANE (optional) ────────────────────────────┐
│                                                                                   │
│        Vercel                         Railway                    Firebase         │
│  ┌──────────────────┐        ┌──────────────────────┐      ┌──────────────────┐    │
│  │ Marketing site   │        │ portad-api (FastAPI) │      │ Firebase Auth    │    │
│  │ Docs portal      │◄──────►│  job orchestration   │◄────►│ Cloud Storage    │    │
│  │ Compatibility    │  API   │ portad-worker        │      │ Firestore        │    │
│  │   matrix         │        │  long-running jobs   │      │ Cloud Messaging  │    │
│  │ Dashboard (Next) │        │ Postgres (job state) │      │ Analytics        │    │
│  └──────────────────┘        └──────────────────────┘      └──────────────────┘    │
│                                                                                   │
│   Same core engine compiled/installed on the worker — one code path, not two.      │
└───────────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 Why this split

- **CLI stays local-first** (spec §3.2, §28): sensitive business data never needs a PortaD server.
- **Vercel** is the best home for the static/marketing/docs/dashboard surface — zero-ops, git-driven previews.
- **Railway** is the right home for *long-running, resumable processes* (exports/imports of 10k+ objects) that serverless functions cannot hold: persistent workers, volumes, cron.
- **Firebase** provides auth + object storage + realtime job status without building a user/accounts backend.

### 3.3 Two operating modes

| | Local mode (default, MVP) | Hosted mode (later, opt-in) |
|---|---|---|
| Export/import execution | user's machine | Railway worker |
| Package storage | user disk | Firebase Storage (encrypted at rest) |
| Credentials | env vars / OS keychain, never transmitted | short-lived, provider OAuth where available; stored encrypted, never logged |
| Job status | terminal + `logs/*.jsonl` | Firestore doc → dashboard via Firebase |
| Requirement for accounts | none | Firebase Auth |

MVP delivers **local mode only**. Hosted mode ships after the CLI/spec stabilize (see §6).

---

## 4. Design

### 4.1 Component design (Python package)

```text
src/portad/
├── cli/           # Typer commands, Rich output, progress, exit codes
├── core/          # orchestrators: export pipeline, import pipeline, checkpointing
├── model/         # Pydantic entity models (the neutral model)
├── schema/        # JSON Schema exports + versioned spec files
├── adapters/      # base classes + capability declarations
│   ├── notion/    # (source)
│   └── huly/      # (target)
├── mapping/       # declarative YAML mapping engine
├── validation/    # structural, referential, integrity, compatibility
├── reporting/     # report.json builder + Rich/markdown renderers
├── storage/       # package writer/reader, JSONL shards, ZIP, checksums
└── security/      # secret redaction, safe error formatting
```

Stack: Python 3.12+, Typer, Pydantic v2, httpx, orjson, Rich, PyYAML, pytest, ruff, mypy (optional), jsonschema. Core avoids heavy third-party dependencies.

### 4.2 Adapter interfaces (kept deliberately small)

```python
class SourceAdapter:
    def capabilities(self) -> Capabilities: ...
    def inspect(self, config: Config) -> InspectResult: ...
    def export(self, config: Config, sink: PackageWriter) -> ExportResult: ...
    def normalize(self, raw: dict) -> list[Entity]: ...

class TargetAdapter:
    def capabilities(self) -> Capabilities: ...
    def validate(self, package: Package) -> list[Issue]: ...
    def import_data(self, package: Package) -> ImportResult: ...
```

Capability declaration (drives pre-flight compatibility, §2.4):

```yaml
provider: example
version: 0.1.0
supports:
  pages: true
  databases: true
  tasks: true
  comments: true
  attachments: true
  relations: true
  permissions: false
limits:
  max_attachment_size: 100MB
```

### 4.3 Mapping engine

```text
Source → Source Adapter → Normalization → PortaD Model → Target Mapping → Target Adapter
```

Mappings are declarative YAML where possible; imperative Python hooks only when a rule cannot be expressed:

```yaml
source: { provider: notion, property: title }
target: { entity: document, property: title }
status: preserved
```

**No hidden magic (§73 of original spec):** deterministic rules only in MVP. Any future AI suggestion is displayed with confidence and `[Review required]`, and never silently alters data.

### 4.4 Relationship & attachment design

- Relations are **first-class records**, not fields buried in adapters:
  `{ "id": "relation_123", "from": "task_100", "to": "project_20", "type": "belongs_to" }`
- Attachments carry: stable PortaD ID, original filename, MIME, byte size, sha256, parent object, source reference, download status.

### 4.5 Streaming & scale

```text
API → page iterator → normalizer → JSONL writer → incremental checksum
```

Generators throughout; no full-workspace materialization in memory. Checkpoints under `.portad/checkpoints/` make 10,000-object jobs resumable at object 8,000. Rate limiting: retry with exponential backoff, pagination, throttling, `--resume` for both export and import.

### 4.6 Idempotency

Imports key on the triple `(source_id, portad_id, target_id)`; re-running an import skips already-mapped objects instead of duplicating them. Mapping table persisted in the package (`mappings.json`) + checkpoint state.

### 4.7 Error model

Every adapter error carries: provider, operation, object, source ID, error type, **retryability**, safe message. Rendering example:

```text
ERROR: Notion API returned 429 — rate limit reached.
PortaD will retry automatically. Attempt 3/5, backoff 8 seconds.
Retryable: yes — no action required.
```

Credentials are redacted from every error path (central `security.redact()` applied to all logged output).

### 4.8 Test architecture

Per adapter: `fixtures/`, `tests/`, `mappings/`, `README.md`. Six test categories: unit, schema, fixture, integration, compatibility, **round-trip** (`source → PortaD → target → PortaD`, then `portad diff`). Golden fixtures are synthetic only — never real user data.

### 4.9 Security principles

- Process locally by default; never log or print tokens; redact credentials from errors.
- Env vars first (`export NOTION_TOKEN=…`), OS credential stores later, OAuth 2.0 later.
- Never delete source data: `READ → COPY → TRANSFORM → WRITE → VERIFY` only.
- Checksum every package; document required API scopes and minimize them.
- Hosted plane (§5) inherits these rules: short-lived tokens, encryption in transit/at rest, retention limits, one-click package deletion.

---

## 5. Infrastructure design — Vercel, Railway, Firebase

### 5.1 Responsibility map

| Concern | Service | Rationale |
|---|---|---|
| Marketing site | **Vercel** (Next.js) | git-based deploys, previews, edge CDN |
| Documentation portal | **Vercel** | Docusaurus/Mintlify/Next — same repo or `docs/` |
| Public compatibility matrix | **Vercel** | static generation from adapter capability YAML |
| Web dashboard (post-CLI) | **Vercel** (Next.js, TS, Tailwind) | SPA calling the Railway API |
| API / job orchestration | **Railway** (FastAPI, long-running) | serverless time limits kill big migrations |
| Background worker | **Railway** (separate service) | resumable jobs, volume scratch space, cron |
| Job-state DB | **Railway Postgres** | only for *hosted* orchestration — core needs no DB |
| User authentication | **Firebase Auth** | email/GitHub/Google, ID-token verify from API |
| Package/blob storage | **Firebase Cloud Storage** | presigned uploads of `.portad.zip` |
| Job records / prefs | **Firestore** | realtime status feed for the dashboard |
| Push on job completion | **Firebase Cloud Messaging** | optional |
| Analytics / crash | **Firebase Analytics** (or Vercel Analytics) | light telemetry, opt-in |

### 5.2 Data flow (hosted mode)

```text
Dashboard (Vercel)                Railway API                 Worker
      │  create job (Firebase ID token)   │                        │
      ├──────────────────────────────────►│  verify token (Firebase Admin)
      │                                  ├─ write job doc (Firestore)
      │  presigned upload URL            │                        │
      │◄─────────────────────────────────┤                        │
      │  upload .portad.zip ─────────────────────────► Firebase Storage
      │                                  │  enqueue job           │
      │                                  ├────────────────────────►│
      │  onSnapshot(job doc) ◄───────────┼── updates progress ◄────┤
      │  (live progress bar)             │                        │
      │                                  │◄── result report ───────┤
      │  report.json download            │  store report           │
```

Key rules:

- The **worker runs the same PortaD core engine** as the CLI — no second implementation.
- Packages at rest in Firebase Storage are server-side encrypted; deleted on user request or after a configurable retention window (default: 30 days).
- Provider credentials in hosted mode are short-lived; prefer OAuth device/authorization flows; never written to logs or package files.

### 5.3 Repo & deploy topology

```text
portad/
├── src/portad/            # Python core + CLI          → PyPI, Railway worker
├── web/                   # Next.js dashboard          → Vercel
├── docs/                  # docs portal                → Vercel
├── api/                   # FastAPI service            → Railway
├── firebase/              # firebase.json, rules       → Firebase
├── .github/workflows/     # test, lint, security, schema, release
├── vercel.json            # Vercel project config
└── railway.toml           # Railway service config
```

Suggested environments: `dev` → `staging` → `prod`, wired as Vercel preview deployments + Railway environments + a separate Firebase project (or separate paths) for staging.

### 5.4 CI/CD

| Pipeline | Trigger | Does |
|---|---|---|
| `test.yml` | PR | pytest across Python versions, fixture + round-trip tests |
| `lint.yml` | PR | ruff, mypy, prettier/eslint for `web/` |
| `security.yml` | PR + schedule | bandit/pip-audit, CodeQL, secret scanning |
| `schema.yml` | PR | schema backward-compat check, golden fixture diff |
| `release.yml` | tag | build + publish CLI to PyPI, tag Docker image for Railway |
| Vercel | push to main | auto deploy web/docs, preview per PR |
| Railway | push to main | rolling deploy api + worker |
| Firebase | rules change | rules deploy + emulator tests |

### 5.5 What deliberately does **not** go in infra (MVP)

- No hosted processing of user data (local mode only until spec stabilizes).
- No database in the core CLI (JSON/JSONL/ZIP per spec §24; SQLite later for very large jobs).
- No vendor lock-in in the format: the `.portad` package is fully usable without any PortaD service.

---

## 6. Plan

### 6.1 Milestones

```text
M0  Architecture & spec draft          ← this document
M1  PortaD package format (writer/reader/checksums)
M2  CLI skeleton (inspect/validate/report stubs)
M3  Notion export → valid .portad package
M4  Validation engine (5 layers)
M5  Compatibility/readiness report
M6  First target import (Huly)
M7  Migration verification + diff + round-trip tests
M8  Adapter SDK + contribution guide + fixtures framework
M9  Community release (v0.1) + docs site on Vercel
M10 Hosted plane: Firebase Auth + Railway API/worker + Vercel dashboard (optional)
```

### 6.2 MVP scope

- **0.1** — Notion source; outputs: `.portad` package, JSON, Markdown, HTML; pages, databases, records, attachments, relations, metadata; validation, checksums, migration report. *No target import required yet.*
- **0.2** — Huly target, mapping engine, import, compatibility analysis. Proof: `Notion → PortaD → Huly`.
- **0.3** — Trello, richer relations, resumable migration, diff, adapter test framework.
- **0.4** — ClickUp + Asana, community adapter SDK, documentation site, compatibility matrix.
- **1.0** — Spec freeze, hosted plane GA, `format: portad` only.

### 6.3 First 30 days

| Week | Focus |
|---|---|
| 1 | Repo, CI, spec v0.1 draft, Pydantic models, package format, CLI skeleton, docs structure |
| 2 | Notion auth, pagination, pages/databases/records/attachments/basic relations, local package |
| 3 | Schema + integrity validation, compatibility engine, readiness report (human + JSON) |
| 4 | First target adapter, mappings, import, migration report, demo workspace, docs, v0.1 release |

### 6.4 Initial GitHub issues (renamed)

1. Define PortaD package specification · 2. Define core entity model · 3. CLI skeleton · 4. Package writer · 5. Package reader · 6. Schema validation · 7. Checksum engine · 8. Notion adapter · 9. Pagination handling · 10. Attachment exporter · 11. Relationship exporter · 12. Migration report · 13. Compatibility engine · 14. Synthetic fixtures · 15. Integration test framework · 16. Documentation · 17. Adapter contribution guide · 18. First target adapter · 19. Demo workspace · 20. Prepare v0.1 release

### 6.5 Definition of done (prototype)

- [ ] Notion data exports to a valid `.portad` package
- [ ] Package passes all validation layers; checksums verify
- [ ] Attachments and relationships preserved; source IDs traceable
- [ ] Compatibility limitations reported pre-flight (PRESERVED/TRANSFORMED/UNSUPPORTED/FAILED)
- [ ] Migration report generated; migration resumable after failure
- [ ] Synthetic workspace migrates to a second system; round-trip diff clean
- [ ] Tests cover the core format; docs reproduce the demo end-to-end

### 6.6 Success metrics

Contributors · adapters contributed · successful test migrations · supported providers · issues resolved · package downloads · migration runs · docs traffic · adapter PRs · real-world migration reports. (Not GitHub stars alone.)

---

## 7. Risks

| # | Risk | Mitigation |
|---|---|---|
| 1 | Neutral model grows too complex | small initial entity set; PDEP process for additions |
| 2 | Every SaaS has unique semantics | preserve source metadata; classify every transformation explicitly |
| 3 | API limitations break "complete export" promise | document provider limits; never promise completeness |
| 4 | Adapter rot as providers change APIs | modular, independently testable adapters + fixture suites |
| 5 | Scope creep (ETL, backup SaaS, AI-first) | §6 "what it is NOT"; one source + one target first |
| 6 | Hosted plane compromises local-first trust | planes separated (§3.3); packages usable with zero PortaD services |
| 7 | Three-cloud infra cost/complexity | hosted plane deferred to post-0.4; Firebase free tier + Vercel free + Railway usage-based until users exist |
| 8 | Rename churn (openexit leftovers) | §1.4 acceptance criteria enforced by CI grep |
| 9 | Existing tools solve parts of this | continuous comparison vs. alternatives; differentiation = open model + transparent loss + traceability |

---

## 8. Open decisions (need reviewer sign-off)

1. **First target:** Huly vs. another openly accessible target (spec allows either).
2. **Docs stack on Vercel:** Docusaurus vs. Mintlify vs. Next.js docs.
3. **Railway datastore:** Postgres for job state (recommended) vs. Firestore-only to cut one service.
4. **Hosted mode credentials:** provider-native tokens vs. OAuth from day one of hosted mode.
5. **AI in MVP:** confirm deferred (recommendation: yes — deterministic only through 0.4).
6. **Cloud account ownership:** which Vercel/Railway/Firebase projects, who holds billing, naming (`portad-prod`, `portad-staging`).
7. **Org/repo name availability:** confirm `portad` on GitHub, PyPI (`portad`), and portad domain.
8. **Package retention policy** for hosted mode (proposed default: 30 days, then purged).

---

## 9. Review checklist

- [ ] Rename is complete and §1.4 criteria accepted
- [ ] Neutral model entity set (§2.2) approved as MVP minimum
- [ ] Compatibility classes (§2.4) accepted as the honesty contract
- [ ] Local/hosted plane separation (§3.3) accepted
- [ ] Infra responsibility map (§5.1) accepted: Vercel / Railway / Firebase
- [ ] Security rules (§4.9, §5.2) accepted
- [ ] Milestone order (§6.1) accepted — note it defers hosted plane to M10
- [ ] Open decisions (§8) assigned owners
- [ ] Definition of done (§6.5) accepted as the v0.1 gate

---

## 10. Final principle

> **PortaD should make leaving a SaaS platform understandable, measurable, and technically possible.**

The project succeeds when a user can say:

> "I know exactly what data I have, what I can take with me, what will change, what cannot be migrated, and I have an open copy of my data before I leave."
