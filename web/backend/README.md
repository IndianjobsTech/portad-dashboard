# PortaD Backend

FastAPI backend service for the PortaD Dashboard.

## Architecture

- Firebase ID token verification.
- Authenticated user identity endpoint.
- Provider metadata proxy to the PortaD Core API.
- PostgreSQL database foundation with SQLAlchemy engine and session management.
- Alembic migrations and initial User, Workspace, and WorkspaceMembership models.
- Health and readiness endpoints.
- CORS middleware for approved Dashboard origins.
- Request ID middleware.
- Standardized API error responses.

Provider metadata is read from the authoritative PortaD Core API (`/api/v1/capabilities`).

## Prerequisites

- Python 3.14 or later.
- uv 0.12.24 or compatible.

## Installation

Install dependencies using:

```bash
uv sync
```

## Configuration

Settings use the `PORTAD_` environment variable prefix.

| Variable | Purpose |
|---|---|
| `PORTAD_APP_NAME` | Application name |
| `PORTAD_ENVIRONMENT` | Environment name |
| `PORTAD_API_V1_PREFIX` | API version prefix |
| `PORTAD_LOG_LEVEL` | Logging level |
| `PORTAD_HOST` | Bind host (default `127.0.0.1`; use `0.0.0.0` on Railway) |
| `PORT` | Bind port (Railway provides this; local default `8000`) |
| `PORTAD_FIREBASE_PROJECT_ID` | Firebase project ID |
| `PORTAD_FIREBASE_CREDENTIALS_PATH` | Firebase credentials file path |
| `PORTAD_FIREBASE_CREDENTIALS_JSON` | Firebase service account JSON string (for hosted deployments) |
| `PORTAD_DATABASE_URL` | PostgreSQL connection URL (for example `postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE`) |
| `PORTAD_DATABASE_POOL_SIZE` | Database connection pool size (default `5`) |
| `PORTAD_DATABASE_MAX_OVERFLOW` | Extra database connections above the pool size (default `10`) |
| `PORTAD_CORE_API_URL` | PortaD Core API base URL (default `https://portad-production.up.railway.app`) |

Firebase authentication uses Application Default Credentials when an explicit credentials path is not configured.

Database credentials must be set through environment variables. Do not commit credentials or connection strings to the repository.

If a credentials file path is provided, the Backend uses that service account credential instead.

Never commit service account keys, tokens, or other secrets.

## CORS Configuration

The Backend currently allows browser requests from these origins:

- `http://localhost:3000`
- `https://portad.vishmuka.in`

CORS does not allow credentials, permits GET and OPTIONS methods, and allows the Authorization and Content-Type headers for these explicitly configured origins.

Additional Dashboard origins must be explicitly added to the Backend configuration.

## Run the Backend

Start the development server:

```bash
uv run portad-backend
```

The server runs at:

http://127.0.0.1:8000

Interactive API documentation is available at:

http://127.0.0.1:8000/docs

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/healthz` | Health check |
| GET | `/readyz` | Readiness check |
| GET | `/api/v1/me` | Verified Firebase user identity |
| GET | `/api/v1/capabilities` | Provider metadata from Core |

The `/api/v1/me` endpoint requires a valid Firebase ID token in the Authorization header:

```http
Authorization: Bearer <firebase-id-token>
```

Firebase ID tokens are verified with revocation checking enabled.

### Health Check

`GET /healthz`

Successful response:

```json
{
  "status": "ok",
  "service": "portad-backend"
}
```

### Readiness Check

`GET /readyz`

Successful response:

```json
{
  "status": "ready",
  "service": "portad-backend"
}
```

`/healthz` reports process liveness only. `/readyz` checks database connectivity, Firebase Admin initialization, and the PortaD Core API health endpoint. It returns `503` with a specific error code when a dependency is missing or unreachable.

## Database Schema

The initial migration creates three tables:

- `users`: UUID primary key, unique `firebase_uid`, optional profile fields, status, and timestamps.
- `workspaces`: UUID primary key, unique active slug, owner link, `personal` or `organization` type, status, and soft-delete timestamp. A partial unique index allows only one active personal workspace per user.
- `workspace_memberships`: UUID primary key, workspace and user links, role (`owner`, `admin`, `member`, `viewer`), status, and timestamps. A unique constraint blocks duplicate workspace/user membership rows.

## Local Database Setup

1. Start a local PostgreSQL instance. Example with Docker:

```bash
docker run --name portad-postgres \
  -e POSTGRES_USER=portad \
  -e POSTGRES_PASSWORD=portad \
  -e POSTGRES_DB=portad \
  -p 5432:5432 \
  -d postgres:17
```

2. Copy the safe placeholder template and replace values for your local setup:

```bash
cp .env.example .env
```

3. Apply database migrations:

```bash
uv run alembic upgrade head
```

4. Check the current migration state or roll back one revision:

```bash
uv run alembic current
uv run alembic downgrade -1
```

If `PORTAD_DATABASE_URL` is missing or invalid, the backend returns a clear configuration error. If the database cannot be reached, it returns a `DATABASE_UNAVAILABLE` error without exposing credentials or connection details. Unit tests use a temporary SQLite database. Integration tests use a dedicated PostgreSQL test database.

Run integration tests against a dedicated PostgreSQL test database:

```bash
PORTAD_TEST_DATABASE_URL="postgresql+psycopg://USER:PASSWORD@HOST:5432/portad_test" \
  uv run pytest tests/integration -q
```

Do not point `PORTAD_TEST_DATABASE_URL` at a production database with real data. The integration suite drops and truncates application tables in that test database and creates a temporary database for migration upgrade/downgrade checks.

## Testing

Run unit tests:

```bash
uv run pytest
```

Run lint checks:

```bash
uv run ruff check .
```

Verify formatting:

```bash
uv run ruff format --check .
```

## Current Implementation Status

Implemented locally:

- Backend foundation and FastAPI application.
- Firebase ID token verification.
- Authenticated user identity endpoint.
- Health and readiness endpoints.
- CORS middleware.
- Standardized API error handling.
- Request ID middleware.
- Provider metadata proxy to the PortaD Core API.
- PostgreSQL database foundation with SQLAlchemy engine, session dependency, connection checks, and clear database errors.
- Alembic configuration and initial migration for users, workspaces, and workspace memberships.
- Readiness check verifies the database connection.

## Limitations

- Firebase authentication tests use mocked token verification.
- Live Firebase integration has not yet been verified.
- Production deployment has not yet been completed.
- Readiness checks database connectivity, Firebase Admin initialization, and Core API reachability.
- `/api/v1/capabilities` depends on the Core API and returns `503` when Core is unreachable.
- Unit tests use SQLite. Integration tests require a dedicated PostgreSQL database; they are skipped when `PORTAD_TEST_DATABASE_URL` is not set.
- Workspace/user CRUD endpoints, RBAC, invitations, audit events, package management, provider connections, and hosted migration jobs are future implementation work.
