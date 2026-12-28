# Server Vertical Slices Refactor

Reorganise `src/server/app` into vertical slices (`api/features`,
`mcp_server/tools`), `shared` packages and a `core` package, with no behavior
change. Requirements: [spec.md](spec.md).

## For Future Agents
Read `spec.md` first. As work proceeds: mark checkboxes `- [x]` as items
complete; when a phase is done, set its status to `Complete` and write its
**Phase Summary** (what was done, key decisions, anything needed to continue
with zero context); run the phase's **Verification Plan** and record the result
before moving on.

## Rules for every phase

- **Move, don't rewrite.** Keep function bodies, constants, messages, class
  names, function names and docstrings verbatim. Route docstrings, schema
  docstrings and handler names are part of `/openapi.json`; tool function and
  parameter names are part of the MCP schemas.
- **No compatibility modules.** Delete the old module in the phase that moves
  its last content, and retarget every import.
- **Placement:** used by one endpoint or tool → its file. Used by several REST
  endpoints only → `api/shared`. By several MCP tools only →
  `mcp_server/shared`. By REST and MCP → `core`. A helper used only by code in a
  `core` or `shared` module stays with that code.
- **Tests:** edit only imports, patch targets and construction of internal
  objects (spec, Decisions). A monkeypatch must target the module that now looks
  the name up, or it silently does nothing: check each one.
- **Environment:** `src/server/.venv` was missing `authlib` when this plan was
  written; run `pip install -r requirements.txt` first. Baseline: 1599 passed,
  116 skipped.
- **Database tests:** `docker run -d --name vs-pg -e POSTGRES_USER=planninghub
  -e POSTGRES_PASSWORD=planninghub -e POSTGRES_DB=planninghub -p 5432:5432
  postgres:17`, then
  `TEST_DATABASE_URL=postgresql+asyncpg://planninghub:planninghub@172.17.0.1:5432/planninghub pytest`
  (use `localhost` outside the devcontainer). Remove the container afterwards.

## Target layout

```text
app/
├── main.py                      # composition root: the only importer of api and mcp_server
├── core/
│   ├── config.py  db.py  models.py
│   ├── auth.py                  # profile_from_claims, upsert_user, OidcProfile, AuthError
│   ├── plans.py                 # list/get/create/update, field and state checks, PlanRecord types
│   ├── credentials.py           # decrypt_pat, find_pat, list_credentials, their errors
│   └── ado/  url.py  client.py  http.py  backlog.py
├── api/
│   ├── shared/
│   │   ├── errors.py            # ApiError, ErrorResponse
│   │   ├── request_body.py      # _read_json_object, _request_body
│   │   ├── plan_route.py        # PlanRoute (release_plan and settings)
│   │   ├── work_item_states.py  # COMPLETED_STATES
│   │   ├── auth/  ado/  monte_carlo/  release_plan/  settings/
│   └── features/
│       ├── health/        router.py  health.py
│       ├── auth/          router.py  login.py  callback.py  me.py  logout.py
│       ├── monte_carlo/   router.py  schemas.py  validate.py  simulate.py
│       ├── ado/           router.py  schemas.py  connect.py  backlog.py  sprint_history.py
│       ├── release_plan/  router.py  schemas.py  list_plans.py  get_plan.py
│       │                  create_plan.py  update_plan.py  delete_plan.py
│       └── settings/      router.py  schemas.py  list_credentials.py
│                          create_credential.py  update_credential.py  delete_credential.py
└── mcp_server/
    ├── server.py  auth.py       # plumbing
    ├── shared/
    │   ├── deps.py  errors.py  arguments.py  saved_projects.py
    │   ├── ado/            connection.py
    │   └── release_plan/   decisions.py  board_validation.py  hydration.py  results.py  names.py
    └── tools/
        ├── ado/            ado_fetch_backlog.py
        └── release_plan/   list_release_plans.py  get_release_plan.py
                            get_release_plan_schema.py  validate_release_plan.py
                            create_release_plan.py  update_release_plan.py
```

A module `schemas.py` exists only where a schema is used by several slices of
that module. Each module `router.py` builds its `APIRouter` by calling a
`register(router)` function in each endpoint file (the MCP tools' pattern).
This is needed because FastAPI rejects including a sub-router whose route path
is `""` without a prefix (`GET /api/plan`).

## Phase 1: Contract safety net, core foundations, health and Monte Carlo
Status: Complete
Covers: R1, R2, R3, R4, R6 (first rules), R7

### API Changes

None.

### Data Model Changes

- None.

### Tasks

- [x] **Before moving any code**, add `tests/test_contract_snapshot.py` with
      `tests/fixtures/openapi.json` (serialised `app.openapi()`, key order
      preserved) and `tests/fixtures/mcp_contract.json` (server instructions and
      `create_mcp_server().list_tools()` in order, with descriptions,
      annotations, input and output schemas), generated from the current code
- [x] Move `config.py`, `db.py`, `models.py` to `app/core/`; change
      `SERVER_ROOT` in `db.py` to `parents[2]` so `alembic.ini` is still found;
      retarget `migrations/env.py`, all app imports, tests and the
      `"app.db.…"` patch strings
- [x] Create `api/shared/errors.py` with `ErrorResponse` (moved from
      `app/schemas.py`) and import it from the remaining old route modules
- [x] Create `api/features/health/` (`HealthResponse`, `GET /health` on the
      public router)
- [x] Create `api/features/monte_carlo/schemas.py` with `SprintSummaryRecord`
      and `SimulationParams`
- [x] Create `validate.py`: the handler, `ValidateResponse`, `FORM_FIELDS`,
      `MAX_FORM_PART_SIZE`, `services/validation.py`, and from
      `services/data_processing.py` the upload and ADO history parsing,
      `build_sprint_summary`, `summary_to_records` and their errors and
      constants
- [x] Create `simulate.py`: the handler, `SimulateRequest`, `SimulateResponse`,
      `ResultRow`, `Histogram`, `summary_from_records`, `services/forecast.py`
      and `services/simulation.py`
- [x] Put `SUMMARY_COLUMNS` in `api/shared/monte_carlo/summary.py`, the
      duplicated `_errors` 422 helper in that package, and `COMPLETED_STATES` in
      `api/shared/work_item_states.py` (`services/ado_sprint_history.py` imports
      it from there until Phase 3)
- [x] Add `router.py` for both modules, include them in `main.py` in the current
      order; delete `api/routes.py`, `services/validation.py`,
      `services/data_processing.py`, `services/forecast.py`,
      `services/simulation.py`
- [x] Add `tests/test_architecture.py`: parse every file under `app/` with
      `ast` (absolute and relative imports) and check the rules of spec S12,
      reporting file and import. Rules apply to the new packages, so the old
      modules don't fail it yet
- [x] Retarget the affected tests

### Verification Plan
- `cd src/server && pytest` → 1599 baseline tests plus the new ones pass, 116
  skipped; `git diff --stat tests/fixtures` shows no snapshot change after
  generation
- Database tests (see Rules) → all pass
- Add `from app.api.shared import errors` to a file in `mcp_server/`,
  `pytest tests/test_architecture.py` fails naming it; revert

### Phase Summary
Done: `config`, `db` and `models` moved to `app/core/`; `health` and
`monte_carlo` slices created; contract snapshots and dependency test added.

- **Verification:** 1616 passed, 116 skipped. With PostgreSQL: 1729 passed, 1
  skipped, 2 failed. Both failures (`test_multiuser_integration.py`,
  `…mcp_created_ones_are_unowned` and `…mcp_stays_unauthenticated…`) failed the
  same way before any change (`/api/mcp` answers 401). Expect them in later
  phases. Snapshots unchanged; the forbidden-import check fails as expected.
  QA passed after one fix cycle.
- **Snapshots:** generated from the pre-refactor code. Never regenerate them.
  The MCP one omits null fields.
- **Placement:** `ERROR_RESPONSES` and `_errors` of Monte Carlo are in
  `api/shared/monte_carlo/errors.py`. The health router is `health_router` in
  `main.py`.
- **Test environment:** `src/server/.venv` now has the requirements. QA added
  `tests/test_image_layout.py` (imports the app from only the Dockerfile's
  inputs).
- **For Phase 4:** the `validate_parameters` docstring still names
  `data_processing.*`.
- **Open minor findings:** `test_architecture.py` does not see sibling access
  through a module package or a re-export, `router.py` importing all of
  `features`, `importlib`, or `mcp_server` importing `app.main`.


## Phase 2: Auth module
Status: Complete
Covers: R1, R2, R4, R6, R7

### API Changes

None.

### Data Model Changes

- None.

### Tasks

- [x] Create `core/auth.py` with `OidcProfile`, `AuthError`,
      `ERROR_INVALID_CLAIMS`, `ERROR_DOMAIN_NOT_ALLOWED`, `profile_from_claims`
      and `upsert_user`; retarget `mcp_server/auth.py` and the
      `"app.mcp_server.auth.upsert_user"` patch string
- [x] Move `require_user`, `require_csrf`, `session_user_id`, the CSRF
      constants, `get_user`, `SESSION_USER_KEY`, `get_oidc_client` and
      `build_oidc_client` to `api/shared/auth/`; move `ApiError` to
      `api/shared/errors.py`
- [x] Create `features/auth/` `login.py` (with `callback_url`), `callback.py`
      (with the remaining error codes and `_login_error`), `me.py` (with
      `UserResponse`, `DEV_USER`) and `logout.py`; helpers used by both login
      and callback (`_require_enabled`) go to `api/shared/auth/`
- [x] Add `router.py`; delete `api/auth_routes.py`, `api/deps.py`,
      `services/auth.py`; retarget `main.py`, the remaining route modules and
      tests

### Verification Plan
- `cd src/server && pytest` → all pass, snapshots unchanged
- Database tests → all pass
- `grep -rnE "app\.(services\.auth|api\.deps|api\.auth_routes)" app tests` →
  no output

### Phase Summary
Done: `core/auth.py`, `api/shared/auth/{dependencies,oidc}.py` and the four
`features/auth` slices; `ApiError` is in `api/shared/errors.py`.

- **Verification:** 1619 passed, 116 skipped. With PostgreSQL: 1732 passed, 1
  skipped, the 2 known failures. Snapshots unchanged. The plan's grep matches
  only sample input in `tests/test_architecture.py`, not an import. QA passed
  in one cycle.
- **Note:** the `app.mcp_server.auth.upsert_user` patch string did not need to
  change (`mcp_server/auth.py` still imports the name).
- QA added `tests/test_auth_route_protection.py`.
- **Open minor finding:** the docstring of `tests/test_auth_service.py` still
  names `app/services/auth.py`.


## Phase 3: Azure DevOps and saved projects (REST and the MCP ADO tool)
Status: Complete
Covers: R1, R2, R4, R5, R6, R7

### API Changes

None.

### Data Model Changes

- None.

### Tasks

- [x] Move `services/ado_url.py`, `ado_client.py`, `ado_backlog.py` and
      `ado_http.py` to `core/ado/`. In `core/ado/http.py` keep
      `ado_http_client`, `ado_client` and `request_pat`, typed against a
      `typing.Protocol` (`source`, `project_url`, `pat`) instead of
      `AdoConnectRequest`, so signatures stay as they are
- [x] Move `resolve_pat` to `api/shared/ado/`, with `get_ado_http_client`, the
      UTF-8 safe `_errors` and `_credential_error`
- [x] Create `core/credentials.py` with `_fernet`, `decrypt_pat`, `find_pat`,
      `list_credentials`, `CredentialsUnavailableError`,
      `StoredPatUnreadableError` and their messages
- [x] Create `features/ado/schemas.py` (`AdoSource`, `AdoConnectRequest`,
      `AdoProjectInfo`); `connect.py` (`AdoTreeNode`, `AdoConnectResponse`);
      `backlog.py` (`AdoScopeType`, `AdoBacklogRequest`, `AdoWorkItem`,
      `AdoIteration`, `AdoBacklogResponse`); `sprint_history.py` (its schemas
      and all of `services/ado_sprint_history.py`); `router.py`
- [x] Move `PlanRoute` to `api/shared/plan_route.py` and `_read_json_object` /
      `_request_body` to `api/shared/request_body.py` (replacing the three
      copies; `_body_schema` becomes `_request_body(AdoCredentialRequest)`);
      retarget `api/plan_routes.py`
- [x] Create `features/settings/`: `schemas.py` (`AdoCredentialRequest`,
      `AdoCredentialResponse`), one file per endpoint and `router.py`. `update`
      takes `get_credential`, `update_credential` and
      `PAT_REQUIRED_ON_URL_CHANGE`; `delete` takes `delete_credential`; `create`
      takes `create_credential`; `list` takes `AdoCredentialListResponse`
- [x] Put what several settings endpoints use in `api/shared/settings/`:
      `encrypt_pat`, `canonical_project_url`, `credential_field_errors`,
      `to_response`, `pat_last4`, `_duplicate_exists`, `_user`, `_not_found`,
      `_error` and related messages. `to_response` returns the module schema, so
      it takes the response class as an argument or returns its fields: `shared`
      must not import `features`
- [x] Move `mcp_server/deps.py`, `errors.py`, `arguments.py` to
      `mcp_server/shared/`; add the UTF-8 safe `_text` to `errors.py`
- [x] Create `mcp_server/shared/saved_projects.py` from `projects.py` plus
      `resolve_project`, `ResolvedProject`, `source_for_url`,
      `not_saved_message` and `ProjectNotSavedError` (MCP-only today)
- [x] Create `mcp_server/shared/ado/connection.py`: an MCP-owned connection
      model with the same fields, aliases and constraints as
      `AdoBacklogRequest`; use it in the ADO tool and in `plan_tools.py`
- [x] Create `tools/ado/ado_fetch_backlog.py` with its own result models (same
      names, field order and aliases as the REST ones), description,
      annotations and `register`
- [x] Delete `api/ado_routes.py`, `api/settings_routes.py`,
      `mcp_server/ado_tools.py`, `projects.py`, the old `ado_*` and
      `credentials.py` services and the moved schemas; retarget `main.py`,
      `server.py` and tests (including `ado_routes.httpx`, the
      `"app.api.ado_routes.…"` strings and the `"app.mcp_server.errors"` logger
      name)

### Verification Plan
- `cd src/server && pytest` → all pass, snapshots unchanged
- Database tests → all pass
- `grep -rnE "app\.(services\.(ado|credentials)|api\.(ado|settings)_routes|mcp_server\.(ado_tools|projects|deps|errors|arguments))" app tests`
  → no output
- `ADO_TEST_URL/PAT/AREA` are not required: `test_ado_live.py` stays skipped

### Phase Summary
Done: `core/ado/`, `core/credentials.py`, the `ado` and `settings` REST slices,
`mcp_server/shared/` and `tools/ado/ado_fetch_backlog.py`.

- **Verification:** 1635 passed, 116 skipped. With PostgreSQL: 1748 passed, 1
  skipped, the 2 known failures. Snapshots unchanged, grep empty. QA passed in
  one cycle.
- **Deviation:** the service functions that moved next to same-named handlers
  are `_create_credential`, `_update_credential` and `_delete_credential`
  (handler names are part of OpenAPI).
- **Decisions:** `to_response` takes the response class; `ado_client`,
  `request_pat` and `resolve_pat` take the `AdoRequest` protocol; `PlanRoute`
  builds its 503 response itself; tools import `saved_projects as projects`.
- QA added `tests/test_saved_project_end_to_end.py`; the developer added
  `tests/test_mcp_ado_models.py` (MCP models match the REST ones).
- **Open minor finding:** `SimpleNamespace` aliases in `test_credentials.py` and
  `test_settings_routes.py` would hide a future monkeypatch on them.


## Phase 4: Release plans (REST and MCP tools), cleanup and docs
Status: Complete
Covers: R1–R8

### API Changes

None.

### Data Model Changes

- None.

### Tasks

- [x] Move `services/plans.py` to `core/plans.py`, replacing its returns of
      `PlanSummary`/`PlanDetail` with core dataclasses (`PlanRecord`,
      `PlanDetailRecord`, same attribute names, UTC datetimes); `delete_plan`
      moves to the delete endpoint
- [x] Create `features/release_plan/schemas.py` (`PlanProjectType`,
      `PlanSummary`, `PlanDetail`, `PlanUpdateRequest`, `PlanCreateRequest`),
      one file per endpoint (`PlanListResponse` in `list_plans.py`) and
      `router.py` with `route_class=PlanRoute`; endpoints map core records to
      their schema. `M`, `_parse_body`, `_error`, `_not_found` and
      `ERROR_RESPONSES` go to `api/shared/release_plan/`
- [x] Move `services/plan_board.py` to
      `mcp_server/shared/release_plan/board_validation.py` and
      `plan_from_backlog.py` to `decisions.py`; make `_state_error` importable
      from `core/plans.py`
- [x] Create `mcp_server/shared/release_plan/`: `results.py` (MCP-owned plan
      summary and detail result models with the same field order, aliases and
      datetime format; `_board_url`, `_summary_result`, `_not_found`),
      `names.py` (`_name_errors`, `_argument_errors`), `hydration.py`
      (`_hydrated_board`, `_valid_board`, `_raw_decisions`, the decision
      argument fields and `_DECISIONS`, the helper advertising the decision
      schema of one tool)
- [x] Create one file per tool under `tools/release_plan/`, each with its
      function, description, annotations, own constants and
      `register(server)`. `update_release_plan.py` takes `_stored_connection`,
      `pat_for_stored_connection`, `STORED_CONNECTION_INVALID`,
      `UPDATE_NAME_SCHEMA` and `PLAN_ID_SCHEMA`
- [x] In `server.py`, register in the current order: list, get, get schema,
      validate, create, update, `ado_fetch_backlog`
- [x] Delete `api/plan_routes.py`, `mcp_server/plan_tools.py`, `app/services/`
      and `app/schemas.py`; retarget `main.py` and tests
- [x] Complete `tests/test_architecture.py`: every file under `app/` is in
      `core`, `api`, `mcp_server` or is `main.py`/`__init__.py`
- [x] Update `docs/architecture.md` (server code map, MCP file table, layout and
      dependency rules), `AGENTS.md` ("Architecture"), `README.md`,
      `.claude/agents/backend-developer.md` and `qa-engineer.md` (paths to
      `app/schemas.py`, `app/api/routes.py`, `app/services/`), and docstrings
      that name old modules (not handler, schema or tool-facing ones: those are
      part of the contract)

### Verification Plan
- `cd src/server && pytest` → all pass; `tests/fixtures/openapi.json` and
  `mcp_contract.json` are unchanged since Phase 1
- Database tests → all pass, including `test_db_migrations.py`
- `python3 -m compileall -q src/server/app` → no errors
- `git diff main -- src/server/tests` → only imports, patch targets, object
  construction and the new contract and architecture tests; no assertion edits
- `grep -rnE "app[./](services|schemas|api[./](routes|plan_routes)|mcp_server[./]plan_tools)" src/server docs README.md AGENTS.md .claude/agents`
  → no output
- `docker compose up --build -d`; `curl http://172.17.0.1:8080/api/health` →
  `{"status":"ok"}` and the server log shows the migrations applied; then
  `docker compose down`

### Phase Summary
Done: `core/plans.py`, the `release_plan` REST slices, the six MCP tool slices
and their `shared` code; `app/services/`, `app/schemas.py` and the old modules
are gone; docs and agent definitions updated.

- **Verification:** 1640 passed, 116 skipped. With PostgreSQL: 1753 passed, 1
  skipped, the 2 known failures. Snapshots unchanged, grep empty, compile and
  client build/tests (1108) pass. Compose smoke test passed under
  `-p vs-smoke` with `AUTH_ENABLED=false` (no OIDC configuration available):
  migrations applied, `/api/health` ok.
- **QA:** two cycles. The first found a Blocker: `create_release_plan` and
  `update_release_plan` had lost `state` in their results, because HEAD passed
  a `PlanDetail` instance through `PlanSummary.model_validate`. Fixed, and
  `update` again validates the stored row before calling Azure DevOps. Contract
  snapshots cover schemas, not result values.
- **Decisions:** the decision `Field` constants are in
  `validate_release_plan.py` (only user); `integer_error` is in
  `update_release_plan.py`; `_delete_plan` follows the Phase 3 renames.
- QA added `tests/test_mcp_stored_board_results.py`.
- **Open minor findings:** `test_architecture.py` detection gaps (Phase 1) and
  the `SimpleNamespace` test aliases (Phase 3).
- **Pre-existing, unchanged:** bare `alembic upgrade head` cannot import `app`
  (`python -m alembic` works), so spec S7 is not literally met;
  `/api/simulate` returns 500 for `num_simulations: "0"`; `/api/ado/*` returns
  500, not 503, when the database is down during the saved-PAT lookup.

