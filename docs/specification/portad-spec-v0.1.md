# PortaD Specification v0.1

**Specification ID:** `portad`
**Spec version:** `0.1`
**Status:** Draft — for review
**Date:** 2026-09-28
**License:** MIT (© 2026 VishMuKa TechWorks Private Limited)
**Companion document:** [`docs/PORTAD_REVIEW.md`](../PORTAD_REVIEW.md) (architecture & design review)

> This specification is versioned independently of the PortaD CLI and core
> library. Software may be `0.4.1` while implementing Spec `0.2`.

---

## 1. Scope

This document defines the **PortaD package format**: the neutral data model,
manifest, identifiers, checksums, and compatibility semantics used to move data
between SaaS systems without loss going unnoticed.

It covers:

- Package structure and encoding (§2)
- Manifest (§3)
- Identifiers and provenance (§4)
- Entity model (§5)
- Relationships (§6)
- Timestamps (§7)
- Rich text (§8)
- Attachments (§9)
- Custom fields (§10)
- Permissions (§11)
- Checksums (§12)
- Compatibility classifications (§13)
- Error semantics (§14)
- Validation (§15)
- Versioning and conformance (§16)

**Out of scope for v0.1:** adapter APIs, CLI behavior, hosted services,
transport/security protocols. Those live in the architecture review and
future PDEPs.

### 1.1 Conformance language

The key words **MUST**, **MUST NOT**, **SHOULD**, **SHOULD NOT**, and **MAY**
are used as defined in RFC 2119.

---

## 2. Package structure

A PortaD package is a directory (or a deterministic ZIP archive of one) with
the extension `.portad` (directory) or `.portad.zip` (archive).

```text
workspace.portad/
├── manifest.json          # REQUIRED — see §3
├── checksums.json         # REQUIRED — see §12
├── workspace.json         # REQUIRED — exactly one workspace entity
├── users.json             # OPTIONAL — one file per entity type
├── teams.json
├── projects.json
├── collections.json
├── pages.json
├── documents/
│   └── *.json             # large document sets MAY be sharded
├── databases.json
├── records/               # large datasets MUST use JSONL shards
│   └── records-00001.jsonl
├── tasks.json
├── comments.json
├── relations.json         # REQUIRED if any relations exist — see §6
├── permissions.json
├── attachments/           # binary payloads, original filenames preserved
│   ├── attachment_01J...pdf
│   └── ...
├── mappings.json          # OPTIONAL — mapping rules applied (§13.3)
├── report.json            # OPTIONAL — last validation/migration report (§15)
└── .portad-ignore         # OPTIONAL — paths excluded from checksums (see §12.2)
```

Rules:

- **2.1 Encoding.** All JSON/JSONL files MUST be UTF-8 encoded, without BOM.
- **2.2 JSON vs JSONL.** Entity files with fewer than 10,000 records MAY be a
  JSON array. Files with 10,000+ records MUST be JSONL (one entity per line,
  newline-terminated) and MUST use the `.jsonl` extension.
- **2.3 Unknown files.** Readers MUST ignore files they do not recognize
  (forward compatibility). Writers MUST NOT place credentials or secrets in
  any package file.
- **2.4 Filenames.** Attachment files SHOULD preserve the original filename;
  where the original name is unsafe, writers MUST substitute
  `<attachment_id>.<ext>` and record the original in metadata (§9).
- **2.5 Directory packages are normative.** ZIP is a transport encoding. On
  extraction the package MUST be byte-identical in content to the directory
  form.

### 2.6 Deterministic ZIP (normative)

To make packages reproducible, a conforming `.portad.zip` MUST:

1. Store entries sorted by full path (byte order, `/` separator).
2. Use a fixed modification time of `1980-01-01T00:00:00Z` for every entry.
3. Use UTF-8 filenames with no extra fields.
4. Apply DEFLATE compression (level SHOULD be fixed by the writer, default 6).
5. Produce the same SHA-256 for identical package content.

---

## 3. Manifest

Exactly one `manifest.json` MUST exist at the package root.

### 3.1 Example

```json
{
  "format": "portad",
  "version": "0.1",
  "created_at": "2026-09-28T12:00:00Z",
  "producer": {
    "tool": "portad",
    "version": "0.1.0"
  },
  "source": {
    "provider": "notion",
    "adapter": "notion@0.1.0"
  },
  "target": null,
  "objects": {
    "pages": 4832,
    "databases": 87,
    "attachments": 2194,
    "relations": 8421
  },
  "checksums": "checksums.json"
}
```

### 3.2 Fields

| Field | Type | Req. | Description |
|---|---|---|---|
| `format` | string | MUST | Always `"portad"`. See §16.3 for legacy handling. |
| `version` | string | MUST | **Spec version** this package conforms to (`"0.1"`). |
| `created_at` | string | MUST | RFC 3339 UTC timestamp (§7). |
| `producer.tool` | string | MUST | Writing tool name (`"portad"`). |
| `producer.version` | string | SHOULD | Semver of the writing tool. |
| `source` | object | MUST | Origin: `provider` (slug) + `adapter` (`name@version`). |
| `target` | object\|null | SHOULD | Set for transform output; `null` for raw exports. |
| `objects` | object | MUST | Per-entity-type counts of entities in the package. |
| `checksums` | string | MUST | Filename of the checksums file (§12), `"checksums.json"`. |
| `spec_compatible` | string[] | MAY | Older spec versions this package is readable as. |

Notes:

- `objects` MUST include a count for **every** entity type present, and MUST
  NOT include types with zero entities.
- Counts MUST match the actual entity files; a mismatch is a **structural**
  validation error (§15.1).
- The manifest MUST NOT contain credentials, tokens, or absolute local paths.

---

## 4. Identifiers and provenance

### 4.1 PortaD ID

Every entity MUST have a package-unique `id`:

```text
<type>_<26-char Crockford base32 ULID>
page_01K3Z8Q9M4T2W7X0B5N6VJH1YA
```

- The `<type>` prefix is the lowercase entity type (§5).
- The suffix is a ULID (RFC-draft, lexicographically sortable).
- IDs MUST be stable across re-exports of unchanged objects **when the source
  adapter can map them deterministically**; otherwise the writer MUST record
  the previous mapping in `mappings.json`.

### 4.2 Source provenance (required on every entity)

```json
"source": {
  "provider": "notion",
  "source_id": "abc123",
  "adapter": "notion@0.1.0",
  "exported_at": "2026-09-28T12:00:00Z"
}
```

| Field | Req. | Description |
|---|---|---|
| `provider` | MUST | Source provider slug (`notion`, `trello`, …). |
| `source_id` | MUST | Provider-native ID — the traceability anchor. |
| `adapter` | SHOULD | `name@version` of the adapter that produced it. |
| `exported_at` | SHOULD | When this entity was exported (§7). |

> **Invariant:** `(provider, source_id)` MUST be preserved on every entity so
> any object can be traced back to its origin platform, and so idempotent
> imports can key on `(source_id, portad_id, target_id)`.

---

## 5. Entity model

### 5.1 Base entity shape

Every entity MUST have:

```json
{
  "id": "page_01K3Z8Q9M4T2W7X0B5N6VJH1YA",
  "type": "page",
  "title": "Project Roadmap",
  "created_at": "2026-09-24T10:00:00Z",
  "updated_at": "2026-09-24T12:00:00Z",
  "source": { "provider": "notion", "source_id": "abc123" }
}
```

| Field | Type | Req. |
|---|---|---|
| `id` | string | MUST (§4.1) |
| `type` | string | MUST — one of §5.2 |
| `title` | string | SHOULD — empty string if the type has no title concept |
| `created_at` | string | MUST (§7) |
| `updated_at` | string | MUST (§7) |
| `source` | object | MUST (§4.2) |
| `parent_id` | string\|null | SHOULD — `null` for roots |
| `metadata` | object | MAY — provider-specific extras, namespaced keys (`"notion:icon"`) |
| `custom_fields` | array | MAY — §10 |

Entities MAY add type-specific fields (§5.3) but MUST NOT remove base fields.

### 5.2 Entity types (v0.1 closed set)

`workspace`, `user`, `team`, `folder`, `project`, `collection`, `page`,
`document`, `database`, `database_record`, `task`, `comment`, `attachment`,
`tag`, `relation`, `custom_field`, `activity`, `permission`,
`external_reference`

Writers MUST NOT invent types outside this set in spec `0.1`. New types
require a PDEP and a minor spec bump. Readers MUST reject packages whose
`version` is greater than the highest they support.

### 5.3 Type-specific requirements

| Type | Required/defining fields |
|---|---|
| `workspace` | exactly one per package; `parent_id` MUST be `null` |
| `user` | `email` SHOULD (redacted if the source redacts); no credentials |
| `team` | `member_ids: string[]` SHOULD |
| `folder`, `project`, `collection`, `page`, `document` | `content` MAY (§8 for pages/documents) |
| `database` | `schema: CustomField[]` MUST |
| `database_record` | `database_id` MUST; `content` MAY (block content of the record) |
| `task` | `status` SHOULD; `assignee_ids[]` MAY; `due_at` MAY |
| `comment` | `parent_id` MUST (the commented-on object); `thread_id` MAY |
| `attachment` | MUST also conform to §9 |
| `tag` | `color` MAY |
| `custom_field` | MUST conform to §10 |
| `activity` | `actor_id`, `target_id`, `action` MUST |
| `permission` | MUST conform to §11 |
| `external_reference` | `url` MUST |

---

## 6. Relationships

Relationships MUST be first-class entities of type `relation` — never buried
inside adapter code or only implied by `parent_id`.

```json
{
  "id": "relation_01K3Z8Q9M4T2W7X0B5N6VJH1YB",
  "type": "relation",
  "from": "task_01K3...H1YA",
  "to": "project_01K3...H1YC",
  "relation_type": "belongs_to",
  "created_at": "2026-09-24T10:00:00Z",
  "updated_at": "2026-09-24T10:00:00Z",
  "source": { "provider": "notion", "source_id": "rel-9" }
}
```

### 6.1 Core relation vocabulary (v0.1)

`belongs_to`, `contains`, `parent_of`, `member_of`, `assigned_to`,
`comments_on`, `attached_to`, `references`, `tags`, `mentions`

Custom types MUST be prefixed `custom:` (e.g. `custom:blocks`). Writers MUST
preserve an unknown source relationship as `references` plus the original type
in `metadata["original_relation_type"]`.

### 6.2 Referential rules

- `from` and `to` MUST reference entity IDs present in the package
  (validation §15.2).
- Dangling relations are **errors**, not warnings.
- Hierarchy (parent/child) is expressed with `parent_id`; cross-links use
  `relation`. Both MUST be representable simultaneously.

---

## 7. Timestamps

- All timestamps MUST be RFC 3339, UTC, `Z` suffix:
  `2026-09-24T10:00:00.000Z`.
- Writers SHOULD emit millisecond precision.
- Unknown source timestamps MUST be omitted (field absent), never zero-filled.
- `updated_at` MUST be ≥ `created_at` when both are present.

---

## 8. Rich text

Block content uses a versioned portable format:

```json
"content": {
  "format": "portad-richtext",
  "value": [
    { "type": "paragraph", "spans": [
        { "text": "See the " },
        { "text": "roadmap", "marks": [{ "type": "link", "href": "https://…" }] },
        { "text": "." } ] },
    { "type": "heading", "level": 2, "spans": [{ "text": "Goals" }] },
    { "type": "image", "attachment_id": "attachment_01K3..." }
  ]
}
```

- **v0.1 block types:** `paragraph`, `heading` (level 1–6), `bulleted_list`,
  `numbered_list`, `quote`, `code` (with `language`), `divider`, `image`
  (MUST reference an `attachment_id` in the package), `table` MAY.
- **Inline marks:** `bold`, `italic`, `strikethrough`, `code`, `link`.
- Plain text MAY be represented as `{"format": "plain", "value": "..."}`.
- Source formats that cannot be represented MUST be preserved in
  `metadata["source_content"]` and the conversion MUST be reported as
  `TRANSFORMED` or `UNSUPPORTED` (§13).

---

## 9. Attachments

```json
{
  "id": "attachment_01K3Z8Q9M4T2W7X0B5N6VJH1YD",
  "type": "attachment",
  "filename": "roadmap.pdf",
  "mime_type": "application/pdf",
  "size": 482901,
  "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "parent_id": "page_01K3...H1YA",
  "download_status": "present",
  "created_at": "2026-09-24T10:00:00Z",
  "updated_at": "2026-09-24T10:00:00Z",
  "source": { "provider": "notion", "source_id": "file-1" }
}
```

| Field | Req. | Description |
|---|---|---|
| `filename` | MUST | Original filename (see §2.4 if sanitized) |
| `mime_type` | MUST | Detected or source-declared |
| `size` | MUST | Byte length of the stored payload |
| `sha256` | MUST | Of the payload bytes (§12) |
| `download_status` | MUST | `present` \| `missing` \| `skipped` \| `failed` |
| `parent_id` | MUST | Owning entity |

- `download_status != "present"` attachments MUST NOT be counted as
  **PRESERVED** in reports.
- Attachment payloads MUST be listed in `checksums.json` (§12).

---

## 10. Custom fields

```json
{
  "id": "custom_field_01K3...",
  "type": "custom_field",
  "name": "Customer Success Status",
  "field_type": "select",
  "options": ["Onboarding", "Active", "At risk"],
  "source": { "provider": "notion", "source_id": "prop-4" }
}
```

`field_type` vocabulary (v0.1): `text`, `number`, `select`, `multi_select`,
`checkbox`, `date`, `url`, `email`, `person`, `relation`, `formula`.

### 10.1 Provider-specific fields

- Adapters MUST map source fields to a neutral field type when a semantically
  equivalent type exists.
- Provider-specific information that has no neutral equivalent MUST be
  retained in `metadata` using namespaced keys, such as `notion:icon`.
- Adapters MUST NOT silently discard source fields or values they can retrieve.
- A source field with no target equivalent MUST be retained in the neutral
  package where available, with its limitation recorded in
  `metadata["unsupported_reason"]`, and reported as `UNSUPPORTED` (§13).
- Unsupported field definitions and their original values MUST be preserved
  separately from the target mapping decision whenever the source provides
  those values.
- If the source provider does not expose a value, the adapter MUST NOT invent
  one. It MUST record the limitation in warnings or compatibility reporting.
- Provider-specific metadata MUST NOT contain credentials, access tokens,
  secrets, or other sensitive authentication material.

### 10.2 Target compatibility

- A source field with no target equivalent MUST be classified as
  `UNSUPPORTED` (§13), with a clear reason.
- A fallback value MUST NOT be reported as `PRESERVED` when the original
  source value cannot be represented.
- A field that is mapped without meaningful semantic loss MAY be classified
  as `PRESERVED`.
- A field whose structure or meaning changes during mapping MUST be
  classified as `TRANSFORMED`.
- Unsupported fields MUST produce a warning in the migration readiness
  report.
- `database.schema` MUST contain the owning database's custom fields,
  including fields that the target cannot represent.

---
## 11. Permissions

```json
{
  "id": "permission_01K3...",
  "type": "permission",
  "subject": "user_01K3...",
  "object": "page_01K3...",
  "role": "editor",
  "access": "edit"
}
```

- `role` and `access` are open strings (providers differ); writers SHOULD use
  the source's own vocabulary and record it in `metadata["source_role"]`.
- Where a provider does not expose permissions, the package MUST omit
  `permissions.json` and report `UNSUPPORTED` for the capability.

---

## 12. Checksums

### 12.1 Format

`checksums.json` is the last file written and MUST contain every other file
in the package:

```json
{
  "algorithm": "sha256",
  "entries": [
    { "path": "attachments/roadmap.pdf", "sha256": "9f86…a08", "bytes": 482901 },
    { "path": "manifest.json", "sha256": "1b16…c42", "bytes": 611 },
    { "path": "pages.json", "sha256": "77ae…9d1", "bytes": 918244 }
  ]
}
```

### 12.2 Rules

- `algorithm` MUST be `sha256` in v0.1.
- `entries` MUST be sorted by `path` (byte order) and cover **every** file in
  the package except `checksums.json` itself.
- Paths MUST be relative POSIX paths (`/` separator), never absolute, never
  containing `..`.
- `.portad-ignore` MAY list files excluded from checksums (e.g. transient
  `report.json` regenerations); excluded paths MUST NOT contain entity data.
- Integrity validation (§15.3) recomputes each hash; any mismatch is an error
  identifying the offending path.
- The ZIP-level hash of a `.portad.zip` SHOULD additionally be recorded in the
  migration report for transport verification.

---

## 13. Compatibility classifications

Every object-level migration outcome MUST be classified as exactly one of:

| Class | Definition |
|---|---|
| **PRESERVED** | The target represents the source information without meaningful semantic loss. |
| **TRANSFORMED** | The information is representable, but its structure changes (e.g. Notion database property → target custom field). |
| **UNSUPPORTED** | The target cannot represent the source feature. Detected **before** migration whenever possible. |
| **FAILED** | PortaD attempted the operation and could not complete it. |

### 13.1 Rules

- Classification MUST be deterministic — derived from documented mapping
  rules, never an opaque score.
- Aggregate percentages in reports MUST be computed from per-object classes.
- `UNSUPPORTED` MUST be reported pre-flight (readiness/compatibility phase),
  not discovered mid-import.
- `FAILED` records MUST carry an error record (§14).

### 13.2 Where they are recorded

- Per object: `compatibility` in transform/import results.
- Per package: `report.json` — counts per class, per entity type.
- Property-level compatibility: `report.json` MAY include a
  `property_compatibility` array for unsupported provider-specific database
  properties. Each entry MUST identify the database, property name and type,
  source and target providers, classification, original source definition,
  and reason for the limitation. These entries use the §13 classification
  vocabulary and are reported separately from object-level counts.
### 13.3 Mappings

Mapping rules are declarative and versioned with the package:

```json
{
  "source": { "provider": "notion", "property": "title" },
  "target": { "entity": "document", "property": "title" },
  "status": "preserved",
  "rule": "exact"
}
```

`status` MUST use the §13 vocabulary. Non-declarative (imputed) mappings MUST
be marked `"inferred": true` and flagged for review — they MUST NOT be applied
silently.

---

## 14. Error semantics

Any recorded failure MUST use this shape:

```json
{
  "code": "RATE_LIMITED",
  "provider": "notion",
  "operation": "export.pages",
  "object_id": "page_01K3...",
  "source_id": "abc123",
  "retryable": true,
  "message": "Provider returned HTTP 429.",
  "attempt": 3,
  "max_attempts": 5
}
```

- `message` MUST NOT contain credentials, tokens, or authorization headers
  (writers MUST run output through redaction).
- `retryable` is authoritative: `true` means the operation MAY be retried
  with backoff; `false` means it requires human intervention.
- `code` SHOULD come from a shared enum; unknown codes MUST be preserved
  verbatim (forward compatibility).

---

## 15. Validation

A conforming validator MUST implement five levels:

| Level | Checks | Failure severity |
|---|---|---|
| **1. Structural** (§15.1) | manifest present/valid, format/version known, filenames, counts match files, UTF-8 | error |
| **2. Referential** (§15.2) | every `parent_id`, `from`/`to`, `database_id`, `attachment_id` resolves | error |
| **3. Integrity** (§15.3) | all `checksums.json` entries recompute correctly | error |
| **4. Compatibility** (§15.4) | package contents vs. target capabilities → §13 classes | warning/error |
| **5. Migration** (§15.5) | post-import: expected objects present in target, counts reconcile | error |

- Levels 1–3 define whether a package is **valid**. Levels 4–5 define whether
  a **migration** is safe/complete.
- A package that passes 1–3 MUST be printable/inspectable by any conforming
  reader regardless of provider.

---

## 16. Versioning and compatibility

### 16.1 Independent versions

```text
CLI / core : 0.4.1      (semver)
Spec       : 0.2        (this document's own track)
Adapters   : 0.3.0      (independent)
```

### 16.2 Compatibility rules

- A package's `version` declares the spec it was written against.
- Readers MUST accept `version` ≤ their own spec version.
- Readers MUST reject (with a clear message) `version` > their own.
- Additive, optional fields are a **minor** change; new required fields or
  entity types are a **major** change.

### 16.3 Legacy `format` values

- `format: "portad"` is the only normative value.
- During 0.x, readers MUST also accept `format: "openexit"` (pre-rename
  builds) with a deprecation warning and offer a manifest rewrite.
- From spec `1.0`, `format: "openexit"` MUST be rejected.

---

## 17. Conformance checklist

A writer is **PortaD v0.1 conformant** if it:

- [ ] Emits `manifest.json` with all MUST fields (§3.2)
- [ ] Uses `<type>_<ULID>` IDs and preserves `source.source_id` (§4)
- [ ] Emits only the v0.1 entity types (§5.2) with base fields intact
- [ ] Represents relationships as `relation` entities (§6)
- [ ] Emits RFC 3339 UTC timestamps (§7)
- [ ] Tags block content as `portad-richtext` or `plain` (§8)
- [ ] Emits attachments with `sha256` + `download_status` (§9)
- [ ] Covers every file in `checksums.json`, sorted, relative paths (§12)
- [ ] Classifies every migrated object as PRESERVED/TRANSFORMED/UNSUPPORTED/FAILED (§13)
- [ ] Redacts credentials from all error records (§14)
- [ ] Places no secrets anywhere in the package (§3.2, §2.3)

A reader is conformant if it implements §15 levels 1–3, honors §16.2 version
gates, and ignores unknown files/types it cannot interpret rather than
crashing.

---

## 18. Open items for v0.2 (candidates)

1. Streaming/chunked JSONL size thresholds (currently a SHOULD/normative split at 10k records).
2. `table` rich-text block finalization.
3. Permission vocabulary normalization across providers.
4. Encrypted packages (at-rest encryption inside the archive).
5. Activity/log schema beyond `actor/target/action`.
6. Soft-delete and tombstone semantics for diff/backup drift.
7. Deterministic re-export ID stability guarantees (§4.1).
