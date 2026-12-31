# Architecture

Detailed architecture of the Planning Hub: how the server and the client are
built, and the decisions behind them.

- What each tool must do: `specs/` (source of truth for behavior).
- Deployment, commands and the AI-agent workflow: [`AGENTS.md`](../AGENTS.md).
- User guides: [`monte-carlo.md`](monte-carlo.md) and
  [`release-plan.md`](release-plan.md).

**Contents**

- [Overview](#overview)
- [Server side](#server-side)
  - [Code map](#code-map)
  - [Data model](#data-model)
  - [API details](#api-details)
  - [Azure DevOps access](#azure-devops-access)
  - [MCP tool details](#mcp-tool-details)
  - [Authentication](#authentication)
- [Client side](#client-side)
  - [Code map](#code-map-1)
  - [Routes](#routes)
  - [State and persistence](#state-and-persistence)
  - [Calling the API](#calling-the-api)

## Overview

![Architecture diagram](architecture.png)

The diagram source is `architecture.excalidraw`.

| Tier | Technology | Port |
| --- | --- | --- |
| Client (`src/client`) | React SPA served as static files by nginx | 8080 |
| Server (`src/server`) | FastAPI on uvicorn: REST API and MCP server | 8000 |
| Database | PostgreSQL 17 | 5432 |

Main decisions:

- **One origin.** The browser only talks to the host that served the SPA. The
  ingress (production), the client's nginx (docker compose, `API_UPSTREAM`) or
  Vite (development) sends `/api` to the server.
- **Stateless server.** Apart from the database, the server keeps no session
  state: the signed cookie holds only the user id, and the MCP endpoint is
  stateless, so any replica can answer any request. The SPA keeps the working
  state and sends what each request needs.
- **Only the server reaches Azure DevOps.** The browser never holds a Personal
  Access Token (PAT) beyond typing it into Settings.
- **Statistics on the server, board logic on the client.** Monte Carlo runs in
  NumPy on the server. Release Plan board editing is pure TypeScript; the
  server stores the board as JSON.

## Server side

Python 3.12, FastAPI, SQLAlchemy (async) with asyncpg, Alembic,
pandas/NumPy, httpx, Authlib and the MCP Python SDK.

The code is organised in vertical slices: each REST endpoint and each MCP tool
has its own file, holding its handler, its schemas and the code only it uses.

### Layout and dependency rules

Paths are relative to `src/server`.

```text
app/
├── main.py       composition root: the only importer of both api and mcp_server
├── core/         config, database, models and the logic used by REST and MCP
├── api/
│   ├── features/<module>/<endpoint>.py
│   └── shared/   code used by several REST endpoints
└── mcp_server/
    ├── server.py, auth.py   plumbing
    ├── tools/<module>/<tool>.py
    └── shared/   code used by several MCP tools
```

Where code goes:

- Used by one endpoint or tool: in its file.
- Used by several REST endpoints only: `api/shared/`. By several MCP tools
  only: `mcp_server/shared/`. By REST and MCP: `core/`.
- A schema used by several slices of one module: that module's `schemas.py`.
  Schemas are never shared across modules or between REST and MCP; the one
  exception is the `{errors: [str]}` model in `api/shared/errors.py`.

`tests/test_architecture.py` enforces the imports: `api` and `mcp_server` never
import each other, `core` imports neither, `shared` never imports `features` or
`tools`, and a module or slice never imports another one's endpoint or tool
files. Each module has a `router.py` (REST) that calls `register(router)` in its
endpoint files; `mcp_server/server.py` calls `register(server)` in each tool
file.

`tests/test_contract_snapshot.py` compares the OpenAPI document and the MCP tool
list with `tests/fixtures/`. After an intended contract change, update the
fixtures.

### Code map

| Path | Purpose |
| --- | --- |
| `app/main.py` | App factory and lifespan (settings check, migrations, MCP session manager), routers, error handlers. |
| `app/core/config.py` | `Settings`, read once from the environment. |
| `app/core/db.py`, `app/core/models.py`, `migrations/` | Async engine and sessions, ORM models, Alembic migrations. |
| `app/core/ado/` | Project URL rules and host allowlist, Azure DevOps REST client, backlog read. |
| `app/core/plans.py` | What REST and MCP share about Release Plans. |
| `app/core/auth.py`, `app/core/credentials.py` | Claim checks and user upsert; reading saved PATs. |
| `app/api/shared/` | `require_user`, `require_csrf`, `ApiError`, the error model, body reading, the database-503 route class and per-module helpers. |
| `app/api/features/health/` | `GET /api/health`. |
| `app/api/features/monte_carlo/` | Validation (form checks, history parsing) and simulation (NumPy, percentiles, dates, histogram). |
| `app/api/features/ado/` | Azure DevOps proxy: connect, backlog, sprint history. |
| `app/api/features/release_plan/` | Release Plan storage routes. |
| `app/api/features/auth/` | OIDC login, callback, current user and logout. |
| `app/api/features/settings/` | The user's saved Azure DevOps projects (encrypted PATs). |
| `app/mcp_server/` | The MCP server (see [MCP tool details](#mcp-tool-details)). |
| `tests/` | pytest suite: unit, route, integration, end-to-end, contract and architecture tests. |

### Data model

One PostgreSQL database, always named `planninghub`. The models are in
`app/core/models.py`; all timestamps are `timestamptz`.

```text
users 1 ──── * ado_credentials   (deleted with the user)
users 1 ──── * release_plans     (deleted with the user)
users * ──── * release_plans     through release_plan_shares
```

**`users`**: a signed-in OIDC account, upserted by `sub` at every login.

| Column | Notes |
| --- | --- |
| `id` | Primary key; the value held by the session cookie. |
| `sub` | Stable OIDC subject id; unique. |
| `email`, `name`, `picture_url` | Profile, refreshed at login (`picture_url` is nullable). |
| `created_at`, `last_login_at` | |

**`ado_credentials`**: a user's PAT for one Azure DevOps project.

| Column | Notes |
| --- | --- |
| `id` | Primary key. |
| `user_id` | Owner; `ON DELETE CASCADE`. |
| `project_name` | Display name, also how MCP tools refer to the project. |
| `project_url` | Canonical project URL; unique together with `user_id`. |
| `pat_encrypted` | Fernet token of the PAT. |
| `created_at`, `updated_at` | |

**`release_plans`**: a stored Release Plan board.

| Column | Notes |
| --- | --- |
| `id` | Primary key; used in the board address `/release-plan/<id>`. |
| `name` | Plan name, 1 to 200 characters; not unique. |
| `project_type`, `project_name` | `onprem` or `cloud`, and the project; never change after creation. |
| `state` | The whole board as `jsonb`, up to 5 MiB. |
| `owner_id` | Owner, required; `ON DELETE CASCADE`. |
| `created_at`, `updated_at` | The list is sorted by `updated_at`, newest first. |

**`release_plan_shares`**: a user, other than the owner, with access to a plan.

| Column | Notes |
| --- | --- |
| `plan_id`, `user_id` | Primary key together; both `ON DELETE CASCADE`. |
| `access` | `read` or `write`, enforced by a check constraint. Only `read` can be granted for now. |
| `created_at` | |

Decisions:

- **The board is one JSON document.** It is always read and written as a
  whole, and its structure belongs to the client. The REST API checks only the
  `schema` marker (`release-planner-features`), the size and characters
  PostgreSQL cannot store.
- **Visibility.** A user sees their own plans and the ones shared with them.
  Any other plan answers like an unknown id (404).
- **Access levels.** `owner` comes from `release_plans.owner_id` and is never
  stored as a share. Only the owner shares or deletes a plan; `read` access
  can't save it. A user who can see the plan but not do the action gets 403.
  The list, get and create responses carry the user's level in `access`.
  Sharing doesn't change `updated_at`.
- **Last write wins.** There is no locking or version check.
- **Migrations run at startup** (`DB_MIGRATE_ON_STARTUP`), waiting up to
  `DB_STARTUP_TIMEOUT_SECONDS` for the database. If it stays unreachable, the
  server does not start.

### API details

All routes are under `/api`. FastAPI publishes the full request and response
schemas at `/docs` on the server port.

| Route | Purpose |
| --- | --- |
| `GET /health` | Liveness check; open. |
| `GET /auth/login`, `GET /auth/callback` | OIDC login; open. |
| `GET /auth/me`, `POST /auth/logout` | Current user (401 without a session); end the session. |
| `POST /validate` | Monte Carlo: multipart form with the parameters and the Excel file or Azure DevOps items; returns the sprint summary. |
| `POST /simulate` | Monte Carlo: the confirmed summary and parameters; returns the forecast. |
| `GET /plan?page=` | Own and shared plans, 10 per page, without the board. |
| `POST /plan` | Create a plan. |
| `GET`, `PUT`, `DELETE /plan/{id}` | Read, replace (name and board) or delete a plan. |
| `GET /plan/{id}/share/users?search=` | Owner only: up to 10 users the plan can be shared with, by name or email. |
| `POST /plan/{id}/share` | Owner only: give users access to the plan. |
| `POST /ado/connect` | Check an Azure DevOps project; returns its Area and Iteration trees. |
| `POST /ado/backlog` | Epics, Features and iterations under an Area or Iteration path. |
| `POST /ado/sprint-history` | Resolved User Stories and Bugs under up to 20 Iteration paths, for Monte Carlo. |
| `GET`, `POST /settings/ado-credentials` | List or add saved Azure DevOps projects. |
| `PUT`, `DELETE /settings/ado-credentials/{id}` | Update or delete a saved project. |
| `POST /mcp` | MCP endpoint; takes a bearer token. |

Conventions:

- Errors are `{errors: [str]}` with messages the client can show as they are.
  This covers every 422 and also the app's 401, 403, 404, 409, 500 and 503
  answers.
- Validation reports all failing fields together where it can.
- An unreachable database answers 503 on the plan and settings routes.
- Unexpected errors are logged on the server and answer a generic 500.

### Azure DevOps access

- **PAT resolution.** The SPA sends only the project URL and the server uses
  the PAT that the signed-in user saved for it. A `pat` in the request, used
  by tests and API clients, wins.
- **Host allowlist.** `ADO_ALLOWED_HOSTS` limits which hosts may be called
  (`*.example.com` means any subdomain). It is checked before any request
  leaves the server, and redirects are not followed.
- **TLS verification is off** for these calls, because on-prem servers use
  certificates signed by an internal CA that is not in the image.
- **Descriptions are truncated** to `ADO_DESCRIPTION_MAX_CHARS` (default
  2000). `ADO_TIMEOUT_SECONDS` (default 30) limits each call.

### MCP tool details

`POST /api/mcp` exposes the Release Plan to AI agents (Streamable HTTP,
stateless, JSON responses).

| Tool | Purpose |
| --- | --- |
| `ado_fetch_backlog` | Read a saved project's backlog; same result as `POST /api/ado/backlog`. |
| `get_release_plan_schema` | JSON Schema of the decisions the agent sends. |
| `validate_release_plan` | Check the decisions offline and return every error; stores nothing. |
| `create_release_plan` | Build a board from the decisions and a fresh backlog, and store it. |
| `update_release_plan` | Replace a plan's decisions and refresh everything else from Azure DevOps. |
| `list_release_plans` | Page through the stored plans, without their boards. |
| `get_release_plan` | One plan with its full board, descriptions included. |

Decisions:

- **The agent sends only decisions**: `milestones`, `epicOrder`,
  `assignments` (Feature to milestone) and optionally `mode` and `flags`.
  Create and validate also take flat `projectName`, `scopeType` and
  `scopePath` arguments; update reuses the stored connection. The server
  fills in titles, states, sizes, iteration paths and descriptions from Azure
  DevOps, so the agent never retypes them.
- **No tool takes a PAT or a URL.** The agent names one of the user's saved
  projects and the server looks up the URL and PAT.
- **Strict validation.** Unknown keys and wrong types are rejected and all
  errors are reported at once. Nothing is stored when any step fails.
- **Update is a full replace.** Features missing from `assignments` become
  Unplanned. An open board does not refresh, so its autosave can overwrite the
  update.
- **Only owned plans.** The list, get and update tools ignore shares: a plan
  shared with the token's user isn't listed and answers as not found.
- **No delete or share tool.** Both stay UI actions.
- **Limits.** `MCP_ALLOWED_HOSTS` lists the accepted Host headers (DNS
  rebinding protection) and request bodies are capped at 6 MiB. Board links
  use `PUBLIC_BASE_URL`.

| Path in `app/mcp_server/` | Purpose |
| --- | --- |
| `server.py` | Server instance, tool registration, ASGI app, host and body limits. |
| `auth.py` | Bearer-token validation and the OAuth metadata route. |
| `tools/ado/`, `tools/release_plan/` | One file per tool: function, arguments, description and result shape. |
| `shared/arguments.py` | Argument checks and the published input schemas. Arguments are declared as `Any` so the SDK never echoes their values in an error. |
| `shared/saved_projects.py` | Saved project name to connection and PAT. |
| `shared/errors.py` | Maps failures to readable tool errors. |
| `shared/deps.py` | Current user, database session and HTTP client; the seam that tests replace. |
| `shared/ado/` | The connection model the tools build Azure DevOps calls from. |
| `shared/release_plan/` | Building a board from the agent's decisions (`decisions`, `hydration`), strict validation (`board_validation`), plan name checks (`names`) and result shapes (`results`). |

`shared/release_plan/decisions.py` mirrors the client's
`lib/releasePlan/fromBacklog.ts`, and `board_validation.py` produces what the
client's `normalizePlan` would. Change both sides together.

### Authentication

**Browser sessions**

- The server runs the OIDC authorization-code flow with PKCE. The OIDC client
  can be public (no client secret).
- The session is a signed cookie that holds only the user id: HttpOnly,
  `SameSite=Lax`, and `Secure` when `PUBLIC_BASE_URL` is https.
- Every `/api` route needs a session except `/api/health`, `/api/auth/*` and
  `/api/mcp`. Each protected request also checks that the user still exists.
- State-changing requests need the CSRF header
  `X-Requested-With: planning-hub`.
- The redirect URI is built from `PUBLIC_BASE_URL`, never from request
  headers.

**MCP bearer tokens**

- `/api/mcp` takes an OIDC access token (`Authorization: Bearer`), validated
  locally against the provider's published keys (JWKS): signature, issuer,
  expiry and audience. Plans belong to the token's user.
- Clients discover the login through OAuth Protected Resource Metadata (RFC
  9728), served without a session at the host root:
  `GET /.well-known/oauth-protected-resource`. The 401 of `/api/mcp` points to
  it, so whatever sits in front of the server must route that path to it.
- The provider must allow dynamic client registration, or a pre-registered
  public client with PKCE whose redirect URIs include the desktop app's
  callback.

**Saved PATs**

- PATs are encrypted with Fernet (`PAT_ENCRYPTION_KEY`) and never returned or
  logged; the API shows at most the last 4 characters.
- Changing a saved project's URL requires entering the PAT again, so a PAT is
  never moved silently to another project.

**Configuration**

Sign-in is always required. The server refuses to
start when a required variable is missing or invalid.

| Variable | Meaning |
| --- | --- |
| `OIDC_METADATA_URL` | Required. URL of the OIDC discovery document (`.well-known/openid-configuration`). |
| `OIDC_CLIENT_ID` | Required. OIDC client id; MCP bearer tokens are validated against it too. |
| `OIDC_CLIENT_SECRET` | Optional; empty for a public (PKCE) client. |
| `OIDC_SCOPES` | Default `openid email profile`; also published as `scopes_supported` in the MCP metadata. |
| `MCP_OIDC_AUDIENCE` | Optional; the `aud` an MCP token must carry. By default `aud` must contain `<PUBLIC_BASE_URL>/api/mcp` or the client id, or `azp` or `client_id` must equal the client id. |
| `MCP_OIDC_ISSUER` | Optional; the `iss` MCP tokens carry, for providers whose tokens use a different issuer than the discovery document. |
| `SESSION_SECRET` | Required. Cookie signing key, at least 32 characters: `openssl rand -hex 32`. |
| `PAT_ENCRYPTION_KEY` | Required. Fernet key: `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Changing it makes the stored PATs unreadable. |
| `PUBLIC_BASE_URL` | Required. Public origin without a trailing slash. Register `<PUBLIC_BASE_URL>/api/auth/callback` as a redirect URI of the OIDC client. |
| `AUTH_ALLOWED_EMAIL_DOMAINS` | Optional comma-separated e-mail domains; empty accepts any account the provider accepts. |
| `SESSION_MAX_AGE_SECONDS` | Session lifetime; default 28800 (8 hours). |
| `FORWARDED_ALLOW_IPS` | Proxies whose `X-Forwarded-*` headers uvicorn trusts. |

## Client side

Vite, React 18, TypeScript, Tailwind 3, react-router and Plotly, tested with
Vitest and Testing Library.

Code is organized per tool (`monteCarlo/`, `releasePlan/`), with the Azure
DevOps pieces they share in `ado/` and the hub's own pieces at the top level.

### Code map

Paths are relative to `src/client`.

| Path | Purpose |
| --- | --- |
| `src/main.tsx`, `src/App.tsx` | Entry point and providers; route table and route guard. |
| `src/pages/` | One component per route; the Monte Carlo wizard is in `monteCarlo/`. |
| `src/components/` | Shared UI (layout, sidebar, toasts, dialogs, icons), plus `monteCarlo/`, `releasePlan/`, `ado/` and `settings/`. |
| `src/lib/tools.ts` | Tool registry that feeds the sidebar and the home page. |
| `src/lib/<area>/` | Logic without UI; API clients and types mirror the server schemas. |
| `src/lib/releasePlan/` | Pure board logic: reducer, validation, layout, building from a backlog, sync diff, PNG export. |
| `src/*Store.tsx`, `src/themeStore.ts` | Shared state (below). |
| `src/test/` | Test helpers and fixtures. |
| `Dockerfile`, `nginx.conf.template` | Production image: static files, SPA fallback and the `/api` proxy. |

To add a tool, add an entry to `src/lib/tools.ts` and its routes to
`src/App.tsx`.

### Routes

| Route | Page |
| --- | --- |
| `/login` | Login page; the only route open without a session. |
| `/` | Home page; unknown addresses redirect here. |
| `/monte-carlo` | Data source choice, followed by `/input`, `/confirm` and `/results`. |
| `/release-plan` | Saved plans and board creation. |
| `/release-plan/:id` | A board. |

### State and persistence

| Store | Holds | Persistence |
| --- | --- | --- |
| `authStore.tsx` | Signed-in user; drives the route guard. | Session cookie (server) |
| `settingsStore.tsx` | Saved Azure DevOps projects, without PATs. | Server |
| `monteCarloStore.tsx` | Data source, sprint summary, sprints excluded from sampling and results. | Memory only; a reload restarts the wizard |
| `releasePlanStore.tsx` | The open board, its id and the user's access to it. With `read` access it ignores every change. | Server |
| `themeStore.ts` | Light or dark theme. | localStorage |

- **Board saving.** `components/releasePlan/usePlanPersistence.ts` sends the
  whole board 3 seconds after the last change. Requests are serialized, so an
  older save never lands after a newer one, and a failed save is not retried
  automatically.
- **localStorage holds preferences only**: theme, sidebar, autosave and the
  last Azure DevOps connection of each tool (never a PAT). Keys start with
  `cmPlanningHub.`.
- **Theme.** `index.html` applies the theme before the first paint. It reads
  the same key as `lib/themePreference.ts`; keep the two in sync.

### Calling the API

Every call goes through `request()` in `src/lib/monteCarlo/api.ts` (JSON
helpers in `src/lib/ado/api.ts`). It adds the CSRF header to every non-GET
request, turns a failed response into an `ApiError` with the server's
messages, and on a 401 signs the user out so that the route guard shows the
login page.
