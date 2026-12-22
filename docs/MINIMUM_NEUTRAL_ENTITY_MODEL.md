# Minimum Neutral Entity Model

**Issue:** #117
**Parent Issue:** #115
**Status:** Core-reviewed — Pending Maintainer Approval
**Source:** Notion
**Proposed Target:** Huly
**Verified Core Commit:** `13895aa`

## 1. Objective

Identify the minimum platform-independent entity model required for the initial Notion-to-Huly migration prototype using the existing PortaD Core implementation. Preserve essential source information, identifiers, content, relationships and attachment references independently of the Dashboard, Firebase or platform-specific storage implementations. This document proposes an implementation-aligned subset, not changes to executable models or adapter contracts.

## 2. Existing Documentation and Core Review

The Dashboard migration documentation identifies pages, databases, records, attachments and relations as Notion source capabilities. Following successful Core access, the entity definitions, identifiers, portable content, Notion exporter, Huly importer, validation and relevant unit tests were reviewed.

The Core defines 19 entity types: Workspace, User, Team, Folder, Project, Collection, Page, Document, Database, DatabaseRecord, Task, Comment, Attachment, Tag, Relation, CustomField, Activity, Permission and ExternalReference. The prototype does not require all 19. Dashboard compatibility indicators are not proof of successful Core migration or live target execution.

## 3. Minimum Neutral Entity Set

| Entity | Purpose | Prototype scope |
| --- | --- | --- |
| Workspace | Exported workspace context | Supporting |
| Page | Standalone pages and hierarchical documents | Essential |
| Database | Structured Notion databases | Essential |
| DatabaseRecord | Database entries and properties | Essential |
| Attachment | Files, media and binary metadata | Essential |
| Relation | Connections between neutral entities | Essential |
| User | Source users and identity references | Supporting |
| Tag | Classification values | Supporting |

These eight top-level categories are emitted by the Notion exporter when applicable; not every package must contain all eight. The essential/supporting distinction is a proposed prototype scope, subject to maintainer approval.

### 3.1 Embedded Supporting Models

| Model | Purpose |
| --- | --- |
| PortableContent | Ordered portable document content |
| Block | Individual rich-text elements |
| CustomField | Supported database field definitions |
| UnsupportedCustomField | Unsupported source field definitions |
| SourceRef | Source identity and provenance |

Blocks are embedded, not independent top-level entities. CustomField can also exist as a Core entity type. Collection remains part of the wider model, but the Notion exporter uses Database. Comment and Permission exist in Core but are outside the reviewed Notion exporter capabilities.

## 4. Essential Fields

### 4.1 Common Entity Fields

| Field | Type | Requirement |
| --- | --- | --- |
| `id` | String | Required typed identifier |
| `type` | Discriminator | Required |
| `title` | String | Defaults to empty string |
| `created_at` | Datetime | Required |
| `updated_at` | Datetime | Required |
| `source` | SourceRef | Required |
| `parent_id` | String or null | Optional unless required by entity type |
| `metadata` | Dictionary | Defaults to empty dictionary |
| `custom_fields` | List | Defaults to empty list |

Typed identifiers and timestamp ordering are validated. `updated_at` must not precede `created_at`.

### 4.2 Source Provenance

| Field | Requirement |
| --- | --- |
| `source.provider` | Required provider identifier |
| `source.source_id` | Required original source identifier |
| `source.adapter` | Optional adapter identification and version |
| `source.exported_at` | Optional export timestamp |

There is no dedicated common `sourceScopeId` field. Workspace-specific identity isolation and cross-workspace collision handling require separate consideration.

### 4.3 Entity-Specific Fields

| Entity | Additional fields and constraints |
| --- | --- |
| Workspace | `parent_id` must be null |
| Page | Optional `content` using PortableContent |
| Database | Required `schema`, containing supported or unsupported field definitions |
| DatabaseRecord | Required `database_id`; optional PortableContent |
| Attachment | Required `parent_id`, `filename`, `mime_type`, `size`, `sha256`; `download_status` defaults to present |
| Relation | Required `from`, `to`, `relation_type` |
| User | Optional `email` |
| Tag | Optional `color` |

Database schema and Relation source endpoint serialize as `schema` and `from`, respectively. DatabaseRecord property values use `custom_fields`. Attachment size is nonnegative and SHA-256 is a 64-character hexadecimal digest.

### 4.4 Identifier Conventions

Typed identifiers follow `<entity_type>_<26-character Crockford Base32 identifier>`. Core supports generated and deterministic identifiers. The Notion exporter uses deterministic identifiers, stable for identical identity inputs. This does not independently establish global uniqueness across source workspaces or import scopes.

## 5. Relationships and Content Representation

### 5.1 Containment and References

| Source | Relationship | Target | Representation |
| --- | --- | --- | --- |
| Page | Parent of | Page | `parent_id` |
| Page | Potential parent of | Database | `parent_id` where populated |
| Database | Contains | DatabaseRecord | `database_id` |
| Page | Contains | PortableContent | Embedded content |
| DatabaseRecord | Contains | PortableContent | Embedded content |
| PortableContent | Contains | Block | Ordered block list |
| Attachment | Owned by | Entity | Required `parent_id` |
| Image block | References | Attachment | `attachment_id` |
| Entity | Relates to | Entity | Relation `from` and `to` |

Containment and ownership differ from ordinary references. Model fields are not proof that adapters populate every relationship. In particular, database parent hierarchy preservation is not guaranteed by the reviewed exporter.

### 5.2 Attachment Ownership

Each Attachment has one required owning `parent_id`. An owner may have multiple attachments. Rich-text image blocks may reference an attachment independently of its owner. Ownership must not be confused with reference count.

Download statuses are `present`, `missing`, `skipped` and `failed`. Metadata includes filename, MIME type, size and SHA-256 digest. Missing or skipped binaries must not be interpreted as successfully migrated content.

### 5.3 Portable Content

Core supports plain content and PortaD rich-text content. Rich-text blocks include paragraph, heading, bulleted list, numbered list, quote, code, divider and image. Text marks include bold, italic, strikethrough, code and links. Ordering is represented by a block list. The exporter traverses supported nested content, but independent block IDs and complete arbitrary nested hierarchy preservation are not established.

## 6. Notion Source Mapping

| Notion source | Core representation | Handling |
| --- | --- | --- |
| Workspace context | Workspace | Exported workspace representation |
| Standalone page | Page | Deterministic ID |
| Database | Database | Structured schema |
| Database entry | DatabaseRecord | Database reference and custom fields |
| Paragraph | PortableContent block | Embedded content |
| Heading | PortableContent block | Embedded heading |
| List item | PortableContent block | Embedded list content |
| To-do block | Bulleted list block | Transformed |
| Callout | Quote block | Transformed |
| File, image or PDF | Attachment and image reference where applicable | Subject to binary availability |
| Relation property | Relation | Resolved endpoints |
| User | User | Source identity |
| Select values | Custom fields and applicable Tag entities | Classification |
| Comment | Not exported | Outside adapter capability |
| Permission | Not exported | Outside adapter capability |

Database entries are mapped to DatabaseRecord rather than duplicated as Page for the same mapped source identity. Supported properties use the existing conversion implementation. Unsupported definitions may use UnsupportedCustomField and source metadata. Unsupported content and unresolved references may be omitted; this is not successful preservation.

## 7. Huly Target Compatibility

| Neutral entity | Huly representation | Descriptive compatibility assessment |
| --- | --- | --- |
| Workspace | Teamspace | Transformed |
| Page | Document or hierarchy-dependent issue representation | Transformed |
| Database | Project | Transformed |
| DatabaseRecord | Issue or subissue | Transformed |
| Attachment | File | Conditional on binary availability |
| User | Member or assignee mapping | Partial |
| Relation | Supported relationship interpretation | Partial |
| Tag | No direct mapped target entity | Unsupported as standalone entity |
| Comment | No direct mapping | Unsupported |
| Permission | No direct mapping | Unsupported |

These descriptive assessments are not additional Core compatibility enum values. The importer generates UIF directory artifacts, including Teamspace and Project definitions, issue and document content, available attachment files and an import report. Artifact generation does not prove import into a live Huly instance. Live execution and full semantic equivalence remain unverified.

## 8. Unsupported and Unresolved Information

| Capability | Handling or limitation |
| --- | --- |
| Formula properties | Available values may be normalized; execution equivalence unverified |
| Rollup properties | Unsupported definitions and applicable source metadata retained |
| Button properties | Unsupported |
| User references | Resolved users may be mapped; identity equivalence not guaranteed |
| Permissions | Not supported by reviewed Notion exporter |
| Comments | Not supported by reviewed Notion exporter |
| Unsupported blocks | May be omitted with warnings |
| Missing relation targets | May be omitted during export |
| Dangling package references | Referential validation errors |
| Expiring attachment URLs | Retrieval subject to availability and configuration |
| Missing attachment binaries | Download status and applicable warnings |
| Nested block hierarchy | Complete independent hierarchy preservation unverified |
| Database hierarchy | Parent relationships not guaranteed for all databases |

The prototype should avoid silent information loss where practical. The reviewed implementation does not guarantee retention of every unsupported value or unresolved source reference. Improved reporting and preservation may be subsequent tasks. Unresolved source information must not become dangling neutral references that violate package validation.

## 9. Package Validation and Integrity

| Level | Purpose |
| --- | --- |
| Structural | Manifest validity, entity schema parsing, counts and duplicate IDs |
| Referential | Resolution of `parent_id`, relation endpoints, `database_id` and image `attachment_id` |
| Integrity | Package checksums |
| Compatibility | Target mapping plan assessment |
| Migration | Generated target artifact verification |

`validate_package` executes levels 1–3. Compatibility and migration verification are separate transformation and verification workflows. Reference validation checks identifier existence, not every possible target-type, ownership, cardinality or hierarchy constraint. Duplicate IDs and unresolved package references are errors. Direct validation supports directory-based `.portad` packages, not ZIP archives; archives must first be extracted.

## 10. Core Verification and Test Evidence

### 10.1 Repository Verification

- Repository: https://github.com/IndianjobsTech/PortaD
- Commit: `13895aa`
- Description: Sync web/ from portad-dashboard main (#38)

The earlier access limitation has been resolved. Core was used for source review and local testing. No intentional Core source changes were made for Issue #117. An unrelated PR-template filename collision was observed on Windows and left untouched.

### 10.2 Test Environment

| Component | Version |
| --- | --- |
| Operating system | Windows |
| Python | 3.13.13 |
| UV | 0.11.18 |
| Pytest | 9.1.1 |

Dependencies were installed using the existing project configuration and locked dependency resolution.

### 10.3 Test Results

| Test module | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| `test_notion_export.py` | 7 | 0 | 0 |
| `test_notion_blocks.py` | 10 | 0 | 0 |
| `test_huly_import.py` | 7 | 0 | 2 |
| `test_validation.py` | 10 | 0 | 0 |
| `test_integrity_regressions.py` | 11 | 0 | 0 |
| **Total** | **45** | **0** | **2** |

Total collected: 47. Execution time: 4.50 seconds. All executed tests passed. A separate Huly run confirmed both symbolic-link rejection tests were skipped due to unavailable Windows symbolic-link privileges (WinError 1314). These tests are not counted as passed; execution in a suitably configured environment remains necessary to verify those cases.

### 10.4 Test Reproduction

From the Core repository:

```powershell
uv run --locked pytest tests/unit/test_notion_export.py tests/unit/test_notion_blocks.py tests/unit/test_huly_import.py tests/unit/test_validation.py tests/unit/test_integrity_regressions.py -v
```

To inspect skip reasons:

```powershell
uv run --locked pytest tests/unit/test_huly_import.py -rs
```

The selected tests establish successful execution of the tested cases, not complete application coverage, production readiness or successful live migration.

## 11. Scope and Verification Checklist

- [x] Confirm existing neutral entity definitions.
- [x] Verify identifier and provenance conventions.
- [x] Confirm common fields and supported property representations.
- [x] Review containment and reference relationships.
- [x] Confirm portable content representation.
- [x] Review attachment ownership and binary handling.
- [x] Verify Notion adapter mappings.
- [x] Review Huly target mapping and artifact generation.
- [x] Document unsupported capabilities and limitations.
- [x] Review structural, referential and integrity validation.
- [x] Execute selected Core unit tests.
- [x] Confirm skipped-test reasons.
- [ ] Obtain maintainer approval.

Scope is documentation and minimum neutral entity model definition. No new entity types, executable model changes, adapter changes, Dashboard changes or database schema changes are introduced. Subsequent work may address unsupported capabilities, relationship constraints, workspace identity isolation, migration fidelity and live integration.

## 12. References

### Dashboard

- Issue #117 — Minimum Neutral Entity Model.
- Parent Issue #115.
- `docs/MIGRATION_AND_ADAPTERS.md`.

### PortaD Core — Commit `13895aa`

- `src/portad/model/base.py`
- `src/portad/model/entities.py`
- `src/portad/model/enums.py`
- `src/portad/model/ids.py`
- `src/portad/model/richtext.py`
- `src/portad/adapters/notion/adapter.py`
- `src/portad/adapters/notion/blocks.py`
- `src/portad/adapters/notion/properties.py`
- `src/portad/adapters/huly/adapter.py`
- `src/portad/mapping/rules/notion_to_huly.yaml`
- `src/portad/validation/structural.py`
- `tests/unit/test_notion_export.py`
- `tests/unit/test_notion_blocks.py`
- `tests/unit/test_huly_import.py`
- `tests/unit/test_validation.py`
- `tests/unit/test_integrity_regressions.py`

Core repository: https://github.com/IndianjobsTech/PortaD

## 13. Conclusion

The existing Core provides the neutral definitions needed to establish the proposed initial prototype. Page, Database, DatabaseRecord, Attachment and Relation are the essential categories; Workspace, User and Tag provide supporting context where applicable. PortableContent and embedded blocks preserve supported document content without a separate top-level ContentBlock entity.

This model provides a foundation for field mapping, relationship validation, fixture development and compatibility testing. Selected Core tests yielded 45 passes, zero failures and two environment-related skips. This Core-reviewed proposal replaces the preliminary access-limited document and records remaining migration limitations. Final acceptance remains subject to maintainer review and approval.
