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
