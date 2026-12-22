# Dashboard Known Limitations and Boundary Guarantees

This document records the current functional boundaries and intentional limitations of `portad-dashboard` (Sprint 2 hardening, tracking [Issue #30](https://github.com/IndianjobsTech/portad-dashboard/issues/30)).

## 1. Migration Package Validation (`/migrate`)
- **What the dashboard validates today:**
  - Rejects unsupported file extensions (only `.portad` and `.zip` are accepted).
  - Rejects empty (`0`-byte) files so empty files cannot advance as valid packages.
  - Displays a size warning above `250 MB` recommending local CLI execution.
  - Hosted package checks support uploads up to `25 MB`.
  - Requires explicit confirmation before discarding an in-progress migration configuration.
- **Remaining limitation:**
  - Browser validation inspects file metadata (`name` and `size`) only. The backend worker checks archive structure, required files, manifest fields, and SHA-256 checksums, but full schema validation stays in `PortaD` core (`portad verify`) under [Core Issue #7](https://github.com/IndianjobsTech/PortaD/issues/7).

## 2. Hosted Execution & Job Reconciliation (`/migrate` & `/jobs`)
- **What is enforced today:**
  - Step 4 uploads the package to `POST /api/v1/jobs` for a signed-in user. The backend stores the job in Postgres and the worker validates package structure and checksums.
  - `/jobs` requires sign-in, lists the user's recent jobs, shows queued/running/succeeded/failed states, and polls active jobs.
  - Uploads are limited to `.portad` or `.zip` files and `25 MB`.
- **Remaining limitation:**
  - Hosted workspace import execution is not enabled yet. Jobs only produce a package validation result.
  - Cancel, retry, resume, throttling recovery, and checkpoint reconciliation are not implemented yet. These rely on backend core contracts tracked in [Core Issue #8](https://github.com/IndianjobsTech/PortaD/issues/8) and [Core Issue #9](https://github.com/IndianjobsTech/PortaD/issues/9).

## 3. Authentication (`/account`)
- **What is enforced today:**
  - Email/password sign-in and account creation are supported.
  - GitHub sign-in is supported through Firebase.
  - Validates email format, non-empty credentials, maximum lengths (`254` email / `128` password), and minimum signup password length (`6` characters) client-side before invoking Firebase.
  - Shows friendly errors for invalid credentials, closed or blocked popups, network failures, and missing Firebase config.
  - Falls back safely if the clipboard API is unavailable or restricted.
  - Uses explicit sign-out state locking to prevent duplicate submissions.
- **Remaining limitation:**
  - Sign-in depends on configured `NEXT_PUBLIC_FIREBASE_*` environment variables and enabled Firebase Auth providers.
  - Google sign-in and preview sessions are not included.
  - Without Firebase config, sign-in buttons are disabled.

## 4. Core API Health Checks (`src/lib/api-health.ts`)
- **What is enforced today:**
  - Health checks enforce a bounded `5000 ms` `AbortController` timeout and reject `null`/malformed payloads so a stalled backend cannot freeze polling state.
  - User-facing errors remain sanitized (`friendlyApiError()`) without exposing stack traces or internal URLs.
- **Remaining limitation:**
  - Live dynamic capability fetching requires a reachable `PortaD` API endpoint (`/api/v1/capabilities`); otherwise, `/compatibility` renders the offline fallback catalog (`FALLBACK_ENTRIES`).
