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

## Live

Production dashboard: **<https://portad.vishmuka.in>**

## Documentation

- [Architecture & design review](docs/PORTAD_REVIEW.md) — plan, architecture, infra (Vercel / Railway / Firebase)
- [PortaD Specification v0.1](docs/specification/portad-spec-v0.1.md) — entities, manifest, checksums, compatibility classes
- [Adapter contribution guide](docs/ADAPTER_GUIDE.md) — build, register and test a source/target adapter
- [Production-readiness plan through 15 December 2026](docs/PRODUCTION_READINESS_PLAN_2026-12-15.md) — bounded pilot scope, migration lifecycle, delivery phases, release gates, risks, and go/no-go decision

## Provider support

| Provider | Direction | Status   |
| -------- | --------- | -------- |
| notion   | source    | **implemented** |
| huly     | target    | **implemented** |
| trello   | source    | planned (v0.3)  |
| asana    | source    | planned (v0.4)  |
| clickup  | source    | planned (v0.4)  |

Run `portad providers` for the live list. A provider that is not implemented
yet exits with code `2` instead of failing silently.

## Requirements

- **Python 3.12+**
- **[uv](https://docs.astral.sh/uv/)** — `pip install uv` or see the uv install docs

## Install

### Option A — run from this checkout (recommended for development)

```bash
uv sync                       # create .venv + install dependencies
uv run portad --help          # the CLI is invoked through `uv run`
```

### Option B — put `portad` on your PATH

```bash
uv tool install .             # or: pip install .
portad --help
```

> **If you see `portad : The term 'portad' is not recognized`** (Windows) or
> `command not found: portad` (macOS/Linux), the CLI is not on your PATH —
> use `uv run portad …` instead, or run `uv tool install .` and open a new
> terminal.

After installing, every command below can be written as plain `portad …`.
From a source checkout without Option B, prefix each one with `uv run `.

## Quick start — export Notion → import into Huly

These are the exact steps, in order, for a full migration.

### 1. Create a Notion integration and copy its token

1. Open <https://www.notion.so/my-integrations> → **New integration**.
2. Give it a name and select your workspace.
3. Capabilities: **Read content** + **Read user information** (PortaD only
   reads; it never writes to Notion).
4. Copy the **Internal Integration Secret** (starts with `secret_` / `ntn_`).
5. In Notion, open each page or database you want to export → `•••` menu →
   **Connections** → add your integration. Anything not connected is invisible
   to the export.

Export the token for your shell (it is read once per command, from the
environment):

```bash
# macOS / Linux
export NOTION_TOKEN="secret_..."
```

```powershell
# Windows PowerShell
$env:NOTION_TOKEN = "secret_..."
```

Never commit this value. There is no `.env` loader — PortaD reads the
environment variable only, and logs/errors redact credential-shaped strings
(Spec §14).

### 2. Check readiness (optional but fast)

```bash
uv run portad inspect notion
```

Prints object counts, the compatibility percentage and any warnings, and ends
with the export command to run next.

### 3. Export

```bash
uv run portad export notion -o workspace.portad
```

Produces a `workspace.portad/` package: manifest, entities, attachments and
`checksums.json`. Useful flags:

```bash
uv run portad export notion --no-attachments   # skip attachment downloads
uv run portad export notion --resume           # continue an interrupted export
```

### 4. Validate

```bash
uv run portad validate workspace.portad
```

Runs the structural, referential and integrity levels (Spec §15). Prints
`Validation PASSED` and exits `0`, or lists `ERR`/`WARN` lines and exits `1`.

### 5. Transform for the target

```bash
uv run portad transform workspace.portad --target huly
```

Writes `mappings.json` + `report.json` into the package and prints the object
classes: `preserved | transformed | unsupported | failed`.

### 6. Import into the target

```bash
uv run portad import huly workspace.portad -o huly-workspace
```

Writes a Huly **Unified Import Format** workspace to `huly-workspace/`
(space YAMLs, issues, documents, `files/` attachments) — then hand that
directory to Huly's official Import Tool (<https://docs.huly.io> → Import Tool).

```bash
uv run portad import huly workspace.portad --resume   # continue an interrupted import
```

### 7. Verify

```bash
uv run portad verify workspace.portad --target huly -w huly-workspace
```

Compares the target artifacts against the package (presence, titles,
attachment checksums — Spec §15 level 5) and prints
`Verification PASSED`.

### 8. Report (optional)

```bash
uv run portad report workspace.portad                 # console summary
uv run portad report workspace.portad --html out.html # standalone HTML page
```

### Full pipeline in one block

```bash
export NOTION_TOKEN="secret_..."                       # macOS/Linux
uv run portad inspect notion
uv run portad export notion -o workspace.portad
uv run portad validate workspace.portad
uv run portad transform workspace.portad --target huly
uv run portad import huly workspace.portad -o huly-workspace
uv run portad verify workspace.portad --target huly -w huly-workspace
uv run portad report workspace.portad --html report.html
```

## CLI reference

```bash
uv run portad providers                        # list known adapters
uv run portad inspect <source|package>         # readiness / manifest summary
uv run portad export <source> [-o out.portad]  # source → .portad package
uv run portad export <source> --resume         # continue an interrupted export
uv run portad validate <package>               # structural + integrity validation
uv run portad diff <a> <b> [--match id]        # compare two packages (Spec §20)
uv run portad diff <a> <b> --json --exit-code  # machine-readable / CI mode
uv run portad transform <package> --target t   # apply mappings
uv run portad import <target> <package> [-o d] # package → target
uv run portad import <target> <package> --resume  # continue an interrupted import
uv run portad verify <pkg> --target t -w dir   # post-import verification (Spec §15.5)
uv run portad report <package> [--html out.html]  # migration report
uv run portad migrate-manifest <package>       # legacy "openexit" → "portad" (Spec §16.3)
uv run portad --version
```

Exit codes: `0` success · `1` validation/usage error · `2` not implemented yet.

## What gets written where

| Path                 | Produced by            | Contents |
| -------------------- | ---------------------- | -------- |
| `workspace.portad/`  | `export`               | `manifest.json`, entity files, `attachments/`, `checksums.json` |
| `<pkg>/mappings.json`, `<pkg>/report.json` | `transform` | mapping rules + PRESERVED/TRANSFORMED/UNSUPPORTED/FAILED report |
| `huly-workspace/`    | `import` (default `-o`) | Huly UIF: spaces, issues, documents, `files/` |
| `.portad/checkpoints/` | `export` / `import`   | resumable-run state (git-ignored, safe to delete) |

## Trying it without a Notion workspace

The test suite drives the whole pipeline against synthetic fixtures (no
credentials, no network) — the fastest way to see every command run:

```bash
uv sync
uv run pytest                                  # full suite (browser E2E runs if Chromium is installed)
uv run playwright install chromium             # optional: enables the browser E2E suite
uv run ruff check .                            # lint (CI)
uv run mypy                                    # type check (CI)
```

## Troubleshooting

| Symptom | Fix |
| ------- | --- |
| `portad : The term 'portad' is not recognized` / `command not found` | Use `uv run portad …`, or `uv tool install .` and open a new terminal. |
| `NOTION_TOKEN is not set` (exit 1) | Export the integration secret for the current shell — see [step 1](#1-create-a-notion-integration-and-copy-its-token). PowerShell: `$env:NOTION_TOKEN = "secret_..."`. |
| `Notion rejected the credentials (HTTP 401/403)` | Regenerate the token, or check the integration is still installed in that workspace. |
| `403`/missing objects during export | Share the pages/databases with the integration (`•••` → Connections). |
| `not implemented yet — portad …` (exit 2) | That provider is still planned — check `portad providers`. |
| Interrupted export/import | Re-run with `--resume`; verified downloads and written files are reused. |
| `no report.json — run: portad transform …` | Run `transform --target …` before `report`. |

## Never commit credentials

- `.env` files, cloud service-account key files and local `.portad/` state are
  git-ignored (see `.gitignore`) — keep secrets in the environment only.
- Before pushing, scan staged and unpushed changes:

```powershell
powershell -File scripts/check-secrets.ps1   # exit 0 = clean (pwsh works too)
```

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

## Project governance and delivery

See [the organization operating model](docs/ORGANIZATION_OPERATING_MODEL.md) for cross-repository ownership, sprint workflow, definitions of ready/done, review expectations, release gates, and the maintainer setup checklist. See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a PR and [SUPPORT.md](SUPPORT.md) for issue routing and escalation.

## License

MIT — © 2026 VishMuKa TechWorks Private Limited.
