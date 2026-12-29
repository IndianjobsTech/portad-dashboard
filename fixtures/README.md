# Golden fixtures

Public, synthetic datasets only — **never real user data** (Spec §36).

## Notion — `fixtures/notion/basic-workspace/`

Synthetic Notion workspace used by the M3 test suite:

```text
api/                          # canned API responses (httpx MockTransport)
├── search-1.json             # page 1: database + top-level page (has_more)
├── search-2.json             # page 2: record + nested page (terminal)
├── users.json                # bot + person
├── blocks-<page-id>.json     # per-page block children
└── …
```

Covers: pagination, nested pages, database records, select tags, relations,
people, attachments, and unsupported constructs (table block, rollup property).

## Planned (M4+)

```text
fixtures/
└── notion/
    └── basic-workspace/
        ├── pages/
        ├── databases/
        ├── relations/
        ├── comments/
        ├── attachments/
        └── expected.portad/    # golden package for fixture tests
```
## Neutral Entity Model — `fixtures/neutral/minimum-entity-model/`

Representative synthetic examples covering all 19 closed entity types defined in
PortaD Spec v0.1 (§5.2) and portable rich text / plain text content (§8),
validated by `tests/unit/test_neutral_fixtures.py`:

Covers: root `workspace`, `user` (standard and redacted email), `team`, `folder`,
`project`, `collection`, `page` (`portad-richtext`), `document` (`plain`),
`database` (with `custom_field` and `unsupported_custom_field`),
`database_record`, `task`, `comment`, `attachment` (illustrative 0-byte
placeholder metadata with matching empty-file SHA-256), `tag`, `relation`
(core vocabulary and `custom:` extension), `activity`, `permission`, and
`external_reference`.

```text
fixtures/neutral/minimum-entity-model/
└── entities.json   # complete synthetic dataset across all 19 EntityTypes
```
