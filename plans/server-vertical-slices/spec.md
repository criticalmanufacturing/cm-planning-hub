# Server Vertical Slices Refactor

## Why

The server is organised by layer (`api/`, `mcp_server/`, `services/`, one
`schemas.py`), so one change to an endpoint or tool touches several shared
files. Reorganise `src/server` so that each REST endpoint and each MCP tool is a
slice in its own file, with no change in behavior.

## What Changes?

- **Changed:** REST code is organised as `api/features/<module>/<endpoint>.py`
  plus `api/shared/`.
- **Changed:** MCP code is organised as `mcp_server/tools/<module>/<tool>.py`
  plus `mcp_server/shared/`; the MCP server plumbing stays at the root of
  `mcp_server/`.
- **New:** a `core/` package holds what REST and MCP both use (config, database,
  ORM models and shared domain logic).
- **Changed:** request and response schemas are declared by the slice that uses
  them, or by its module, instead of in one global `schemas.py`.
- **Removed:** `app/services/`, `app/schemas.py` and the flat `app/api/*_routes.py`
  modules, with no compatibility re-exports.
- **New:** automated checks of the public contracts and of the dependency rules.

## Goals / Non-Goals

**Goals**

- One file per REST endpoint and per MCP tool, holding the code only it uses.
- No direct dependency between the REST and MCP sides.
- REST and MCP clients work exactly as before, with no change on their side.

**Non-Goals**

- Any change of behavior, message, status code, schema or tool description,
  including fixes of things noticed while moving code.
- Client (`src/client`), Helm chart, Docker setup or database schema changes.
- Renaming endpoints, tools, handler functions or schema classes.
- Reorganising the test files.

## Decisions

- **Meaning of `core`:** `core/` holds config, database, models and the logic
  used by **both** REST and MCP. Logic shared only by REST endpoints lives in
  `api/shared/`; logic shared only by MCP tools lives in `mcp_server/shared/`.
- **Modules:** REST modules are `health`, `auth`, `monte_carlo`, `ado`,
  `release_plan` and `settings` (saved Azure DevOps projects). MCP modules are
  `ado` and `release_plan`.
- **Folders per module:** both `features/`/`tools/` and `shared/` are grouped by
  module; helpers that serve several modules sit directly in `shared/`.
- **MCP folder name:** the folder stays `mcp_server/`, so it is not confused
  with the `mcp` SDK package.
- **Schema ownership:** a schema used by one endpoint or tool is declared in its
  file. A schema used by several endpoints or tools **of the same module** is
  declared once in `schemas.py` at the root of that module. Schemas are never
  shared across modules or between REST and MCP.
- **Error envelope:** the `{errors: [str]}` response model is the one exception:
  it is declared once in `api/shared/`.
- **MCP decisions model:** the release plan decisions (`mode`, `milestones`,
  `flags`, `epicOrder`, `assignments` and the connection names) are one domain
  model in `mcp_server/shared/`, because the board builder consumes it. Each
  tool declares its own arguments, advertised input schema and result shape.
- **Tests:** test files stay where they are. Only imports, patch targets
  (including dotted-path strings and logger names) and the construction of
  objects whose internal type changed may be edited, never an assertion.

## Requirements

### R1: The REST contract does not change

**Reason:** the React client and other consumers must work with no change.

#### S1: Same OpenAPI document

- **GIVEN** the OpenAPI document of the server before the refactor
- **WHEN** the refactored server generates its OpenAPI document
- **THEN** both are identical, including path order, operation ids, summaries,
  descriptions and component schema names

#### S2: Same responses and errors

- **GIVEN** any request the server accepted or rejected before
- **WHEN** the same request is sent to the refactored server
- **THEN** the status code, headers that the server sets, body, error messages
  and message order are the same
- **AND** authentication (401), CSRF (403) and the 503 and 500 cases behave as
  before

### R2: The MCP contract does not change

**Reason:** existing AI agent integrations must work with no change.

#### S3: Same tool list

- **GIVEN** the server instructions and tool list before the refactor
- **WHEN** an MCP client initialises and lists the tools
- **THEN** the instructions, tool names, order, descriptions, annotations, input
  schemas and output schemas are identical

#### S4: Same tool results and errors

- **GIVEN** any tool call that succeeded or failed before
- **WHEN** it is made against the refactored server
- **THEN** the result, or the error text, is the same
- **AND** no PAT appears in results, errors or logs

#### S5: Same endpoint authentication

- **GIVEN** authentication is enabled or disabled
- **WHEN** a client calls `/api/mcp` or the protected resource metadata URL
- **THEN** the response is the same as before

### R3: Running and deploying the server does not change

**Reason:** the images, compose files, chart and workflow are out of scope.

#### S6: Same startup

- **GIVEN** the existing Dockerfile, compose files and environment variables
- **WHEN** the server image is built and started against a database
- **THEN** it starts with `uvicorn app.main:app`, applies the same migrations
  and answers `GET /api/health` with `{"status": "ok"}`

#### S7: Alembic from the command line

- **GIVEN** a configured database
- **WHEN** `alembic upgrade head` is run in `src/server`
- **THEN** it succeeds and no new revision is needed

The only accepted observable difference is the logger name in server log lines,
which follows the module path.

### R4: Each REST endpoint is a slice

**Reason:** a change to one endpoint must be local.

#### S8: Contents of an endpoint file

- **GIVEN** any REST endpoint
- **WHEN** a developer opens its file
- **THEN** it holds the route handler, the request and response schemas only it
  uses, and every function and constant only it uses

#### S9: Code used by several endpoints

- **GIVEN** a function or schema used by more than one endpoint and by no MCP
  code
- **WHEN** a developer looks for it
- **THEN** a function is in `api/shared/`, and a schema is in the `schemas.py`
  of its module

### R5: Each MCP tool is a slice

**Reason:** a change to one tool must be local.

#### S10: Contents of a tool file

- **GIVEN** any MCP tool
- **WHEN** a developer opens its file
- **THEN** it holds the tool function, its arguments, advertised schema,
  description, result schema and registration, and every function only it uses

#### S11: Plumbing and shared code

- **GIVEN** the MCP package
- **WHEN** a developer looks for server creation, transport settings or
  bearer-token authentication
- **THEN** they are at the root of `mcp_server/`
- **AND** code used by several tools is in `mcp_server/shared/`

### R6: Dependencies point one way

**Reason:** REST and MCP must be able to change independently.

#### S12: Allowed imports

- **GIVEN** the refactored server
- **WHEN** the dependency check runs
- **THEN** it passes only if `api` and `mcp_server` never import each other,
  `core` imports neither, `shared` packages never import `features` or `tools`,
  one REST module never imports another REST module's features, one MCP module
  never imports another MCP module's tools, and no endpoint or tool file imports
  another endpoint or tool file (module router and server registration aside)
- **AND** only the application entry point imports both `api` and `mcp_server`

#### S13: A forbidden import

- **GIVEN** a change that makes an MCP file import from `api`
- **WHEN** the server tests run
- **THEN** the dependency check fails and names the file and the import

### R7: Existing tests keep proving the behavior

**Reason:** they are the evidence that nothing changed.

#### S14: Same results

- **GIVEN** 1599 passing and 116 skipped (database) server tests before the
  refactor
- **WHEN** the suite runs after it, with and without `TEST_DATABASE_URL`
- **THEN** every one of them still passes (or is skipped as before)
- **AND** no assertion was changed or removed

### R8: The documentation describes the new layout

**Reason:** developers and agents rely on it to find code.

#### S15: Docs updated

- **GIVEN** the finished refactor
- **WHEN** a developer reads `AGENTS.md`, `docs/architecture.md`, `README.md`
  and the agent definitions
- **THEN** no path points to a removed module, and the layout and dependency
  rules are described
