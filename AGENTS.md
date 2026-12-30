# AGENTS.md

Guidance for AI coding agents (OpenCode, Claude Code, …) working in this
repository. `CLAUDE.md` only imports this file; edit this one.

**Planning Hub** is a dashboard web app that hosts estimation and planning
tools for Critical Manufacturing (CM) projects. It has a FastAPI server
(`src/server`) and a React SPA (`src/client`), shipped as two Docker images
and deployed to OpenShift with a Helm chart.

- `README.md`: overview and how to run the app.
- `docs/monte-carlo.md`, `docs/release-plan.md`: user guide of each tool.
- `docs/architecture.md`: detailed architecture (code maps, data model, API,
  MCP tools, authentication, client state). Read the relevant section before
  changing `src/`.

## What this is

The hub groups its tools by category.

- **Estimations → Monte Carlo** (`/monte-carlo`). Forecasts how many
  sprints a team needs to reach a target (Items Resolved or Story Points) by
  running thousands of simulations sampled from historical sprint
  throughput. It reports P50/P70/P85/P95 confidence levels with completion
  dates (business days) and a histogram. Flow: choose a data source (Excel
  upload or Azure DevOps) → Data Input → Data Validation (optional) →
  Results. The statistics run on the server.
- **Planning → Release Plan** (`/release-plan`). An interactive board for
  planning which Epics/Features land in which milestone or sprint
  (drag-and-drop, table view, pivoted view). Boards are created and synced
  from Azure DevOps, saved in PostgreSQL and exported to PNG. The board logic
  runs on the client; the server stores the boards and proxies Azure DevOps.

## Architecture

```text
 Browser ─────────────────────────────────────┐     AI agent (MCP client)
    │  / (static files)                       │ /api/*        │ /api/mcp
    ▼                                         ▼               ▼
┌──────────────────────────────┐        ┌──────────────────────────────┐
│ client  (nginx, port 8080)   │        │ server  (uvicorn, port 8000) │
│ React SPA static files       │        │ FastAPI "Planning Hub API"   │
│ SPA fallback (try_files)     │        │ + MCP server (/api/mcp)      │
└──────────────────────────────┘        └───────┬──────────────┬───────┘
                                                │ SQL          │ REST
                                  ┌──────────────────────────┐ Azure DevOps
                                  │ database  (port 5432)    │
                                  │ PostgreSQL 17            │
                                  │                          │
                                  └──────────────────────────┘
```

- **Client**: keeps the working state and sends what each request needs. The
  browser only talks to one origin; `/api` is routed to the server.
- **Server**: stateless apart from the database, organised in vertical slices:
  one file per REST endpoint (`app/api/features`) and per MCP tool
  (`app/mcp_server/tools`), `shared` packages inside each side and `app/core`
  for what both use. `api` and `mcp_server` never import each other. Every 422
  is `{errors: [str]}`.
- **Authentication**: OIDC login run by the server, with a signed session
  cookie. State-changing requests need a CSRF header; `/api/mcp` takes a
  bearer token instead.
- **Azure DevOps**: reached only through the server, with the PAT each user
  saves in Settings (encrypted, never returned).
- **MCP**: lets AI agents build Release Plans. Agents send only planning
  decisions, never a PAT; the server fills in the rest from Azure DevOps.

Details and file names: `docs/architecture.md`.

### Production workload (Helm)

`helm/chart` deploys to OpenShift (namespace `cm-planning-hub`):

- `cm-planning-hub-client-deployment` / `-service` and
  `cm-planning-hub-server-deployment` / `-service` (Services expose port 80
  → 8080 / 8000).
- `cm-planning-hub-db-deployment` / `-service`: PostgreSQL for Release Plan persistence. Its ClusterIP Service exposes
  port 5432 inside the cluster only; the ingress does not route to it.
  Data lives on `cm-planning-hub-db-pvc` (ReadWriteOnce, `postgres.storage`,
  default `10Gi`).
- `cm-planning-hub-ingress` routes `/api` and `/.well-known/oauth-protected-resource`
  (MCP OAuth discovery) → server and `/` → client at `public_http_address`.
- `values.yaml`: registry `dev.criticalmanufacturing.io`, image names, one
  shared `tag` for both images, `adoAllowedHosts` (passed to the server as
  `ADO_ALLOWED_HOSTS`), `adoDescriptionMaxChars` (`ADO_DESCRIPTION_MAX_CHARS`),
  `postgres` (database image, PVC size and the Secret that
  holds its credentials).

Both images run as non-root (OpenShift). Releases are built by the manual
**Deploy** GitHub workflow (`.github/workflows/deploy.yml`): GitVersion tag →
server and client tests + build → `deploy/build-docker-image.sh` (build and
push both images) → git tag.

### `specs/` and `plans/`

Requirements and plans are organised in two ways. Use the **new way** for all
new work; the **old way** still holds most of what the existing tools do.

#### New way: one folder per feature (`refine-and-plan` skill)

The `refine-and-plan` skill writes both documents of a feature together, in
`plans/<feature>/`:

- **`spec.md`** — *what* changes and why: goals and non-goals, functional
  decisions, and numbered requirements (`R1`, …) with GIVEN / WHEN / THEN
  scenarios (`S1`, …). It is the source of truth for the behavior it covers.
- **`plan.md`** — *how*: phases as independent deliverable slices, each with
  its API changes, data model changes, task checkboxes, verification plan and
  *Phase Summary*.

To change a feature that already has a folder, update its two files; don't
create a second folder.

#### Old way: `specs/` and single-file plans

- **`specs/`** — the functional specification of each tool, one file per topic
  (`specs/*.md`). It describes the behavior built before the feature folders:
  read the relevant spec before changing that behavior. Where a newer
  `plans/<feature>/spec.md` differs from it, the newer one wins. New
  requirements go in a feature folder, not in a new `specs/` file.
  `specs/templates/` is not committed — never import or read it.
- **`plans/<name>.md`** — implementation plans with no separate spec. Don't
  create new ones or convert the existing ones. They record decisions, API
  contracts and edge cases that cannot be re-derived from the code. Key ones:
  - `monte-carlo-app.md` — "Key decisions": simulation/validation business
    rules (ranking, percentiles, the `>50` sprints sentinel, business days).
  - `release-plan-board.md`, `release-plan-import-export.md`, `release-plan-ado.md` — Release Plan features reference.
  - `release-plan-persistence.md` — storing Release Plan boards in PostgreSQL.
  - `release-plan-mcp-server.md` — the MCP server: decisions, tool contract
    (Phase 5 = current slim create/update input),
    strict board validation rules and the ADO description limit.

#### Working on a plan

Both kinds of plan are implemented the same way: follow the plan's "For Future
Agents" section (tick checkboxes, update phase status, write the Phase
Summary). Create a new plan only when the user explicitly asks for one or
references a planning skill such as `refine-and-plan` (see **Planning** below).

## Development workflow, subagents and skills

Three subagents are defined in `.claude/agents/`:

| Subagent | Area | Writes |
| --- | --- | --- |
| `backend-developer` | `src/server`, `specs/` | Python changes + **unit tests** only |
| `frontend-developer` | `src/client`, `specs/` | React/TS changes + **unit tests** only |
| `qa-engineer` | review of the change, tests, `specs/` | **integration / end-to-end tests** only; never production code |

Two skills are defined in `.claude/skills/`:

| Skill | Use | Invoked by |
| --- | --- | --- |
| `implement` | implements a plan, or a small change, with the subagents | the user only (`/implement`) |
| `refine-and-plan` | refines a feature or GitHub issue into `spec.md` and a phased `plan.md` | the user or the agent, when planning is requested |

Work is split into two separate steps, each started by its own user
prompt: **Planning** (only when asked) and **Implementation**. Never move
from one to the other in the same turn.

**Models.** Planning runs in the main conversation, on its model. The
implementation subagents run on **Sonnet 5.6**. That default lives in each
harness's config, not in the agent files:

- Claude Code: `.claude/settings.json` →
  `env.CLAUDE_CODE_SUBAGENT_MODEL = "claude-sonnet-5-6"`.
- OpenCode: `opencode.json` → `agent.<name>.model =
  "github-copilot/claude-sonnet-5.6"` (add an entry when adding an agent).

### Planning (only on request)

Run this only when the user explicitly asks for a plan or references a
planning skill such as `refine-and-plan`. The main session does it itself (no
developer or QA subagents), following that skill:

1. Read the request (a description or a GitHub issue), the relevant `specs/`
   and existing `plans/`, and refine the requirements with the user until no
   decision is open.
2. Write `plans/<feature>/spec.md` and `plan.md` together: phases with
   checkboxes and each phase's API and data model changes. Update the folder
   if it already exists.
3. Stop and hand both files to the user for review: give their paths and a
   short summary. Don't change `src/`, don't write tests and don't start
   implementing. Revise them if the user asks for changes.

Implementation of a plan starts only when the user later asks for it.

### Implementation

Started with `/implement` (Claude Code and OpenCode), which takes a plan
or, for small and quick changes, a description:

```text
/implement plans/<feature> [phases or tasks]    # no scope = everything not done yet
/implement <description of the change>
```

The workflow (Prepare → Develop → QA → Fix loop → Wrap up), its exit criteria
and the verification commands are defined in `.claude/skills/implement/SKILL.md`.
For any other request that changes `src/server` or `src/client`, read that
file and follow it.

## Commands

```bash
# Full stack (http://localhost:8080; from inside the devcontainer use http://172.17.0.1:8080)
docker compose up --build
docker compose -f docker-compose.yml -f docker-compose.debug.yml up --build   # server under debugpy (5678)

# Server
cd src/server && uvicorn app.main:app --reload --port 8000
cd src/server && pytest                                   # all tests
cd src/server && pytest tests/test_simulation.py          # one file
cd src/server && pytest tests/test_validate_route.py::<name>   # one test

# Client
cd src/client && npm ci && npm run dev    # http://localhost:5173, proxies /api -> :8000
cd src/client && npm test -- --run        # Vitest
cd src/client && npm run build            # tsc -b type-check + production build

# Docker images (normally done by the "Deploy" GitHub workflow; run from repo root)
./deploy/build-docker-image.sh -t <tag> --no-push            # build both images
./deploy/build-docker-image.sh -t <tag> -u <user> -p <pat>   # build + push both
```

Environment notes:

- The devcontainer provides Python 3.12 (`.venv`) and Node 26. If `node` is
  missing: `export PATH=~/.local/node/bin:$PATH`.
- Docker is docker-outside-of-docker: published ports are reachable at
  `172.17.0.1:<port>`, not `localhost`. If attached `docker run` drops
  stdout, use `docker run -d --name x ...; docker wait x; docker logs x`.
- `helm`, `actionlint`, `shellcheck` aren't installed; run them via the
  `alpine/helm`, `rhysd/actionlint`, `koalaman/shellcheck` images.
- No linter is configured; `npm run build` is the client type-check.
- Add npm dependencies with `npx npm@11 install` (npm 10 can't resolve
  vitest 4's peer deps from scratch; `npm ci` with npm 10 is fine).
- The root `.gitignore` ignores `lib/`; `src/client/.gitignore` re-includes
  `src/lib/`.

## Source code comments

In new or changed source code, don't reference documents or file names
(specs, plans, `*.md` files) or requirement and scenario IDs (`R1`, `S1`, …).
This covers comments, docstrings and test names: describe the behavior itself.
Leave existing references as they are unless the user asks to remove them. When
delegating to a subagent, state this rule in its prompt.