# Writing a PortaD adapter

The Adapter SDK (M8) is the contract between PortaD and every provider. Two
directions, one neutral model:

| Direction | Base class | You implement | CLI surface |
|---|---|---|---|
| Source | `SourceAdapterBase` | `inspect`, `export` | `portad inspect <name>` · `portad export <name>` |
| Target | `TargetAdapterBase` | `validate`, `import_data` | `portad inspect <name>` · `portad import <name>` |

Everything else — package format, validation, checksums, diffs, reports — is
already done for you (`portad.storage`, `portad.validation`, `portad.model`).

## 1. Minimal source adapter

```python
from portad.adapters.sdk import Capabilities, SourceAdapterBase, ExportSummary

class AcmeAdapter(SourceAdapterBase):
    name = "acme"          # lowercase slug, also the CLI name
    version = "0.1.0"      # becomes provenance: acme@0.1.0
    milestone = "v0.3"     # shown by `portad providers`

    def capabilities(self) -> Capabilities:
        return Capabilities(
            supports={"pages": True, "databases": True, "comments": False},
            limits={"max_attachment_size": 50 * 1024 * 1024},
        )

    def inspect(self, config: dict) -> dict:
        # Readiness view: provider, counts, compatibility, readiness, warnings
        return {
            "provider": self.name,
            "counts": {"page": 12},
            "compatibility": {"preserved_pct": 91},
            "readiness": "ready",
            "warnings": ["comments are not exported"],
        }

    def export(self, config: dict, sink, progress=None) -> ExportSummary:
        emit = progress or (lambda phase, done, total: None)
        emit("pages", 0, 12)
        sink.write_json("pages.json", [...])          # entities only — see §4
        sink.write_manifest(...)                      # counts MUST match
        sink.write_checksums()                        # always last
        return {"objects": {"page": 12}, "attachments": {}, "warnings": []}
```

`direction` is inherited from the base class — do not set it yourself.

## 2. Minimal target adapter

```python
from portad.adapters.sdk import TargetAdapterBase

class AcmeTarget(TargetAdapterBase):
    name = "acme"

    def capabilities(self) -> Capabilities:
        return Capabilities(supports={"pages": True, "relations": False})

    def validate(self, package) -> list:
        return []                      # [] means "I can take this package"

    def import_data(self, package, output, progress=None, config=None) -> dict:
        resume = bool((config or {}).get("resume"))
        ...
        return {
            "output": str(output),
            "files_written": 7,
            "reused_files": 0,         # files kept from an interrupted run
            "projects": 1,
            "classes": {"preserved": 10, "transformed": 2, "unsupported": 1, "failed": 0},
            "warnings": ["relations are not representable"],
        }
```

The CLI renders `output`, `files_written`, `projects`, `classes` and
`warnings` — return them and your adapter's output looks native.

Mapping rules live per target (`rules/{target}.yaml`) with optional
pair-specific overrides (`rules/{source}_to_{target}.yaml` merged on top).
A source adapter with no rules file of its own therefore imports into a
shipped target out of the box; contribute a pair file only when that pair
genuinely diverges from the target's defaults.

## 3. Registering it

**In-process** (your own tooling, tests):

```python
from portad.adapters.sdk import registry
registry.register(AcmeAdapter)
```

**As an installable plugin** — declare an entry point in *your* package:

```toml
[project.entry-points."portad.adapters"]
acme = "acme_portad:AcmeAdapter"
```

The value may be the class itself or a zero-arg factory returning one. PortaD
loads these automatically the first time it looks an adapter up
(`portad.adapters.discover_adapters()`); a plugin that fails to import is
skipped, never fatal. After `pip install acme-portad`, `portad providers`
lists it and `portad export acme` works with no PortaD release required.

## 4. The rules that make migrations honest

1. **Provenance is mandatory.** Every entity needs `source: {provider,
   source_id, adapter}`. Use `self.adapter_ref()` for the adapter field
   (`acme@0.1.0`) so `portad diff` and verification can trace every object
   back to where it came from (Spec §4.2).
2. **IDs must be deterministic.** Derive them with `deterministic_id(type,
   *source_keys)` — re-exporting unchanged data must produce identical IDs,
   otherwise diffs report the whole workspace as replaced (Spec §4.1).
3. **Manifest counts must match the files.** `manifest.objects` is checked
   against what the entity files actually contain (Spec §3.3).
4. **Write checksums last.** `sink.write_checksums()` after every other write,
   or `portad validate` fails integrity (Spec §12).
5. **Declare what you cannot do.** `capabilities().supports[...] = False` is
   the pre-flight contract: PortaD reports `UNSUPPORTED` instead of silently
   dropping data. Never claim a feature you cannot export.
6. **Never invent data.** If the provider cannot express something, emit a
   warning and classify it `UNSUPPORTED` — the honesty contract is Spec §13.
7. **Preserve provider-specific fields.** Map source fields to
   neutral `custom_fields` types when an equivalent exists. Store provider-specific
   information that has no neutral equivalent in namespaced `metadata`
   (Spec §10).
8. **Report unsupported fields and values.** Do not silently discard source
   fields or values that the adapter can retrieve. Preserve their original
   definitions and values in the neutral package where available. Report
   unsupported target mappings with a clear reason and warning. Never invent
   missing values. Classify the migration outcome according to Spec §13.
   For unsupported database properties, the readiness report SHOULD include
   a `property_compatibility` entry identifying the database, property name
   and type, source definition, target provider, `UNSUPPORTED` classification,
   and reason. Property-level entries MUST remain separate from object-level
   migration counts.

## 5. Errors

| Exception | `code` | Use for |
|---|---|---|
| `AdapterConfigError` | `ADAPTER_CONFIG` | missing token, bad path, invalid option |
| `AdapterExportError` | `ADAPTER_EXPORT` | source failed while writing the package |
| `AdapterImportError` | `ADAPTER_IMPORT` | target failed while consuming the package |
| `UnsupportedOperation` | `ADAPTER_UNSUPPORTED` | feature/direction not supported (also `adapter.require("comments")`) |
| `AdapterNotFoundError` | `ADAPTER_NOT_FOUND` | unknown provider (also a `KeyError`) |

Catch `portad.adapters.sdk.AdapterError` to handle all of them.

## 6. Resuming an interrupted migration

Exports and imports are resumable (review §4.6). The CLI records each run in
`.portad/checkpoints/` — outside every package, so checksums and the spec are
untouched — and passes it to your adapter:

- **Sources**: `config["resume"]` (bool) and `config["checkpoint"]` (a
  `CheckpointStore`, or `None`). When `resume` is true, reuse artifacts *this
  run* already produced: skip downloads whose files are already in the
  package, then read those files back and recompute their digests — never
  trust a hash you did not calculate. Call
  `checkpoint.mark(phase, **facts)` after each phase (`fetched`,
  `attachments`, `entities`, …) so an interrupted run reports how far it got.
- **Targets**: the same keys arrive via `import_data(..., config={...})`.
  Reuse the artifact paths this run would have written (instead of deduping
  into `name (2).ext`), keep existing files, and report the count as
  `reused_files`.

Four rules:

1. **Reuse only what the checkpoint vouches for.** The CLI gates `resume` on
   a checkpoint whose identity — direction, provider, output, and source
   package for imports — matches this exact run, so a resumed import can
   never claim another package's files.
2. **Verify everything you adopt.** Re-read the file, recompute the digest,
   and let `portad validate` prove the package afterwards.
3. **Write through the sink.** Package writes are atomic (temp file + rename)
   and stale `*.part` files are swept before checksums, which is what makes
   "a file is either complete or absent" true. Never write into a package
   with bare `Path.write_*`.
4. **A run without `--resume` starts over.** Fresh runs ignore previous
   artifacts and reset the checkpoint.

## 7. Testing

The SDK ships a synthetic workspace (Spec §36 — never real user data):

```python
from portad.adapters.sdk import write_package, assert_valid_package, load_ids

def test_export_matches_the_fixture(tmp_path):
    package = write_package(tmp_path / "fixture.portad")
    assert_valid_package(package)          # raises with the exact failures
    assert "page_01J..." in load_ids(package)
```

`SyntheticWorkspace(provider, seed=...)` gives you 11 schema-valid entities:
workspace, 2 users, a database with 2 records and custom fields, 2 pages
(one nested, one with rich text), a tag, a relation, and an attachment
referenced from an image block — i.e. hierarchy, records, relations,
attachments, and referential integrity in one package. IDs are deterministic
and scoped by `(provider, seed)`.

**Definition of done for an adapter PR**

- [ ] `write_package(...)` + your adapter round-trips and `assert_valid_package` passes
- [ ] `capabilities()` reflects reality (test both `supports` and `require`)
- [ ] Deterministic IDs: two exports of the same fixture produce identical IDs
- [ ] Resume works: an interrupted run continued with `--resume` reuses only
      verified artifacts and finishes with a package that validates
- [ ] Every transformation is classified (Spec §13) and surfaces as a warning
- [ ] Unit tests run in CI (`ruff` → `mypy` → `pytest`, see `.github/workflows/ci.yml`)
- [ ] Added to `portad.adapters.REGISTRY` with the right milestone
