# PortaD Pending Work Report

**Date:** 22 December 2026  
**Repos reviewed:** `IndianjobsTech/portad-dashboard` and `IndianjobsTech/PortaD`  
**Live checks:** `https://portad.vishmuka.in`, `https://portad-production.up.railway.app`, and `https://portad-backend-production.up.railway.app`

## 1. Current State

Done and working:

- Public dashboard is live on Vercel from PortaD `web/`.
- Routes exist: `/`, `/migrate`, `/compatibility`, `/jobs`, `/account`.
- `/account` supports email/password sign-in, account creation, and GitHub sign-in.
- Google sign-in and preview sessions are intentionally removed.
- `/migrate` checks file type and size and shows local CLI steps.
- `/compatibility` loads live provider data from the Railway API and has an offline fallback.
- Railway serves Core API `/healthz` and `/api/v1/capabilities`.
- Dashboard unit, lint, and build checks pass (141 unit tests). Playwright specs were updated for the hosted package check flow.
- Backend has a PostgreSQL/SQLAlchemy foundation, Alembic migrations, User/Workspace/WorkspaceMembership/Job models, and a `/readyz` check for database, Firebase Admin, and Core API.
- Backend tests: 57 passed, 8 skipped (PostgreSQL integration tests when no test DB URL is set). PortaD core CI is green on `main` (Ruff, mypy, 220 pytest tests).
- Hosted job API is implemented: `POST /api/v1/jobs`, `GET /api/v1/jobs`, `GET /api/v1/jobs/{id}`. A background worker validates `.portad` packages (ZIP structure, required files, manifest fields, SHA-256 checksums).
- `/migrate` Step 4 queues a hosted package check for signed-in users; `/jobs` lists real jobs with loading, empty, active, success, failure, and retry states.
- Backend is deployed on Railway at `https://portad-backend-production.up.railway.app`.
- Live checks passed: `/healthz`, `/readyz`, `/api/v1/capabilities`, and `/api/v1/me` with a real Firebase token.
- Railway PostgreSQL migration ran during deploy.
- PostgreSQL integration tests pass against a dedicated Railway test database (8 tests).

**Main product gap:** Hosted jobs validate packages and render Huly workspace import files for download. They do not push data into a hosted Huly account yet. Cancel, retry, and resume work in the backend and `/jobs` page.

## 2. P0 — Must Complete Before Hosted Product Works

### 2.1 Hosted migration jobs

Current state:

- `/migrate` Step 4 uploads a package to `POST /api/v1/jobs` for signed-in users.
- `/jobs` requires sign-in, lists real jobs, shows status/progress/errors, and polls active jobs every 3 seconds.
- Backend has `jobs` table/migration, create/list/get APIs, and a worker that validates package structure and checksums.
- Backend has cancel, retry, and resume APIs: `POST /api/v1/jobs/{id}/cancel`, `/retry`, and `/resume`. `/jobs` shows the matching buttons.
- The worker tries up to 3 attempts for a failed package check. Exhausted jobs stay failed and reject retry and resume with `409`.
- Cancelled jobs are stored as `failed` with `stage = "cancelled"`. Resume queues them again.
- The worker validates packages with PortaD Core and renders the Huly Unified Import Format workspace files. The generated workspace ZIP is stored with the job and downloaded from `GET /api/v1/jobs/{id}/artifact` or the `/jobs` page.
- Jobs run the Core package validation (structural, referential, and integrity checks) before the import step.

Still pending:

- Push generated workspace files into a remote target account when Core adds a hosted runner contract.
- Persist object-level job checkpoints in Postgres and add a package retention policy.
- Related items: PortaD Core issues #8 and #9.

### 2.2 Connect the dashboard to the deployed backend

Current state:

- Railway service `portad-backend` runs from `PortaD` `web/backend`.
- Firebase credentials and PostgreSQL settings use cross-service references.
- Dashboard default `NEXT_PUBLIC_API_URL` and Vercel env point to `https://portad-backend-production.up.railway.app`.
- `/readyz` checks PostgreSQL, Firebase Admin, and Core API and returns check details.
- `/api/v1/me` returned 200 with a real Firebase ID token; `/api/v1/capabilities` proxies Core API.
- Verify backend auto-deploy on `PortaD` pushes again after the jobs merge.

### 2.3 Database and workspace foundation

Current state:

- PostgreSQL service exists on Railway.
- Backend has SQLAlchemy engine, session management, connection checks, and clear database errors (Dashboard issue #109).
- Backend has Alembic config and an initial migration for users, workspaces, and workspace memberships.
- Models include unique Firebase UID, unique active workspace slug, one active personal workspace per user, role checks, and membership uniqueness.
- `/readyz` checks database connectivity.
- Backend unit tests pass against SQLite.
- Backend integration tests pass against real PostgreSQL (8 tests).
- Migrations ran on Railway PostgreSQL.

Pending work:

- Add workspace/user CRUD endpoints, Firebase-to-user provisioning, RBAC, invitations, and audit events.
- Add package and job tables with proper ownership and access rules.

### 2.4 Fix CI and deployment automation

Pending work:

- PortaD core CI is green on `main`; the 3 reported tests pass locally (220 pytest tests passed). Root Ruff now excludes `web/`.
- Railway backend auto-deploy from PortaD `main` was verified on the backend readiness merge.
- Still pending: disable GitHub Pages in repository settings, add a post-deploy smoke check for Vercel pages and Railway endpoints, and re-verify after the jobs merge.

### 2.5 Reconcile provider catalog

Current state:

- Live Core API returns 5 providers: Asana (planned source), ClickUp (planned source), Huly (implemented target), Notion (implemented source), Trello (planned source).
- The wizard still shows "Fixtures demo" and a planned "Notion" target. It does not show Asana.
- The offline fallback catalog also contains "Fixtures demo" and "Notion target".

Pending work:

- Use Core's provider registry as the single source of truth.
- Align wizard sources, wizard targets, compatibility fallback, and docs with Core.
- Add a last-verified date or version to the compatibility data.

## 3. P1 — Needed for Stable Production

### 3.1 Package integrity validation

- Current browser check only inspects file name and size.
- Add server-side checks for archive structure, `manifest.json`, schema, and checksums.
- Keep authoritative verification in Core (`portad verify`).
- Show clear errors for corrupt, empty, oversized, or unsupported packages.

### 3.2 Auth and backend session wiring

- Call `/api/v1/me` from the dashboard after sign-in and show backend identity.
- Test real production sign-up and sign-in for both email/password and GitHub.
- Confirm Firebase email/password and GitHub providers are enabled in the Firebase console.
- Decide whether email verification and password reset are required for release.
- Confirm tokens are never stored in logs, URLs, or persistent browser storage.
- Account page still only displays the Firebase ID token; it does not confirm backend identity yet.

### 3.3 Jobs page complete states

- `/jobs` now shows source, target, package, status, progress, timestamps, message, error, validation result, workspace file counts, and an artifact download button.
- Job cards show the job ID and attempt count. Users can cancel queued/running jobs, retry failed jobs, and resume cancelled jobs.
- Still pending: partial import states after the import runner exists.
- Timeout/offline errors are mapped to clear messages; add dedicated tests for polling timeouts if needed.

### 3.4 Backend operational readiness

- `/readyz` now covers database, Firebase Admin, and Core API.
- Still pending: structured logs, request ID checks, and error tests for new endpoints.
- Verify CORS for production and fallback Vercel domains.
- Upload limits exist (25 MB). Job creation has a per-user rate limit (10 uploads per 10 minutes, configurable).
- Add backup and recovery instructions for Postgres.

### 3.5 Controlled pilot and release evidence

Sprint 5 task #89 is checked, but Sprint 6 and Sprint 7 items remain open.

- Run the agreed pilot in a controlled environment.
- Triage findings by severity and link fixes to PRs and tests.
- Complete security/privacy review, dependency audit, and git-history secret scan.
- Verify all user claims match tested behavior and known limitations.
- Record the release commit, test evidence, residual risks, recovery owner, and approvers.
- Record the final decision: GO, LIMITED PILOT, or NO-GO.
- Related items: Dashboard issues #33, #34, #35, #36 and PortaD issue #12.

### 3.6 Documentation cleanup

- `README.md` page table still says account auth wiring is pending Firebase web config.
- `.env.example` still mentions a browser-local preview session fallback; that feature is removed.
- `ROADMAP.md` has old dates and statuses; update it to match current work.
- Document live backend endpoints, current limitations, and the exact deployment path.

## 4. P2 — Planned Product Improvements (After MVP)

- Analytics dashboard for migration trends (private).
- Internationalization: Spanish, German, Japanese, locale switcher, RTL support.
- PWA/offline support.
- Scheduled migrations.
- Dry-run preview mode.
- Migration templates and presets.
- Audit logs and history.
- Bulk operations.
- Custom branding for self-hosted instances.
- More adapters after Core supports them: Trello, ClickUp, Asana, Google Sheets, Airtable, Linear, Monday.com.
- Shared neutral entity model and relationship standards (Dashboard issues #115–#128).

## 5. Recommended Order

1. Deploy the dashboard backend and add the Postgres foundation.
2. Fix PortaD CI and enable Railway auto-deploy.
3. Build the job API, worker, and database job model.
4. Wire `/migrate` Step 4 and `/jobs` to real jobs.
5. Reconcile provider lists with Core.
6. Add server-side package validation and verify auth against `/api/v1/me`.
7. Run the controlled pilot and record the release decision.
8. Start P2 roadmap work only after the hosted migration flow is stable.

## 6. Exit Criteria for "Product Complete"

- A user can sign in with email/password or GitHub.
- The backend verifies the user at `/api/v1/me`.
- A user can upload a package and start a hosted migration.
- The user can see live job status, errors, cancellation, and retry.
- Jobs are stored per user and workspace in PostgreSQL.
- Compatibility data matches Core's provider registry.
- Dashboard and Core CI pass, and Railway auto-deploys from PortaD `main`.
- Vercel and Railway post-deploy checks pass.
- The pilot and final go/no-go decision are recorded with evidence.
