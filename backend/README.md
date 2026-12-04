# VoterGuard Backend

Offline-first **reviewer-support** platform API for authorized reviewers screening voter-registration photos and records.

## Governance (enforced in code and wording)

- No facial recognition. No identification of people. No fraud or misconduct determinations. No final decisions.
- All findings are advisory; similarity is **not** identity. Human review is mandatory; every decision needs notes.
- Responses carry an advisory `notice`; AI output passes a governance filter and is stored with its limitations.
- GPS coordinates in image metadata are never extracted or stored (only their presence is flagged).

## Stack

FastAPI, Python 3.12+, SQLAlchemy 2, Alembic, Pydantic v2, JWT (access + rotating refresh), SQLite (WAL), Pytest, Docker.
Turso/libSQL-ready via `DATABASE_URL` (install `sqlalchemy-libsql`). AI via adapter to a private Hugging Face service fronting Smaug (no weights packaged).

## Quick start

```bash
cp .env.example .env            # set JWT_SECRET, BOOTSTRAP_ADMIN_*
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload   # http://localhost:8000/docs
pytest
```

Docker (persistent SQLite + asset storage in the `voterguard_data` volume; migrations run on start):

```bash
cp .env.example .env && docker compose up --build -d
curl localhost:8000/health/ready
```

On first start, if `users` is empty and `BOOTSTRAP_ADMIN_EMAIL/PASSWORD` are set, an administrator is created.
RBAC roles and permissions are seeded idempotently at every startup.

## Layout

```
app/
  main.py          app factory, request-id/security-header middleware, health endpoints
  core/            config, security (scrypt, JWT), permissions (RBAC catalogue), logging, errors
  database/        base.py, session.py (SQLite PRAGMAs: foreign_keys, WAL, busy_timeout)
  models/          SQLAlchemy models, 1:1 with alembic/sql/0001_initial.sql
  schemas/         Pydantic v2 models (extra="forbid" on inputs)
  repositories/    data access
  services/        business logic (screening, reviews, cases, sync, AI adapter, audit, ...)
  routers/         /api/v1 endpoints + deps (auth, require(permission))
alembic/           env.py, versions/0001 (applies the approved SQL verbatim)
tests/             pytest suite (auth, RBAC, assets, analyses, references, screening, reviews, cases,
                   audit, security, sync, AI, settings, schema parity)
```

## Authentication and authorization

`POST /auth/login`, `POST /auth/refresh` (rotation; reuse of a rotated token revokes all sessions and raises a Critical
security event), `POST /auth/logout`, `GET /auth/session`. Access tokens carry only user + session ids; roles and
permissions are **always resolved server-side** on every request. Repeated failed logins throttle (429).
`user_roles.jurisdiction_scope` stores `*` for unrestricted roles; scoped users only see references, matches, cases and
sync changes within their jurisdictions.

| Role | Capabilities |
|---|---|
| Viewer | read-only (analyses, references, matches, reviews, cases, dashboard, reports) |
| Reviewer | + upload, analyze, screen, AI assessment, record decisions, case notes, sync |
| Senior Reviewer | + overrides, escalations, reference create/update, raw AI responses, case evidence |
| Investigator | viewer + upload/analyze/screen, escalate, create/update cases, notes, evidence, audit read, sync |
| Administrator | everything, incl. users, settings, security events, reference archive |

## Endpoints (`/api/v1`)

- **auth**: login, refresh, logout, session
- **assets**: `POST /assets`, `GET /assets/{id}`, `GET /assets/{id}/content` (JPEG/PNG/WebP, magic-byte + MIME check, 12 MB, SHA-256, protected storage)
- **analyses**: `POST|GET /analyses`, `GET|PATCH /analyses/{id}`, `POST|GET /analyses/{id}/ai-assessments` (hashes, dHash `dhash-64-v1`, quality, checks, findings, timeline are server-generated only)
- **references**: `POST|GET /references`, `GET|PATCH|DELETE /references/{id}` (DELETE is a soft delete to `Archived`)
- **screening / matches**: `POST /screening`, `GET /matches`, `GET /matches/{id}` (exact SHA-256 + dHash Hamming similarity)
- **reviews**: `GET /reviews/queue`, `POST|GET /matches/{id}/reviews`, `POST /matches/{id}/overrides`, `POST /matches/{id}/escalations` (append-only history)
- **cases**: `POST|GET /cases`, `GET|PATCH /cases/{id}`, `POST /cases/{id}/notes`, `POST /cases/{id}/evidence`, `GET /cases/{id}/events`
- **audit**: `GET /audit/events` (append-only; ORM blocks updates/deletes)
- **security**: `GET /security/events`, `POST /security/events/{id}/acknowledgements`
- **sync**: `POST /sync/batch`, `GET /sync/changes`, `GET /sync/status`, `POST /sync/resolve`
- also: `users`, `settings`, `dashboard/summary`, `reports/*`, `GET /health/live`, `GET /health/ready`

Pagination: `limit`/`offset`, returns `{items,total,limit,offset}`. Errors: `{"error":{"code","message","request_id","details?"}}`.

## Sync semantics

- Clients send `X-Client-Id` / `client_id`; devices are bound to one user and can be revoked (`sync_devices.is_revoked`).
- `POST /sync/batch` (up to 100 ops): each op has an `idempotency_key`; replays return the stored receipt (`replayed: true`).
  Offline writes supported: `analysis.update`, `case.update`, `case_note.create`, `review.create`. Server-generated artefacts
  (analyses, hashes, matches) can never be created through sync. Permissions are re-checked per operation.
- Optimistic concurrency via `base_version`; mismatches return `status: "conflict"` with `server_state`. Resolve with
  `POST /sync/resolve` (`keep_server` or `apply_client`).
- `GET /sync/changes?cursor=` returns analyses, references, matches and cases ordered by `(updated_at, id)`; the opaque
  cursor encodes the last pair, so pulls are stable and resumable.

## AI integration

`Frontend -> FastAPI -> private Hugging Face service -> Smaug`. Configure `AI_ENABLED`, `AI_SERVICE_URL`,
`AI_SERVICE_TOKEN` (server-side only, never returned). Each call persists provider, model version, confidence (with
semantics), assessment, limitations, processing time and the raw response (raw visible only with `ai:read_raw`).
If disabled or unreachable the record is stored as `unavailable` / `failed`. Provider text containing identity or
fraud language is withheld by the governance filter.

## Settings

`screening.max_hamming_distance` (default 10), `screening.max_candidates`, `ai.enabled`, `review.require_notes`
(cannot be disabled).

## Production notes

Set a strong `JWT_SECRET` (startup refuses defaults when `ENVIRONMENT=production`), run behind TLS, back up `/data`,
and add a shared rate limiter in front of `/auth/login`. SQLite runs in WAL mode; use a single writer container.
