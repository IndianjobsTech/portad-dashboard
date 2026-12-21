# Minimum Neutral Entity Model

**Issue:**#117  
**Parent Issue:**#115  
**Status:** Preliminary — Pending Core Verification  
**Source:** Notion  
**Proposed Target:** Huly  

## 1. Objective

Identify the minimum platform-independent entity set required
for the initial Notion-to-target migration prototype.

The model should preserve essential source information without
depending on the Dashboard, Firebase, or platform-specific
storage implementations.

## 2. Existing Documentation Review

The Dashboard migration documentation identifies pages,
databases, records, attachments and relations as supported
Notion source capabilities.

Comments also appear in the illustrative migration package.

The Dashboard does not execute hosted migrations. Therefore,
its compatibility labels do not establish actual Core adapter
support or successful migration.

## 3. Proposed Minimum Entity Set

| Entity | Purpose | Status |
| --- | --- | --- |
| Page | Represents documents and hierarchical pages | Essential |
| Collection | Represents structured databases | Essential |
| Record | Represents individual collection entries | Essential |
| ContentBlock | Preserves ordered document content | Proposed essential |
| Attachment | Preserves files and media references | Essential |
| Relationship | Preserves connections between entities | Essential |
| Comment | Preserves discussions | Conditional |

Six logical entity categories are proposed for the minimum
prototype. Comment remains conditional.

These categories do not necessarily require separate classes
or storage tables. Existing compatible Core models should
be reused wherever possible.

## 4. Essential Fields

The following fields are preliminary design proposals,
not verified Core contracts.

### Common Fields

| Field | Purpose |
| --- | --- |
| id | Neutral identifier |
| sourceId | Original source identifier |
| sourceSystem | Originating platform |
| sourceScopeId | Source workspace or import scope |
| createdAt | Original creation timestamp, when available |
| updatedAt | Original modification timestamp, when available |
| metadata | Additional source information |

### Entity-Specific Fields

| Entity | Proposed Essential Fields |
| --- | --- |
| Page | title, parentId (optional) |
| Collection | name, schema, parentId (optional) |
| Record | collectionId, properties |
| ContentBlock | ownerId, blockType, content, position, parentBlockId (optional) |
| Attachment | ownerId, fileName, usable file or package reference |
| Relationship | fromEntityId, relationshipType, target identifier or unresolved reference |
| Comment | ownerId, content, authorReference (optional) |

Exact field names, data types, requiredness and validation
rules require Core verification.

## 5. Proposed Relationships

| Source | Relationship | Target | Cardinality |
| --- | --- | --- | --- |
| Page | Contains | Page | One-to-many |
| Page | Contains | Collection | One-to-many |
| Collection | Contains | Record | One-to-many |
| Page | Contains | ContentBlock | One-to-many |
| Record | Contains | ContentBlock | One-to-many |
| ContentBlock | Contains | ContentBlock | One-to-many |
| Page, Record or Block | References | Attachment | Zero-to-many |
| Entity | References | Entity | Many-to-many |
| Page or Block | Has | Comment | Zero-to-many, conditional |

Containment relationships should be distinguished from
ordinary references.

Unresolved references should be retained and reported
rather than silently discarded.

## 6. Notion Source Mapping

| Notion Source | Proposed Neutral Entity |
| --- | --- |
| Standalone page | Page |
| Database or data source | Collection |
| Database entry | Record |
| Paragraph | ContentBlock |
| Heading | ContentBlock |
| List item | ContentBlock |
| Nested block | ContentBlock |
| File or image | Attachment |
| Relation property | Relationship |
| Comment | Comment (conditional) |

Notion database entries may also behave as pages.
The existing Core representation must be reviewed to avoid
duplicate entities for the same source entry.

The mapping remains subject to verification against the
Notion API version and Core adapter implementation.

## 7. Unsupported and Unresolved Fields

The following capabilities require further investigation.

| Capability | Proposed Handling |
| --- | --- |
| Formula properties | Preserve available values and report unsupported expressions |
| Rollup properties | Preserve available values and report unsupported calculations |
| User references | Preserve source references without assuming target identities |
| Permissions | Do not assume equivalent target permissions |
| Unsupported blocks | Preserve available source information and report limitations |
| Missing relation targets | Retain unresolved references |
| Expiring attachment URLs | Require durable references or report unavailable content |
| Comments | Include only after prototype scope is confirmed |

Unsupported data must not be silently discarded.
Any transformation loss should be documented.

## 8. Assumptions and Scope

- The initial source platform is Notion.
- Huly is the proposed target platform.
- The neutral model must remain platform-independent.
- Source identifiers and content ordering should be preserved.
- Existing Core definitions should be reused.
- ContentBlock may be embedded rather than independent.
- Record may be represented as a specialized Page.
- Relationships may be embedded references.
- Comment support remains conditional.
- This document does not modify executable models.

## 9. Pending Core Verification

- [ ] Confirm existing neutral entity definitions.
- [ ] Verify identifier and provenance conventions.
- [ ] Confirm required fields and supported property types.
- [ ] Verify containment and reference relationships.
- [ ] Confirm content block representation.
- [ ] Confirm attachment storage and reference contracts.
- [ ] Verify Notion adapter mappings.
- [ ] Verify Huly target compatibility.
- [ ] Confirm unsupported field handling.
- [ ] Obtain maintainer approval.

## 10. Access Limitation

The Core repository referenced by the Dashboard documentation
is currently inaccessible to the contributor.

Both Git cloning and authenticated browser access returned
repository-not-found errors.

The maintainer authorized preliminary documentation while
Core access remains unresolved.

Consequently, this proposal must not be treated as a verified
implementation contract until the existing Core models and
adapters have been reviewed.

## 11. References

- Issue #117
- Parent Issue #115
- docs/MIGRATION_AND_ADAPTERS.md
- https://github.com/IndianjobsTech/PortaD

## 12. Conclusion

Page, Collection, Record, ContentBlock, Attachment and
Relationship are proposed as the minimum logical entity
categories for the initial migration prototype.

Comment remains a conditional extension.

The proposal provides a foundation for subsequent field
definition, relationship modelling, identifier design,
fixture creation and compatibility testing.

Final acceptance remains subject to Core verification
and maintainer approval.