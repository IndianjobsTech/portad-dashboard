# PortaD Adapter SDK Contract

**Status:** Draft for maintainer review
**Scope:** Current adapter SDK behavior represented by supplied implementation and tests
**Related work:** Core issue #5

## 1. Purpose and authority

This document records the current adapter SDK contract and identifies unresolved decisions. It is separate from `docs/specification/portad-spec-v0.1.md`: that specification defines package-level behavior and explicitly excludes adapter APIs and CLI behavior. This draft does not amend it.

`docs/PORTAD_REVIEW.md` is a Review Draft. Proposed interfaces in that document are not treated as approved requirements unless maintainers confirm them.

This document distinguishes:
- **Implemented behavior:** visible in the supplied source and/or exercised by tests.
- **Documented expectation:** described in the adapter guide or docstrings but not enforced by the base classes.
- **Open decision:** a behavior or compatibility guarantee requiring maintainer approval.

## 2. Adapter directions and metadata

| Direction | Base class | Required operations | CLI surface |
|---|---|---|---|
| Source | `SourceAdapterBase` | `inspect(config)`, `export(config, sink, progress=None)` | `inspect`, `export` |
| Target | `TargetAdapterBase` | `validate(package)`, `import_data(package, output, progress=None, config=None)` | `inspect`, `import` |

`BaseAdapter` supplies metadata, capabilities and feature guards. Metadata includes `name`, `version`, `direction`, `status` and `milestone`; `adapter_ref()` returns `name@version`.

Provider names are expected to be lowercase slugs. Direction is validated for SDK subclasses. The supplied implementation does not establish complete validation rules for every metadata field, including version, status and milestone. In particular, the use of `version` in `adapter_ref()` does not establish semantic-version validation.

The metadata object (`AdapterInfo`) is distinct from a constructed runtime adapter instance. Metadata availability must not be interpreted as proof that an adapter can be instantiated or that its provider operations will succeed.

## 3. Capabilities

`Capabilities` currently contains `supports: dict[str, bool]` and `limits: dict[str, int | str]`. `supports(feature)` reads the support map; an absent feature is treated as unsupported. `require(feature)` raises `UnsupportedOperation` when the feature is unsupported.

Adapters should report unsupported features honestly and must not silently claim preservation. Standard capability names, limit units and limit semantics are not yet defined by the supplied contract. The current dictionary types do not validate a shared vocabulary or domain-specific meaning for keys and values.

## 4. Source adapter contract

```python
inspect(config: dict[str, Any]) -> dict[str, Any]
export(config: dict[str, Any], sink: PackageSink,
       progress: ProgressCallback | None = None) -> ExportSummary
```

The guide's inspect example includes provider, counts, compatibility, readiness and warnings. The exact required keys and value schemas are not enforced by the base class.

The documented export summary is:

```python
{"objects": {}, "attachments": {}, "warnings": []}
```

`empty_export_summary()` returns this shape, but the base class does not validate returned summaries. `ExportSummary` is a dictionary type alias, not a runtime schema or Pydantic model. A returned dictionary with missing or differently typed keys is therefore not rejected by the base class on that basis alone.

## 5. Package sink

The current runtime-checkable `PackageSink` protocol exposes:
- `root: Path`
- `write_json(name, payload)`
- `write_jsonl(name, entities: list[Any])`
- `write_bytes(name, data)`
- `write_manifest(manifest)`
- `write_checksums(exclude=...)`

Adapters should write through the sink. The guide instructs adapters to write the manifest after entity data and checksums after all other writes. Package validity remains subject to package validation.

The current `write_jsonl` signature accepts a list. Generator/iterator-based streaming appears in the architecture review but is not established by this protocol. The list-based signature alone does not prove that the overall export pipeline is incapable of streaming at every layer; it does mean this sink method's declared input is a list.

## 6. Target adapter contract

```python
validate(package: Any) -> list[Any]
import_data(package: Any, output: Any,
            progress: ProgressCallback | None = None,
            config: dict[str, Any] | None = None) -> dict[str, Any]
```

The guide documents import summary fields including `output`, `files_written`, `classes`, `warnings` and `reused_files`; the sample/guide material also refers to `projects`. These are documented summary concepts, not a validated universal schema. The base class does not enforce these keys or their types. A stable issue schema for `validate` is also not established.

Before treating these fields as a public contract, maintainers should confirm the canonical field set against current adapter implementations and tests. In particular, documentation should not silently normalize differing provider summary fields into one universal schema without evidence or an explicit decision.

## 7. Progress reporting

The callback type is `Callable[[str, int, int], None]`. The sample test verifies a phase/completed/total callback.

The supplied SDK contract does not define unknown totals, monotonicity, callback exception behavior, cancellation, or a structured event schema. A progress callback is observational reporting; it is not itself a cancellation protocol.

## 8. Registration, registries and plugin discovery

The repository has distinct registry responsibilities:

- The built-in adapter metadata registry (`REGISTRY`) describes known built-in providers and their direction/status/milestone.
- The SDK `AdapterRegistry` stores SDK adapter classes that can be instantiated through that registry.
- `all_adapters()` combines built-in metadata and discovered SDK entries. The supplied implementation gives existing built-in metadata precedence when names overlap.
- `create_adapter()` has explicit construction paths for built-in Notion/Huly adapters and uses the SDK registry for other registered SDK adapters.

Consequently, an entry in the metadata view is not necessarily proof that a runtime SDK class is registered or that construction will succeed. `all_adapters()` is a metadata aggregation operation; it does not instantiate every adapter.

Current SDK registry behavior:
- Registering the same class twice is idempotent.
- A different class under an existing name raises `DuplicateAdapterError` by default.
- `replace=True` explicitly permits replacement.
- Entry-point discovery loads plugin entry points and registers discovered classes with `replace=True`.
- Broad exceptions are caught during entry-point loading; failed plugins are skipped without diagnostic details.
- The adapter metadata discovery path uses a `_DISCOVERED` guard set before discovery. If discovery fails and is swallowed, subsequent calls in the same process do not retry discovery.

Tests cover normal registration, duplicate rejection, explicit replacement, unknown providers, successful discovery and isolation of a broken plugin. They do not establish a complete diagnostic or retry contract for discovery failures.

**Open issue:** automatic replacement during discovery may overwrite an existing SDK registration, while normal explicit registration rejects a different class by default. Maintainers should choose a collision policy and decide whether discovery should expose skipped-plugin diagnostics and support retry after an initial discovery failure. This draft does not select a policy.

## 9. Adapter lifecycle

The observed high-level lifecycle is:

1. **Declaration:** built-in metadata and/or an SDK adapter class is declared.
2. **Discovery/registration:** SDK classes may be registered explicitly or loaded from Python entry points; built-in metadata discovery is handled separately.
3. **Metadata enumeration:** `all_adapters()` provides the combined provider metadata view without constructing every adapter.
4. **Construction:** `create_adapter(name)` selects the built-in construction path or SDK registry path.
5. **Invocation:** the CLI or another caller invokes the source/target operation supported by that adapter.
6. **Package/result validation:** package validation and caller-specific handling evaluate produced artifacts/results; the SDK base class does not validate every summary dictionary.

This sequence describes the observed architecture, not a promise that all providers pass through identical construction/discovery paths. Discovery success does not guarantee construction success; construction success does not guarantee a provider operation will succeed.

## 10. Legacy protocol compatibility

The legacy `SourceAdapter` and `TargetAdapter` runtime protocols remain in use, and tests verify that built-in Notion and Huly adapters satisfy both the SDK base classes and legacy protocols.

The signatures are not identical. In particular, SDK target `import_data` accepts output, progress and config, while the legacy protocol has a shorter generic signature. The architecture review also proposes `normalize`, `Config`, `InspectResult` and `ExportResult`, which are not present in the current SDK base shown in the supplied source.

Maintainers should decide whether legacy protocols are compatibility shims, the canonical public typing surface, or candidates for deprecation.

## 11. Conformance expectations

Adapter tests should demonstrate, as applicable:
1. provider identity and direction;
2. declared capabilities and feature guards;
3. valid source package output;
4. honest warnings and unsupported-feature reporting;
5. progress callback behavior;
6. target validation and import summary behavior;
7. deterministic provenance and identifiers;
8. resume behavior where supported;
9. safe provider failure behavior;
10. registration, discovery, collision and construction behavior for plugins.

`ADAPTER_GUIDE.md` already contains practical contribution guidance and a definition-of-done checklist. This contract should complement it, not duplicate it.

## 12. Open maintainer decisions

- Should result dictionaries become typed models or remain documented dictionaries?
- What exact fields/types are required for inspect, export, validate and import?
- What is the canonical target import-summary field set, including provider-specific fields?
- What is the entry-point collision policy?
- Should discovery expose skipped-plugin diagnostics and retry after initial failure?
- What is the intended precedence between built-in metadata and SDK plugin metadata?
- What is the canonical public typing surface?
- Should sink JSONL writes accept iterables/generators?
- What units and semantics should capability limits use?
- Is cancellation in scope for this SDK contract?

## 13. Evidence boundary

Supplied tests demonstrate sample adapter behavior, package validation, progress invocation, metadata, capability guards, registry behavior, plugin isolation, CLI integration, built-in compatibility and `PackageWriter` conformance to `PackageSink`. They do not prove every prose requirement is enforced by the base classes, nor do they establish identical lifecycle behavior for every provider.
