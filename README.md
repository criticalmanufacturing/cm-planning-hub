# Planning Hub

A web application that hosts estimation and planning tools for Critical
Manufacturing (CM) projects.

## Tools

| Tool | Category | Description | User guide |
| --- | --- | --- | --- |
| **Monte Carlo** | Estimations | Forecasts how many sprints are needed to hit an Items Resolved or Story Points target, with a completion date per confidence level, by simulating from historical sprint data. | [`docs/monte-carlo.md`](docs/monte-carlo.md) |
| **Release Plan** | Planning | Drag-and-drop board for planning which Epics and Features ship in which release or sprint, created from Azure DevOps. | [`docs/release-plan.md`](docs/release-plan.md) |

## Navigation

The app is a dashboard: a header, a left
sidebar, and a main content area.

- **Sidebar** — tools are grouped by category. The "Estimations" group
  holds the **Monte Carlo** item (dice icon) and the "Planning" group
  holds the **Release Plan** item (roadmap icon); each is highlighted on
  every page of its tool.
- **Theme** — the sun/moon button at the top right of the header switches
  between the light and dark themes. On the first visit the theme follows
  the operating system setting; once you pick one it is remembered in the
  browser. The Monte Carlo histogram and the Release Plan PNG export follow
  the active theme.
- **Home page** — a section per category with a card per tool with a short description
  and its goal; click a card to open the tool. Unknown URLs land here.

## Using the Release Plan from an AI agent (MCP)

The server exposes an MCP endpoint at `https://<host>/api/mcp`, so an AI agent
can read an Azure DevOps backlog and create or update Release Plans. Example
with Claude Code:

```bash
claude mcp add --transport http planning-hub https://<host>/api/mcp
```

Desktop clients (Claude Desktop, Copilot Desktop) add the URL as a custom
connector and log in through the browser. Save the Azure DevOps project and its
PAT in **Settings** first: the agent refers to the project by name and never
sees the PAT.

The tools and the login requirements are described in
[MCP tool details](docs/architecture.md#mcp-tool-details) and
[Authentication](docs/architecture.md#authentication).

## Architecture

![Architecture Diagram](docs/architecture.png)

- **`src/client`**: React + TypeScript single-page app, served by nginx.
- **`src/server`**: FastAPI server with the REST API, the simulations and the
  MCP endpoint. It is the only part that talks to Azure DevOps.
- **PostgreSQL**: stores users, encrypted PATs and Release Plan boards.

Users sign in with OpenID Connect (SSO). See
[`docs/architecture.md`](docs/architecture.md) for the data model, API, MCP
tools, authentication settings and client structure.

## Running with Docker Compose

```bash
cp .env.example .env             # fill in the OIDC settings, SESSION_SECRET and PAT_ENCRYPTION_KEY
docker compose up --build        # http://localhost:8080
docker compose down
docker compose down -v           # deletes the volumes (database)
```

Sign-in is always required. The variables are described in
[Authentication](docs/architecture.md#authentication).

The client container listens on 8080 (non-root nginx) and reaches the
server through `API_UPSTREAM` (default `http://server:8000`). The `postgres`
service holds the release plans.

## Building and deploying

```bash
./deploy/build-docker-image.sh -h                         # usage
./deploy/build-docker-image.sh -t 1.2.3 --no-push         # build client + server images
./deploy/build-docker-image.sh -t 1.2.3 -u <user> -p <pat> # build and push both
```

Releases are made by the manual **Deploy** GitHub workflow: it computes the
version with GitVersion, runs the server and client tests, builds and pushes
`planninghub/planninghub-client` and `planninghub/planninghub-server`
with that tag, and tags the commit. The Helm chart in `helm/chart` deploys
both (set `tag` in `values.yaml`); the ingress sends `/api` to the server and
everything else to the client.

The chart also deploys PostgreSQL (`cm-planning-hub-db-deployment` /
`-service`, image `postgres.image`, default `postgres:17`). The database
credentials come from an **existing Secret that the chart does not create**.
Create it in the namespace before installing:

```bash
oc -n cm-planning-hub create secret generic cm-planning-hub-db-secret \
  --from-literal=username=planninghub --from-literal=password=<password>
```

Create the auth Secret as well (see
[Authentication](docs/architecture.md#authentication)):

```bash
oc -n cm-planning-hub create secret generic cm-planning-hub-auth-secret \
  --from-literal=oidcMetadataUrl=<discovery document URL> \
  --from-literal=oidcClientId=<client id> \
  --from-literal=oidcScopes="<scopes>" \
  --from-literal=sessionSecret=<sessionSecret> \
  --from-literal=patEncryptionKey=<fernetKey>
```

## Running locally (development)

Requires Python 3.12 and Node 26 (both are set up by the devcontainer,
which also installs the server and client dependencies), and a PostgreSQL
database for the Release Plan API.

```bash
# Database — postgres:17 on port 5432 (from inside the devcontainer use DB_HOST=172.17.0.1)
docker compose up -d postgres

# Server — http://localhost:8000
# DB settings: DB_HOST (default localhost), DB_PORT (5432), DB_USER, DB_PASSWORD;
# the database name is always planninghub. Migrations run at startup
# (DB_MIGRATE_ON_STARTUP=true, waiting up to DB_STARTUP_TIMEOUT_SECONDS=60).
# Sign-in settings: all required, and not read from .env here, so export them.
# PUBLIC_BASE_URL is the address you open in the browser (the Vite one below).
cd src/server
export DB_USER=planninghub DB_PASSWORD=planninghub
export OIDC_METADATA_URL=<discovery document URL> OIDC_CLIENT_ID=<client id>
export SESSION_SECRET=<sessionSecret> PAT_ENCRYPTION_KEY=<fernetKey>
export PUBLIC_BASE_URL=http://localhost:5173
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Client — http://localhost:5173 (Vite proxies /api to localhost:8000)
cd src/client
npm ci
npm run dev
```

## Tests

```bash
cd src/server && pytest              # server (or `pytest src/server` from the repo root)
cd src/client && npm test -- --run   # client (Vitest)
cd src/client && npm run build       # type-check + production build
```

The server's database tests are skipped unless `TEST_DATABASE_URL` is set
(the Deploy workflow runs them against a `postgres:17` service). To run them
locally:

```bash
docker compose up -d postgres
TEST_DATABASE_URL=postgresql+asyncpg://planninghub:planninghub@172.17.0.1:5432/planninghub pytest src/server
```

They use the same `planninghub` database and empty the `release_plans`
table, so they wipe the plans of a running compose stack.

## More documentation

- [`docs/architecture.md`](docs/architecture.md): detailed architecture.
- `AGENTS.md`: deployment, commands and the AI-agent workflow (OpenCode and
  Claude Code).
- `specs/`: the functional specification.
