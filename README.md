# PortaD

> Your data should not be trapped inside the software you use.

PortaD is an open-source, **local-first** toolkit for exporting, validating,
transforming, and migrating data between SaaS platforms. Instead of one
migration script per pair of tools, PortaD introduces a neutral data model
and reusable adapters:

```text
Source → PortaD package → Target
```

Know what you can preserve — **before** you migrate.

## Documentation

- [Architecture & design review](docs/PORTAD_REVIEW.md) — plan, architecture, infra (Vercel / Railway / Firebase)
- [PortaD Specification v0.1](docs/specification/portad-spec-v0.1.md) — entities, manifest, checksums, compatibility classes
- [Adapter contribution guide](docs/ADAPTER_GUIDE.md) — build, register and test a source/target adapter

## Quick start (dev)

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
uv sync
uv run portad --help
uv run portad providers
uv run pytest
uv run playwright install chromium   # optional: enables the browser E2E suite
```

## CLI

```bash
portad providers                      # list known adapters
portad inspect <source|package>       # readiness / manifest summary
portad export <source>                # source → .portad package
portad export <source> --resume       # continue an interrupted export
portad validate <package>             # structural + integrity validation
portad diff <a> <b>                   # compare two packages
portad transform <package> --target t # apply mappings
portad import <target> <package>      # package → target
portad import <target> <package> --resume  # continue an interrupted import
portad verify <pkg> --target t -w dir  # post-import verification (Spec §15.5)
portad report <package>               # migration report
portad report <package> --html out.html  # same report as a standalone HTML page
```

Exit codes: `0` success · `1` validation/usage error · `2` not implemented yet
(scaffold stage).

## Hosted API (Railway)

`python -m portad.api` runs the minimal FastAPI service behind the hosted
plane (`GET /`, `GET /healthz` — review §5): it honours Railway's `$PORT` and
is started by the `railpack.json` start command on every deploy. The same
project also runs a PostgreSQL service (official `postgres:17` image on a
volume); the API service receives an interpolated `DATABASE_URL`, ready for
the M9 job-state store.

## Status

**M7 — the full pipeline is measurable and verified**:

1. `portad export notion` → real `.portad` package (pages, databases, records,
   attachments, tags, relations, users — deterministic IDs, rate-limit retry)
2. `portad validate` → structural + referential + integrity levels (Spec §15)
3. `portad transform --target huly` → declarative mapping rules, `mappings.json`
   + `report.json` with PRESERVED/TRANSFORMED/UNSUPPORTED/FAILED classes
4. `portad import huly` → generates a Huly **Unified Import Format** workspace
   (space YAMLs, issues with frontmatter, documents, `files/` attachments) ready
   for Huly's official import tool
5. `portad verify --target huly` → checks imported artifacts against the
   package (presence, titles, attachment checksums — Spec §15 level 5)
6. `portad diff <a> <b>` → compares packages (added/modified/deleted/unchanged;
   Spec §20) — round-trip `Notion → .portad → Huly → .portad` proves exactly
   what UIF cannot carry is reported as deleted, nothing is invented

Done: package format, validation levels 1–3 + verification, Notion source
adapter, mapping engine, Huly target adapter with UIF reader, diff, and the
**Adapter SDK (M8)** — `SourceAdapterBase` / `TargetAdapterBase`, a registry
with entry-point discovery (`portad.adapters` group, loaded automatically), a
stable error hierarchy, both built-in adapters implementing it, the synthetic
[fixtures framework](docs/ADAPTER_GUIDE.md#7-testing) and the
[contribution guide](docs/ADAPTER_GUIDE.md). Also the HTML migration report
(`--html`), a Playwright E2E suite that drives the whole pipeline in a real
browser, GitHub Actions CI (ruff + mypy + tests), and **resumable migration**:
`--resume` on `export`/`import` continues an interrupted run from
`.portad/checkpoints/`, reusing verified downloads and already-written files
(package writes are atomic, so a file is either complete or absent).
Next: v0.1 community release + docs site (M9) — see the
[review doc](docs/PORTAD_REVIEW.md) §6.

## License

MIT — © 2026 VishMuKa TechWorks Private Limited.
