# Python OAuth2 Auth Server — Scaffold Design

**Date:** 2026-05-11
**Status:** Approved (pending spec review)
**Scope:** Skeleton + working OAuth2 endpoints. No automated test suite.

---

## 1. Goals

Stand up a multi-tenant OAuth 2.0 + OpenID-Connect-style authorization server
that implements the flows already documented in `api.md`:

- `GET /.well-known/openid-configuration`
- `GET /.well-known/jwks`
- `POST /connect/token` with grant types `password`, `client_credentials`,
  `refresh_token`, and the custom `ticket_exchange`
- `POST /api/v1/sso/generate-ticket`

The server is functional on first `docker compose up`: migrations run, default
tenant/admin/client are seeded from environment variables, and an HTTP request
can obtain a token without further manual setup.

## 2. Non-goals

- No automated test suite in this scaffold.
- No admin CRUD API in this scaffold.
- No `/connect/introspect` or `/connect/revoke` endpoints.
- No UI / consent screens. All grants are non-interactive.
- No support for `authorization_code` / PKCE / `device_code` grants.
- No federation, IdP brokering, or social login.
- No per-tenant signing keys (deferred; design assumes a global RS256 key).

## 3. Stack

| Concern | Choice |
|---|---|
| Language | Python **3.14** |
| Package / venv mgr | **uv** |
| Web framework | **FastAPI** |
| ASGI server | **uvicorn** |
| DB | **PostgreSQL 16** |
| ORM | **SQLAlchemy 2.x** async (asyncpg driver) |
| Migrations | **Alembic** (async env) |
| OAuth library | **Authlib** (`AuthorizationServer` + custom grant classes) |
| Password hashing | **Argon2id** via passlib + argon2-cffi |
| Logging | **structlog** primary + **loguru** sink |
| Rate limit | Custom **PostgreSQL token-bucket** (no Redis) |
| CORS | `fastapi.middleware.cors.CORSMiddleware` |
| API versioning | URL path `/api/v1/...` (OAuth/discovery endpoints unversioned) |
| Container | Docker multi-stage (uv builder + python:3.14-slim runtime) |
| Orchestration | docker compose (api + postgres) |
| CI | GitHub Actions: lint, type-check, alembic drift, pip-audit, GHCR push |

## 4. Architecture overview

Hybrid Clean + Vertical Slice + CQRS.

- `src/app/core/` — shared cross-cutting infrastructure. No business rules.
- `src/app/features/<feature>/` — vertical slices. Each slice has its own
  `api/`, `application/{commands,queries,handlers}/`, `domain/`,
  `infrastructure/`.
- A light in-process **mediator** dispatches Command / Query objects to
  handlers through a pipeline (logging → tenant-required-check → validation →
  unit-of-work → handler). No external broker; pure Python registry.

### 4.1 Directory layout

```
python-auth-server/
├── pyproject.toml
├── uv.lock
├── .python-version              # 3.14
├── .env.example
├── .dockerignore
├── .gitignore
├── README.md
├── api.md                       # existing
├── Dockerfile
├── docker-compose.yml
├── docker-compose.override.yml  # dev: reload + bind-mount
├── alembic.ini
├── migrations/
│   ├── env.py                   # async engine, autogenerate-aware
│   ├── script.py.mako
│   └── versions/
│       └── 0001_initial.py
├── .github/workflows/
│   ├── ci.yml
│   └── release.yml
├── docs/superpowers/specs/
└── src/app/
    ├── __init__.py
    ├── main.py                  # FastAPI factory + lifespan
    ├── settings.py              # pydantic-settings
    ├── core/
    │   ├── db/                  # engine, session, Base, tenancy SQLA event hook
    │   ├── logging/             # structlog config + loguru sink
    │   ├── security/            # password hash, JWT sign/verify, JWKS store, client_auth
    │   ├── tenancy/             # TenantContext, middleware, resolver
    │   ├── mediator/            # Command/Query base, Handler registry, pipeline
    │   ├── ratelimit/           # PG token-bucket + FastAPI dependency
    │   ├── middleware/          # request_id, cors, error_handler, tenant
    │   ├── errors/              # AppError hierarchy + RFC 7807 + OAuth error formatters
    │   ├── openapi/             # custom schema, tags, security schemes
    │   └── versioning/          # /api/v1 router factory
    └── features/
        ├── tenants/             # tenant entity, lookups
        ├── users/               # user entity, password set/verify
        ├── clients/             # OAuth client registration
        ├── auth/
        │   ├── api/             # /connect/token, /.well-known/*
        │   ├── application/
        │   │   ├── commands/    # IssueTokenCommand, RotateRefreshCommand
        │   │   ├── queries/     # DiscoveryQuery, JwksQuery
        │   │   └── grants/      # PasswordGrant, ClientCredentialsGrant,
        │   │                    #   RefreshGrant, TicketExchangeGrant
        │   ├── domain/          # AccessToken, RefreshToken, Scope value objs
        │   └── infrastructure/  # AuthlibServer wire-up, repo impls
        └── sso/
            ├── api/             # /api/v1/sso/generate-ticket
            ├── application/     # GenerateTicketCommand
            └── domain/          # SsoTicket entity
```

## 5. Multi-tenancy

**Model:** shared database, shared schema, `tenant_id` column on every
tenant-scoped table.

**Resolution order on each request:**

1. `x-tenant-id` header (slug). Looked up against `tenants.slug`. Result
   cached in process (LRU, 60s TTL).
2. If absent and `Authorization: Bearer <jwt>` is present, the `tenant_id`
   claim of the JWT is used as fallback. The token's signature is verified
   later by the auth dependency; the middleware uses the claim only after
   verifying it points to an active tenant.

**Exempt routes (tenant header not required):**

- `GET /health`, `GET /ready`
- `GET /.well-known/openid-configuration`
- `GET /.well-known/jwks`
- `POST /connect/token` — enforcement is pushed into each grant class:
  - `password`, `client_credentials`, `refresh_token` require the header.
  - `ticket_exchange` derives the tenant from the `sso_tickets` row.

**Enforcement in data access:**

- `core/db/Base` provides a `TenantScoped` mixin (`tenant_id: Mapped[UUID]`).
- A `before_compile` SQLAlchemy event injects `WHERE tenant_id = :ctx` on
  `Select` / `Update` / `Delete` against any `TenantScoped` entity when the
  statement does not already filter on `tenant_id`. The value comes from a
  context variable set by the tenant middleware. If unset and the query
  targets a `TenantScoped` entity, the hook raises `MissingTenantContext`.
- A `before_insert` hook sets `tenant_id` from the contextvar if the instance
  does not have one assigned.

## 6. Data model

All primary keys are UUID v7 (time-ordered). All timestamps are `TIMESTAMPTZ`.
`updated_at` is maintained by a Postgres trigger on each `tenant_id`-bearing
table.

### tenants
| col | type | notes |
|---|---|---|
| `id` | UUID | PK |
| `slug` | TEXT | UNIQUE, matches `x-tenant-id` header |
| `name` | TEXT | |
| `is_active` | BOOL | default TRUE |
| `created_at`, `updated_at` | TIMESTAMPTZ | |

### signing_keys (global, no `tenant_id`)
| col | type | notes |
|---|---|---|
| `id` | UUID | PK |
| `kid` | TEXT | UNIQUE |
| `algorithm` | TEXT | default `'RS256'` |
| `public_jwk` | JSONB | public-only; private comes from env |
| `is_active` | BOOL | |
| `created_at`, `retired_at` | TIMESTAMPTZ | |

### scopes
| col | type | notes |
|---|---|---|
| `id` | UUID | PK |
| `tenant_id` | UUID | FK `tenants(id)` |
| `name` | TEXT | e.g. `openid`, `offline_access`, `cms:manage` |
| `description` | TEXT | |
| | | UNIQUE `(tenant_id, name)` |

### users
| col | type | notes |
|---|---|---|
| `id` | UUID | PK |
| `tenant_id` | UUID | FK `tenants(id)` |
| `email` | CITEXT | |
| `password_hash` | TEXT | argon2id |
| `is_active` | BOOL | default TRUE |
| `metadata` | JSONB | default `'{}'` |
| `created_at`, `updated_at` | TIMESTAMPTZ | |
| | | UNIQUE `(tenant_id, email)` |

### oauth_clients
| col | type | notes |
|---|---|---|
| `id` | UUID | PK |
| `tenant_id` | UUID | FK `tenants(id)` |
| `client_id` | TEXT | |
| `client_secret_hash` | TEXT | argon2id; NULL for public clients |
| `client_name` | TEXT | |
| `grant_types` | TEXT[] | subset of supported grants |
| `allowed_scopes` | TEXT[] | |
| `token_endpoint_auth_method` | TEXT | `client_secret_post` / `client_secret_basic` / `private_key_jwt` |
| `jwks` | JSONB | for `private_key_jwt` clients |
| `is_active` | BOOL | default TRUE |
| `created_at`, `updated_at` | TIMESTAMPTZ | |
| | | UNIQUE `(tenant_id, client_id)` |

### refresh_tokens
| col | type | notes |
|---|---|---|
| `id` | UUID | PK |
| `tenant_id` | UUID | FK `tenants(id)` |
| `user_id` | UUID | FK `users(id)`, NULL for client_credentials |
| `client_id` | UUID | FK `oauth_clients(id)` |
| `token_hash` | TEXT | SHA-256 of the opaque token |
| `scopes` | TEXT[] | |
| `parent_id` | UUID | FK `refresh_tokens(id)` (rotation chain) |
| `expires_at` | TIMESTAMPTZ | |
| `revoked_at` | TIMESTAMPTZ | |
| `created_at` | TIMESTAMPTZ | |
| | | UNIQUE `(tenant_id, token_hash)` |
| | | INDEX `(expires_at) WHERE revoked_at IS NULL` |

### sso_tickets
| col | type | notes |
|---|---|---|
| `id` | UUID | PK |
| `ticket` | TEXT | UNIQUE globally (32-byte hex, 256 bits entropy) |
| `tenant_id` | UUID | FK `tenants(id)`, audit + token-claim source |
| `user_id` | UUID | FK `users(id)` |
| `issuing_client_id` | UUID | FK `oauth_clients(id)` |
| `expires_at` | TIMESTAMPTZ | |
| `consumed_at` | TIMESTAMPTZ | |
| `created_at` | TIMESTAMPTZ | |
| | | INDEX `(expires_at) WHERE consumed_at IS NULL` |

### rate_limit_buckets
| col | type | notes |
|---|---|---|
| `id` | UUID | PK |
| `bucket_key` | TEXT | UNIQUE, e.g. `token:tenant=...:ip=...` |
| `tokens` | DOUBLE PRECISION | current token balance |
| `last_refill` | TIMESTAMPTZ | |
| `capacity` | INTEGER | |
| `refill_per_sec` | DOUBLE PRECISION | |

## 7. Request lifecycle

Middleware stack (outermost → innermost):

1. **CORS** — origins/methods/headers from `APP_CORS_*` env (CSV). Preflight
   cached 600s. Credentials allowed.
2. **RequestID** — read `X-Request-ID` if present, otherwise generate ULID.
   Bound to structlog contextvar and `request.state.request_id`. Echoed in
   response header.
3. **Logging access** — start/end lines with `method`, `path`, `status`,
   `duration_ms`, `tenant_id`, `request_id`, `client_ip`. Skips `/health`.
4. **Tenant resolver** — see §5.
5. **Rate limit** — applied as a FastAPI dependency on route groups (not
   global). See §9.
6. **Error handler** — see §10.

Mediator pipeline (innermost is closest to the handler):

```
dispatch → logging → tenant-required-check → validation (pydantic) →
  unit-of-work (begin/commit/rollback) → handler
```

## 8. OAuth flows

### 8.1 Discovery (`GET /.well-known/openid-configuration`)

Global, no tenant header required. All fields come from `settings`:

- `issuer` ← `APP_ISSUER_URL`
- `token_endpoint` ← `{issuer}connect/token`
- `jwks_uri` ← `{issuer}.well-known/jwks`
- `grant_types_supported = ["client_credentials","password","refresh_token","ticket_exchange"]`
- `scopes_supported` ← `APP_OAUTH_SCOPES_SUPPORTED`
  (default: `["openid","offline_access","protected-api","cms:manage","isq:manage"]`)
- `claims_supported = ["aud","exp","iat","iss","sub","tenant_id"]`
- `id_token_signing_alg_values_supported = ["RS256"]`
- `subject_types_supported = ["public"]`
- `prompt_values_supported = ["consent","login","none","select_account"]`
- `token_endpoint_auth_methods_supported = ["client_secret_post","private_key_jwt","client_secret_basic"]`
- boolean flags match `api.md`

Per-tenant scope validity is still enforced at `/connect/token` against
`oauth_clients.allowed_scopes` and the `scopes` table.

### 8.2 JWKS (`GET /.well-known/jwks`)

Global, no tenant header required. Returns `{ "keys": [...] }` from
`signing_keys` where `is_active = TRUE`. `Cache-Control: public, max-age=300`.

### 8.3 Token endpoint (`POST /connect/token`)

Wired through Authlib's `AuthorizationServer`. Per-grant tenant handling:

#### password
Requires `x-tenant-id`. Authenticates the client (any allowed method), looks
up the user by `(tenant_id, username)`, verifies argon2id, checks
`oauth_clients.allowed_scopes ⊇ requested_scopes`, issues access (+ optional
refresh if `offline_access` requested and client allows it).

#### client_credentials
Requires `x-tenant-id`. Authenticates the client. No user. Issues access
token only (refresh issued only if `offline_access` requested AND the client
permits it).

#### refresh_token
Requires `x-tenant-id`. Hashes the submitted refresh token (SHA-256) and
looks up `(tenant_id, token_hash)`. If `revoked_at IS NOT NULL`, the entire
rotation chain is revoked (replay detection) and the request returns 400
`invalid_grant`. If valid: revokes the current row, mints a new access/refresh
pair, links via `parent_id`.

#### ticket_exchange
**No tenant header required.** Flow:

1. Parse form, extract `ticket`.
2. `SELECT * FROM sso_tickets WHERE ticket = :t FOR UPDATE`.
3. If row missing, consumed, or expired → 400 `invalid_grant`.
4. Bind `tenant_id` from the row into the tenant contextvar so the SQLA
   filter hook, structlog, and JWT claims pick it up.
5. Authenticate the calling client; `client_id` must exist in that tenant.
6. Atomic claim: `UPDATE sso_tickets SET consumed_at = now() WHERE id = :id
   AND consumed_at IS NULL RETURNING ...`. If no row returned → 400
   `invalid_grant`.
7. Issue access + refresh bound to the ticket's `user_id`, the ticket's
   `tenant_id`, and the calling `client_id`.

#### Access token claims

```json
{
  "iss": "<issuer_url>",
  "sub": "<user_id or client_id>",
  "aud": "<client_id or APP_DEFAULT_AUDIENCE>",
  "exp": <unix>,
  "iat": <unix>,
  "nbf": <unix>,
  "jti": "<uuid v7>",
  "tenant_id": "<tenant uuid>",
  "scope": "openid offline_access ...",
  "client_id": "<client_id>",
  "token_use": "access"
}
```

Refresh token is an opaque 32-byte b64url string; only its SHA-256 is stored.
Response shape matches `api.md`: `access_token`, `token_type=Bearer`,
`expires_in`, `refresh_token`, `refresh_expires_in`.

`aud` rule: defaults to the calling `client_id`. If the requested scope set
includes `protected-api`, `aud` is set to `APP_DEFAULT_AUDIENCE`
(default `"protected-api"`). Per-client overrides may be added later via an
`oauth_clients.audience` column; out of scope for this scaffold.

### 8.4 SSO ticket (`POST /api/v1/sso/generate-ticket`)

Bearer-protected. Requires `protected-api` OR (`cms:manage` ∪ `isq:manage`)
in the access token scope set (configurable).

Inserts a `sso_tickets` row with `expires_at = now() + APP_TICKET_TTL_SECONDS`
(default 60s). Returns `{ "ticket": "<32-byte hex>" }`.

### 8.5 Client authentication helpers

Three methods supported in `core/security/client_auth.py`:

- `client_secret_post` — `client_id` + `client_secret` in form body.
- `client_secret_basic` — HTTP Basic auth.
- `private_key_jwt` — client signs an assertion, server verifies against
  `oauth_clients.jwks`.

The token endpoint accepts whichever method matches the client's
`token_endpoint_auth_method`.

### 8.6 JWT verification dependency

`require_access_token(scopes: list[str] = [])`:

- Reads `Authorization: Bearer <jwt>`.
- Verifies signature against the active public JWK (cached 5min).
- Validates `iss`, `aud`, `exp`, `iat`, `nbf`.
- Checks `tenant_id` claim matches `request.state.tenant.id`.
- Checks required scopes are a subset of token `scope`.
- Returns `Principal(user_id, client_id, scopes)`.

## 9. Rate limiting

**Backend:** Postgres token-bucket via the `rate_limit_buckets` table.

**Policy:**

- `/connect/token`: capacity 10, refill 10/60s, key
  `token:tenant=<id|none>:ip=<client_ip>`.
- General API (`/api/v1/*`): capacity 100, refill 100/60s, key
  `general:tenant=<id|none>:ip=<client_ip>`.
- All values overridable by `APP_RL_*` env vars.

**Algorithm:** atomic UPDATE-returning. Pseudo-SQL:

```sql
INSERT INTO rate_limit_buckets (bucket_key, tokens, last_refill, capacity, refill_per_sec)
VALUES (:k, :cap, now(), :cap, :rps)
ON CONFLICT (bucket_key) DO UPDATE
   SET tokens = LEAST(:cap,
                      rate_limit_buckets.tokens
                      + EXTRACT(EPOCH FROM (now() - rate_limit_buckets.last_refill)) * :rps)
                - 1,
       last_refill = now()
   WHERE rate_limit_buckets.tokens
         + EXTRACT(EPOCH FROM (now() - rate_limit_buckets.last_refill)) * :rps >= 1
RETURNING tokens, capacity, refill_per_sec;
```

If no row returned → 429 with `Retry-After: <ceil(1/refill_per_sec)>`.

## 10. Error handling

### Hierarchy

```
AppError(Exception)
├── ValidationError              → 400 problem+json
├── AuthenticationError          → 401
├── AuthorizationError           → 403
├── NotFoundError                → 404
├── ConflictError                → 409
├── RateLimitedError             → 429 + Retry-After
├── TenantError
│   ├── MissingTenantContext     → 400 "tenant_required"
│   └── TenantInactive           → 403 "tenant_inactive"
└── OAuthError                   → 400/401, RFC 6749 §5.2 body shape
    ├── InvalidRequest           → 400
    ├── InvalidClient            → 401
    ├── InvalidGrant             → 400
    ├── UnauthorizedClient       → 400
    ├── UnsupportedGrantType     → 400
    └── InvalidScope             → 400
```

### Formatters

- `/connect/*` routes: OAuth body
  `{"error","error_description","error_uri"?}` with the appropriate status.
- All other routes: RFC 7807 `application/problem+json`:
  `{"type","title","status","detail","instance","request_id","tenant_id"?}`.

Uncaught `Exception` → 500, logged with `exc_info`, body
`{"error":"server_error"}`.

## 11. Logging

`core/logging/setup.py`:

- **structlog processors:** `merge_contextvars`, `add_log_level`,
  `TimeStamper(fmt="iso", utc=True)`, `EventRenamer("message")`,
  `StackInfoRenderer`, `format_exc_info`, then
  `structlog.processors.JSONRenderer()` in prod or
  `structlog.dev.ConsoleRenderer(colors=True)` in dev.
- Stdlib `logging.basicConfig` routes through structlog
  (`structlog.stdlib.ProcessorFormatter`) so uvicorn / sqlalchemy logs share
  the format.
- **Loguru is the output sink.** A custom stdlib `logging.Handler` calls
  `loguru.logger.opt(depth=...).log(level, message)` for every record. Final
  structlog/stdlib pipeline → handler → loguru → stdout (and rotating file).
  In dev the loguru sink writes `logs/app.log` (10MB × 5) in addition to
  stdout; in prod stdout only.
- **Contextvars** bound per request: `request_id`, `tenant_id`,
  `tenant_slug`, `client_ip`, `route`, `method`.

## 12. OpenAPI

`core/openapi/`:

- Title `Auth Server`. Version from `pyproject.toml`.
- `servers`: `[{url: APP_ISSUER_URL}]`.
- Tags: `auth`, `discovery`, `sso`, `health`.
- Security schemes:
  - `oauth2_password` (`passwordCredentials`, tokenUrl `/connect/token`)
  - `oauth2_client_credentials` (`clientCredentials`, tokenUrl `/connect/token`)
  - `bearer` (HTTP bearer, JWT)
- Global parameter: `X-Tenant-Id` header documented on every non-exempt route.
- `/connect/token` documented with form-encoded body covering all four grant
  types via a discriminated-union schema.
- Custom error responses (`OAuthError`, `Problem`) registered globally.

## 13. Configuration

`src/app/settings.py` — pydantic-settings, env prefix `APP_`.

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="APP_", env_file=".env", extra="ignore"
    )

    # Runtime
    env: Literal["dev", "staging", "prod"] = "dev"
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "json"

    # Server
    host: str = "0.0.0.0"
    port: int = 5001
    issuer_url: AnyHttpUrl                              # http://localhost:5001/
    cors_allow_origins: list[str] = []
    cors_allow_credentials: bool = True

    # DB
    database_url: PostgresDsn                           # postgresql+asyncpg://...
    db_pool_size: int = 10
    db_max_overflow: int = 20

    # OAuth
    oauth_private_key: SecretStr                        # PEM RS256 private key
    oauth_active_kid: str                               # matches signing_keys.kid
    access_token_ttl_seconds: int = 5400
    refresh_token_ttl_seconds: int = 129600
    ticket_ttl_seconds: int = 60
    oauth_scopes_supported: list[str] = [
        "openid", "offline_access",
        "protected-api", "cms:manage", "isq:manage",
    ]
    default_audience: str = "protected-api"

    # Rate limit
    rl_token_capacity: int = 10
    rl_token_refill_per_sec: float = 10 / 60
    rl_general_capacity: int = 100
    rl_general_refill_per_sec: float = 100 / 60

    # Seed
    seed_enabled: bool = True
    seed_tenant_slug: str = "default"
    seed_tenant_name: str = "Default Tenant"
    seed_admin_email: EmailStr | None = None
    seed_admin_password: SecretStr | None = None
    seed_client_id: str = "default-client"
    seed_client_secret: SecretStr | None = None
```

`.env.example` ships every variable with safe defaults and a placeholder for
`APP_OAUTH_PRIVATE_KEY`. README documents `openssl genrsa -out private.pem
2048` and shows two ways to inject the multi-line PEM (single-line escaped
in `.env` or `docker compose` secrets).

## 14. Container

### Dockerfile (multi-stage)

Base image tags are illustrative — pin to the latest available
`ghcr.io/astral-sh/uv:*-python3.14-bookworm-slim` at implementation time and
record the digest in the lockfile / `uv.lock`.

```dockerfile
# syntax=docker/dockerfile:1.7
FROM ghcr.io/astral-sh/uv:0.5-python3.14-bookworm-slim AS builder
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

FROM python:3.14-slim-bookworm AS runtime
RUN useradd -r -u 1000 app
WORKDIR /app
COPY --from=builder --chown=app /app /app
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
USER app
EXPOSE 5001
HEALTHCHECK --interval=20s --timeout=3s CMD \
  python -c "import urllib.request,sys;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:5001/health').status==200 else 1)"
CMD ["sh","-c","alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 5001"]
```

### docker-compose.yml

```yaml
services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: app
      POSTGRES_PASSWORD: app
      POSTGRES_DB: auth
    volumes: [pgdata:/var/lib/postgresql/data]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U app -d auth"]
      interval: 5s
      retries: 10
    ports: ["5432:5432"]

  api:
    build: .
    env_file: .env
    depends_on:
      postgres: { condition: service_healthy }
    ports: ["5001:5001"]

volumes: { pgdata: {} }
```

### docker-compose.override.yml (dev)

Bind-mounts `./src`, runs `uvicorn --reload`, exposes debugpy on 5678.

## 15. CI / CD (GitHub Actions)

`.github/workflows/ci.yml` (push + PR):

- **lint:** `uv sync --frozen`, `uv run ruff check .`, `uv run ruff format --check .`
- **typecheck:** `uv run mypy src/`
- **migrations:** spin up `postgres:16-alpine` service, `uv run alembic upgrade head`, `uv run alembic check`
- **security:** `uv run pip-audit` against the uv-exported lockfile + `trivy fs .`

`.github/workflows/release.yml` (push to `main` + tags `v*`):

- Build multi-arch Docker (`linux/amd64,linux/arm64`), push to
  `ghcr.io/<owner>/python-auth-server`:
  - `:<sha>` always
  - `:latest` on `main`
  - `:vX.Y.Z` on tag
- Uses `docker/build-push-action@v6` with GHA cache.

## 16. Lifespan / startup sequence

`app.main:lifespan`:

1. Configure structlog + loguru sink.
2. Build async engine + sessionmaker; ping DB; fail-fast on connection error.
3. Load signing key: parse `OAUTH_PRIVATE_KEY` PEM, ensure a `signing_keys`
   row exists with the matching `kid` and derived public JWK; insert if
   missing.
4. If `seed_enabled` AND the tenants table is empty:
   - insert default tenant from env;
   - insert standard scopes rows;
   - insert admin user (argon2id hash of `APP_SEED_ADMIN_PASSWORD`);
   - insert OAuth client (`grant_types = [password, client_credentials,
     refresh_token, ticket_exchange]`, `allowed_scopes = all`,
     `token_endpoint_auth_method = client_secret_post`).
5. Start a background purger task: every 5 minutes delete
   `refresh_tokens` and `sso_tickets` rows where
   `expires_at < now() - interval '7 days'`.
6. Yield.
7. On shutdown: cancel purger, dispose engine.

`migrations/env.py`: async engine, autogenerate-aware, target metadata =
`Base.metadata` from `core.db`.

## 17. Dependencies

```toml
[project]
name = "python-auth-server"
version = "0.1.0"
requires-python = ">=3.14"
dependencies = [
  "fastapi>=0.115",
  "uvicorn[standard]>=0.32",
  "pydantic>=2.9",
  "pydantic-settings>=2.6",
  "sqlalchemy[asyncio]>=2.0",
  "asyncpg>=0.30",
  "alembic>=1.14",
  "authlib>=1.3",
  "cryptography>=43",
  "passlib[argon2]>=1.7",
  "argon2-cffi>=23.1",
  "structlog>=24",
  "loguru>=0.7",
  "python-ulid>=3",
  "uuid7>=0.1",
  "orjson>=3.10",
  "httpx>=0.27",
  "email-validator>=2.2",
]

[dependency-groups]
dev = [
  "ruff>=0.7",
  "mypy>=1.13",
  "types-passlib",
  "pip-audit>=2.7",
]

[tool.ruff]
line-length = 100
target-version = "py314"
[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "SIM", "N", "RUF"]
ignore = ["E501"]

[tool.mypy]
python_version = "3.14"
strict = true
plugins = ["pydantic.mypy"]
```

## 18. Out-of-scope follow-ups

To be picked up in subsequent specs:

- `authorization_code` + PKCE flow with consent UI.
- `/connect/introspect` and `/connect/revoke` endpoints.
- Admin CRUD API for tenants / users / clients / scopes.
- Per-tenant signing keys + rotation policy.
- Automated test suite (unit + integration + e2e).
- Audit log table and emit hooks on grant decisions.
- Replace PG token-bucket rate limit with Redis when scale demands it.

## 19. Open questions

None at design time. All decisions captured above.
