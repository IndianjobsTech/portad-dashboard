# Work Summary — 22–23 December 2026

Two days of backend foundation, hosted jobs feature work, production hardening, and sprint planning. 13 pull requests (12 merged, 1 open), ~6,600 lines added across `IndianjobsTech/portad-dashboard`.

---

## Day 1 — 22 Dec: Backend Foundation & Hosted Jobs API

Goal: stand up the PostgreSQL backend, deploy it to Railway, and ship the first hosted-jobs vertical slice.

| PR | Title | Impact |
|----|-------|--------|
| [#133](https://github.com/IndianjobsTech/portad-dashboard/pull/133) | feat(backend): PostgreSQL/SQLAlchemy foundation | +622 −2. Engine, session dependency, `PORTAD_DATABASE_URL`, clear 503s on DB errors, 8 unit tests. |
| [#134](https://github.com/IndianjobsTech/portad-dashboard/pull/134) | feat(backend): models, Alembic migrations, database readiness | +1083 −22. `User`/`Workspace`/`WorkspaceMembership` models, migration 0001, partial unique indexes, `/readyz` DB check, 10 tests. |
| [#135](https://github.com/IndianjobsTech/portad-dashboard/pull/135) | feat(backend): Railway deployment + Firebase JSON credentials | +87 −3. `postgres://` → `postgresql+psycopg` normalization, `PORTAD_FIREBASE_CREDENTIALS_JSON`, `PORT`/`PORTAD_HOST` startup. |
| [#136](https://github.com/IndianjobsTech/portad-dashboard/pull/136) | fix(backend): fetch capabilities from Core API | +138 −121. Removed private `portad` Git dep (Railway build broke without Git creds); proxy `/api/v1/capabilities` to live Core API with timeout + payload validation. |
| [#137](https://github.com/IndianjobsTech/portad-dashboard/pull/137) | test(backend): PostgreSQL integration tests | +364 −18. Real-PG tests for schema, constraints, indexes, FK cascade/restrict, Alembic upgrade/downgrade; `PORTAD_TEST_DATABASE_URL` docs. |
| [#138](https://github.com/IndianjobsTech/portad-dashboard/pull/138) | feat(backend): readiness checks and dashboard API URL | +134 −11. `/readyz` checks DB + Firebase Admin + Core API with distinct 503 codes; version on `/healthz`; dashboard default API URL → backend service. |
| [#139](https://github.com/IndianjobsTech/portad-dashboard/pull/139) | Add hosted jobs API, package-check worker, and jobs UI wiring | +1841 −183. The big one: `Job` model + migration 0002, authenticated `POST/GET /api/v1/jobs`, Firebase personal-workspace provisioning on first upload, background worker validating ZIP structure/files/manifest/SHA-256, `/migrate` Step 4 queues a 25 MB package check, `/jobs` lists account jobs with polling/error/retry, CORS `POST`, job API/worker/UI tests. |

**Day-1 result:** deployable backend on Railway with real PostgreSQL, and a working end-to-end hosted package-check pipeline from the dashboard.

---

## Day 2 — 23 Dec: Job Lifecycle, Artifacts, and Production Hardening

Goal: complete the hosted-jobs lifecycle (cancel/retry/resume, workspace artifact), fix deploy blockers, then harden the client for production.

### Job lifecycle & artifacts

| PR | Title | Impact |
|----|-------|--------|
| [#140](https://github.com/IndianjobsTech/portad-dashboard/pull/140) | feat(jobs): cancel, retry, and resume actions | +746 −57. `POST /jobs/{id}/cancel|retry|resume`; worker retries failed checks up to 3 attempts (`attempts`, `attempts_exhausted` migration); `/jobs` UI shows job ID, attempts, action buttons. |
| [#141](https://github.com/IndianjobsTech/portad-dashboard/pull/141) | feat(jobs): Huly workspace import + artifact storage | +783 −76. Worker renders Huly Unified Import Format files and stores a ZIP artifact; `GET /jobs/{id}/artifact` (owner-only); `/jobs` shows workspace file counts + **Download workspace** button; `scripts/smoke-hosted-job.mjs` for signed-in production checks. |

### Deploy & bug fixes

| PR | Title | Impact |
|----|-------|--------|
| [#142](https://github.com/IndianjobsTech/portad-dashboard/pull/142) | fix(backend): install PortaD Core from a vendored wheel | +18 −4. Railway build failed (uv couldn't fetch private GitHub repo) → vendored the 85 KB Core wheel under `backend/vendor`, updated `uv.lock`. |
| [#143](https://github.com/IndianjobsTech/portad-dashboard/pull/143) | fix(jobs): allow retrying a succeeded job | +4 −1. Retry button shown for succeeded jobs when attempts remain, matching backend behavior. |
| [#144](https://github.com/IndianjobsTech/portad-dashboard/pull/144) | fix(jobs): clear old artifacts on requeue and limit uploads | +76 −3. Requeue clears stored artifacts/results; per-user upload rate limit with 429s + configurable settings. |

### Production reachability, CORS, and password reset — PR #145 (open)

**[PR #145](https://github.com/IndianjobsTech/portad-dashboard/pull/145)** — `fix: classify backend reachability errors, widen CORS, add password reset`
Branch: `fix/prod-backend-reachability-cors-password-reset` · +686 −117 · 14 files · all checks green (`web-ci`, CodeQL ×3) · milestone **Sprint 10** · awaiting review.

Production `portad.vishmuka.in` showed an opaque *"Could not reach the backend API"* with no diagnosis. Four fixes:

1. **Jobs client hardening** (`src/lib/jobs.ts`)
   - 15s JSON / 60s transfer timeouts via `AbortController`.
   - On failure, a `no-cors` `/healthz` probe classifies the error: **timeout** vs **unreachable** vs **reachable-but-failing** (messages tailored to each, e.g. *"The backend took too long to respond — retry."*).
   - Single auto-retry (300 ms) for transient network failures on `fetchJobs` only; timeouts never retry.
   - `JobsApiError` gains `network?: boolean` + codes `TIMEOUT`/`NETWORK`; `console.warn` logging with method/path and classification.
   - Tests: 11 failure-path tests (fake-timer timeout, both probe outcomes, retry-once success, no retry on HTTP 500).

2. **Backend CORS** (`settings.py`, `main.py`)
   - `PORTAD_CORS_ALLOW_ORIGINS` (exact list) + `PORTAD_CORS_ALLOW_ORIGIN_REGEX`.
   - Defaults cover any `localhost`/`127.0.0.1` port and `porta-d` Vercel deployments/previews; anchored regex rejects lookalike origins.
   - `test_cors.py` extended: preflight helper + localhost alt ports, Vercel previews, lookalike rejection. Backend: **71 tests passed**.

3. **Forgot password** (`/account`)
   - Firebase `sendPasswordResetEmail` flow: email-only reset form, generic success message (no account enumeration), `auth/user-not-found` treated as success.
   - New friendly errors for `auth/too-many-requests` and `auth/missing-email`; `resetPassword` + `authErrorCode` in `src/lib/auth.ts`.

4. **Docs** — README `## Known limitations` section (sourced from `docs/KNOWN_LIMITATIONS.md`), auth bullet for password reset, backend CORS docs + `.env.example`, password-reset notes in `docs/KNOWN_LIMITATIONS.md`.

**Verification:** `npm test` 162 passed · `npm run lint` clean · `npm run build` success · `pytest backend/tests/unit` 71 passed.

**Deployment note:** production deploys from the `PortaD` repo `web/` — these changes must be synced there to reach production (tracked as Sprint 10 issue #146).

---

## Sprint Planning (23 Dec)

Two milestones created with 10 issues total (each with objective, task checklist, acceptance criteria):

### [Sprint 10 – Production Rollout & Reliability](https://github.com/IndianjobsTech/portad-dashboard/milestone/10) (6 items)
| # | Issue |
|---|-------|
| [#146](https://github.com/IndianjobsTech/portad-dashboard/issues/146) | Sync PR #145 into PortaD `web/` and deploy to production |
| [#147](https://github.com/IndianjobsTech/portad-dashboard/issues/147) | Post-deploy verification: CORS, error classification, password-reset delivery |
| [#148](https://github.com/IndianjobsTech/portad-dashboard/issues/148) | Add backend pytest job to CI (backend tests currently don't run in CI) |
| [#149](https://github.com/IndianjobsTech/portad-dashboard/issues/149) | E2E coverage for the password-reset flow |
| [#150](https://github.com/IndianjobsTech/portad-dashboard/issues/150) | Refresh stale ROADMAP.md to match current implementation |

### [Sprint 11 – Dashboard Feature Implementation](https://github.com/IndianjobsTech/portad-dashboard/milestone/11) (5 items)
| # | Issue |
|---|-------|
| [#151](https://github.com/IndianjobsTech/portad-dashboard/issues/151) | Surface classified job errors with one-click retry on `/jobs` |
| [#152](https://github.com/IndianjobsTech/portad-dashboard/issues/152) | Merge live API capabilities with the bundled compatibility fallback |
| [#153](https://github.com/IndianjobsTech/portad-dashboard/issues/153) | i18n groundwork: next-intl, locale switcher, first locale (es-ES) |
| [#154](https://github.com/IndianjobsTech/portad-dashboard/issues/154) | Hosted import progress transparency on job cards |
| [#155](https://github.com/IndianjobsTech/portad-dashboard/issues/155) | Mobile responsiveness pass for the migration wizard and job cards |

Scope sourced from ROADMAP.md, `docs/KNOWN_LIMITATIONS.md`, and gaps found during this work (e.g. dark mode was listed "in progress" but already ships — corrected via #150).

---

## Totals

- **13 PRs**: 12 merged (#133–#144), 1 open (#145)
- **~6,580 insertions / ~620 deletions**
- Frontend: 162 tests passing, lint clean, build success
- Backend: 71 unit tests passing (plus integration suite behind `PORTAD_TEST_DATABASE_URL`)
- 2 milestones, 10 sprint issues created

## What's Next

1. Get review + merge on [PR #145](https://github.com/IndianjobsTech/portad-dashboard/pull/145), then execute Sprint 10 (#146–#150).
2. Deploy hardening to production via the PortaD repo sync (#146) and verify (#147).
3. Sprint 11 features (#151–#155) once rollout is verified.
