# Share Release Plans with Other Users

Let the owner of a Release Plan share it with registered users, as Read only or
Full access, and revoke it. Requirements: [spec.md](spec.md).

## For Future Agents
Read `spec.md` first. As work proceeds: mark checkboxes `- [x]` as items
complete; when a phase is done, set its status to `Complete` and write its
**Phase Summary** (what was done, key decisions, anything needed to continue
with zero context); run the phase's **Verification Plan** and record the result
before moving on.

Rules for every phase:

- **Vertical slices.** One file per endpoint in
  `src/server/app/api/features/release_plan/`, with its own request and response
  schemas. A schema used by several slices goes in the module's `schemas.py`.
- **Queries live in the slice that runs them.** Move one to a shared module only
  when more than 3 slices repeat it. REST and MCP tools don't share plan queries
  after Phase 2, because they follow different access rules.
- **No new MCP tools**, and no change to the MCP contract
  (`tests/fixtures/mcp_contract.json` stays the same).
- **The "Local developer" user exists only in `src/server/tests`**, as the
  stand-in for the signed-in user. Nothing in `src/server/app`, `src/client`, the
  migrations or the configuration creates it or refers to it.
- Source comments and test names describe behavior: no file names or `R1`/`S1`.
- Line numbers and names below reflect the code when this plan was written.

Test baseline (2026-12-31, no database): 1674 passed, 116 skipped, 2 failed.
`test_config::test_settings_from_process_environment` and
`test_mcp_auth_integration::test_metadata_is_public_and_correct_on_all_paths[/.well-known/oauth-protected-resource]`
already failed before this work.

**The `db` tests empty the database they run against.** Use a disposable one:

```bash
docker run -d --name ph-test-db -p 55432:5432 -e POSTGRES_USER=planninghub \
  -e POSTGRES_PASSWORD=planninghub -e POSTGRES_DB=planninghub postgres:17
export TEST_DATABASE_URL=postgresql+asyncpg://planninghub:planninghub@172.17.0.1:55432/planninghub
# afterwards: docker rm -f ph-test-db
```

## Phase 1: Every plan has an owner and sign-in is always required
Status: Complete
Covers: R1, R10

### API Changes

None with authentication on: shapes and errors stay the same. The answers that
existed only for `AUTH_ENABLED=false` disappear with the setting: the fixed user
of `GET /api/auth/me`, the 409 of `/api/settings/ado-credentials`, the 503
`Authentication is disabled.` of the login routes, the 404 of
`/.well-known/oauth-protected-resource`, and the open `/api/mcp`.

### Data Model Changes

Migration `0002`:

- `release_plans.owner_id`: nullable → `NOT NULL`.
- `fk_release_plans_owner_id_users`: `ON DELETE SET NULL` → `ON DELETE CASCADE`.
- **Existing rows:** first count the rows with `owner_id IS NULL`. If there are
  any, raise an error with the count and what to do (set `owner_id` to a user, or
  delete the rows). Nothing is changed and the server doesn't start.
- Downgrade: nullable and `SET NULL` again.

### Tasks

- [x] Add `migrations/versions/0002_release_plan_owner_required.py` and update
  `ReleasePlanRow.owner_id` and its comment in `app/core/models.py`.
- [x] Remove `auth_enabled` from `Settings` (`app/core/config.py`) and every branch
  that reads it: `require_user`, `require_csrf`, `_require_enabled` in
  `api/shared/auth/oidc.py`, `McpAuthMiddleware` and
  `protected_resource_metadata`. `auth_config_errors()` always checks, with
  messages like `OIDC_CLIENT_ID is required.`.
- [x] Remove `AUTH_ENABLED` from `docker-compose.yml`, `.env.example` and the Helm
  server deployment.
- [x] `require_user` returns `int`. Change `int | None` to `int` in every route that
  uses it, and in `resolve_pat`.
- [x] `deps.current_user_id()` and `bind_user()` use `int`. With no user bound,
  `current_user_id()` raises, because it can only be a programming error.
- [x] Remove the code for "no user" and "no owner": `_visible` in
  `app/core/plans.py` (use `owner_id == user`), default `owner_id=None`
  arguments, `DEV_USER` and its branch in `me.py`, `NO_USER` and `_user` in
  `api/shared/settings/errors.py`, `AUTH_REQUIRED` and `_user_id` in
  `mcp_server/shared/saved_projects.py`, and the `user_id is None` check in
  `api/shared/ado/connection.py`. Fix the comments that mention them.
- [x] Test setup (`tests/conftest.py` and helpers only):
  - Replace `AUTH_ENABLED=false` with dummy OIDC settings, session secret, Fernet
    key and public URL, set before the app is imported, so the startup check
    passes without a provider.
  - `clean_db` inserts user 1 as "Local developer" (`local-developer`,
    `dev@localhost`), replacing "Test User". `_bypass_auth` keeps overriding
    `require_user` with that id.
  - Add a helper that replaces the MCP token check and binds the same user, for
    the tests that call `/api/mcp` over HTTP. Tests that call tools directly use
    `deps.bind_user`.
- [x] Update the tests that use `auth_enabled` or `AUTH_ENABLED`
  (`git grep -il auth_enabled -- src/server/tests`), and delete those that only
  check the disabled mode.
- [x] Unit tests: without a session or token the app and MCP answer 401, also with
  `AUTH_ENABLED=false` in the environment; startup fails naming each missing
  setting; list, get, update and delete filter on the owner only.
- [x] `db` tests: `0002` applies with owned rows, and fails with the count and no
  change with an unowned row; deleting a user deletes their plans. Replace the
  tests that expect unowned boards or an unbound MCP user
  (`test_plan_ownership.py`, `test_multiuser_integration.py`,
  `test_db_migrations.py`, `test_mcp_plan_tools.py`, `test_mcp_ado_tool.py`).
- [x] Update `docs/architecture.md`: data model, visibility, MCP decisions, and
  remove `AUTH_ENABLED`. Say in `README.md` that running locally needs the OIDC
  settings.

### Verification Plan
- `python3 -m compileall -q src/server/app` exits 0.
- `python3 -m pytest src/server -q` with `TEST_DATABASE_URL` set: only the
  baseline failures, and no `db` test skipped.
- `git grep -nE "unowned|DEV_USER|AUTH_REQUIRED|owner_id: int \| None" -- src/server/app`
  returns nothing.
- `git grep -niE "local.developer|dev@localhost|auth_enabled" -- src/server/app src/server/migrations src/client docker-compose.yml .env.example helm docs`
  returns nothing.
- `cd src/client && npm run build && npm test -- --run` passes.

### Phase Summary
**Done.** Migration `0002` makes `release_plans.owner_id` required with
`ON DELETE CASCADE`, and refuses to run (count in the error, nothing changed)
while plans without an owner exist. `AUTH_ENABLED` and all code for "no user" or
"no owner" are gone: `require_user`, `deps.current_user_id()` and every plan
function work with a plain `int`.

**Notes for the next phases**

- `_visible` is removed: the queries compare `ReleasePlanRow.owner_id` directly.
  REST and MCP still share the plan queries in `app/core/plans.py`; Phase 2
  splits them.
- In a generated (offline) SQL script the migration can't count rows, so it skips
  the check; `NOT NULL` still makes the script fail on such rows.
- Tests: `conftest.py` sets dummy sign-in settings and `clean_db` creates user 1.
  For `/api/mcp` over HTTP use `signed_in_mcp()` from `mcp_helpers.py`; for tools
  called directly use `deps.bind_user`.
- `specs/authentication.md` and `specs/mcp_server.md` still describe
  `AUTH_ENABLED`. `spec.md` takes precedence, so they were left as they are.

**Verification (2026-12-31), all passed**

- `compileall`: exit 0.
- Server tests with a database: 1776 passed, 2 failed (the baseline failures,
  caused by `OIDC_SCOPES` in the shell), 1 skipped (live Azure DevOps smoke test,
  not a `db` test).
- Both searches return nothing, and `mcp_contract.json` is unchanged.
- Client: build passes, 1155 tests passed.
- QA: no Blocker or Major findings, 1 cycle. It added a test that starts the real
  app with a plan without an owner. Not tested: Docker Compose, a real OIDC login
  and rendering the Helm chart.

## Phase 2: Share a plan as Read only
Status: Not started
Covers: R3, R5, R6, R9

The modal has only the Share tab content (no tab bar) and always shares as Read
only. Phase 3 adds the second tab and Phase 4 the level toggles.

### API Changes

| Change | Contract | Description |
| --- | --- | --- |
| New | `GET /api/plan/{id}/share/users?search=` | Users the plan can be shared with |
| New | `POST /api/plan/{id}/share` | Give users access to the plan |
| Modified | `GET /api/plan` | Includes shared plans; each item gains `access` |
| Modified | `GET /api/plan/{id}` | Also answers for shared plans; gains `access` |
| Modified | `POST /api/plan`, `PUT /api/plan/{id}` | Response gains `access`; PUT can answer 403 |
| Modified | `DELETE /api/plan/{id}` | Can answer 403 |

`access` is `"owner" | "write" | "read"`: the signed-in user's access to that
plan. `write` is part of the type from the start but isn't granted until Phase 4.

**`GET /api/plan/{id}/share/users?search=an`**, 200, at most 10, ordered by name
and then email:

```json
{"items": [{"id": 7, "name": "Ana Silva", "email": "ana@example.com"}]}
```

- The text is trimmed and matched against name and email, ignoring case. `%` and
  `_` are plain characters.
- The owner and users who already have access are left out.
- 422 `Type at least 2 characters to search.` (missing or shorter after trimming)
  and `Search contains invalid characters.` (U+0000).

**`POST /api/plan/{id}/share`**, body `{"userIds": [7, 9], "access": "read"}`,
200 with the users just shared with, ordered by name:

```json
{"items": [{"userId": 7, "name": "Ana Silva", "email": "ana@example.com", "access": "read"}]}
```

- Repeated ids count once. All users are added or none.
- A user who already has access (for example, shared from another tab) gets the
  new level.
- 422, every problem reported together: `Choose at least one user.` (missing, not
  a list, empty or with a non-integer), `You can't share a plan with yourself.`,
  `Unknown user: 12.` (one per id) and `Access must be read.`.

**Errors of every plan route with an id:**

| Status | When | Message |
| --- | --- | --- |
| 404 | Unknown plan, or the user has no access | `Release plan not found: {id}.` |
| 403 | Share routes and DELETE, user isn't the owner | `Only the owner can do this.` |
| 403 | PUT with read access | `You have read-only access to this release plan.` |

Access is checked before the 422 checks on the new routes, so they reveal nothing
about a plan the user can't see. 401 and 503 are as today.

### Data Model Changes

Migration `0003`, new table `release_plan_shares`. Existing plans start unshared.

| Column | Definition |
| --- | --- |
| `plan_id` | FK `release_plans.id`, `ON DELETE CASCADE` |
| `user_id` | FK `users.id`, `ON DELETE CASCADE` |
| `access` | `text NOT NULL`, check `access IN ('read', 'write')` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |

Primary key `(plan_id, user_id)` and index `ix_release_plan_shares_user_id`.
Downgrade drops the table.

### Tasks

Server:

- [ ] Add the migration and the `ReleasePlanShare` model.
- [ ] Add `api/shared/release_plan/access.py`: `plan_access(session, plan_id,
  user_id)` returns `owner`, `write`, `read` or None, and `require_owner(...)`
  raises `ApiError` 404 or 403. It is shared because more than 3 slices need it
  (update, delete, search, share, and list and revoke in Phase 3).
- [ ] Add `search_share_users.py` and `share_plan.py`, each with its own schemas
  and queries, and register them in `router.py`. `share_plan` inserts with
  `ON CONFLICT (plan_id, user_id) DO UPDATE` in one transaction and leaves the
  plan's `updated_at` unchanged.
- [ ] Add `access` to `PlanSummary` in the module's `schemas.py`.
- [ ] Move the REST queries into their slices: `list_plans.py` (own and shared
  plans through a left join on the user's shares, with the same order, page size
  and total), `get_plan.py` and `update_plan.py` (write access required).
  `delete_plan.py` uses `require_owner`.
- [ ] Move the owner-only queries into the MCP slices `list_release_plans.py`,
  `get_release_plan.py` and `update_release_plan.py`. `app/core/plans.py` keeps
  what both sides use: `create_plan`, the records, the limits and field checks.
- [ ] Unit tests for each slice, including every error in the table, and a `db`
  test with three users (owner, recipient, stranger) covering list, total,
  paging, get, PUT, DELETE and the MCP tools. Update
  `tests/fixtures/openapi.json`.

Client:

- [ ] `lib/releasePlan/planTypes.ts` and `planApi.ts`: `access`, the share types,
  `searchShareUsers` and `sharePlan`.
- [ ] `releasePlanStore.tsx`: `loadPlan(id, plan, access)`, and expose `access`
  and `readOnly`. In read-only mode `dispatch` ignores every action except the
  store's own load and clear, as a safety net behind the disabled controls.
  Pass `access` from `ReleasePlanBoardPage`, and `owner` from
  `ReleasePlanHomePage`.
- [ ] Add `components/releasePlan/SharePlanModal.tsx`, on `useDialog`, and
  `components/icons/ShareIcon.tsx`. Search waits 300 ms after typing and aborts
  the previous request. The suggestions are an accessible combobox (arrow keys,
  Enter, Esc closes only the panel) with the email in a smaller font under the
  name. Selected users are listed with an X button named `Remove <name>`.
- [ ] `PlanList.tsx`: a Share icon button before Delete for owned plans; for
  shared plans, no Share or Delete, and the "Shared with you" badge with the
  level. `BoardToolbar.tsx`: a Share button for the owner, the same badge
  otherwise. After sharing, close the modal and toast
  `Plan shared with <n> user(s): <plan name>`.
- [ ] Read-only board: a notice above the board and no editing in `BoardToolbar`
  (plan name as text; no Sync, Autosave, save status or Save), `ModeSwitch`,
  `Board` and `FlippedBoard` (no drag, selection or `GapButton`; hint without
  the editing instructions), `EpicHeader`, `FeatureCard`, `MilestoneLabel`,
  `FlagLabel` and `TableView` (milestone as text). Epic and Feature details,
  views, zoom, filters and Export PNG keep working.
- [ ] Unit tests: the modal (search, empty result, select, remove, error, success),
  list and toolbar per access level, and the read-only board in the three views.
- [ ] Update `docs/release-plan.md` (sharing, read-only) and
  `docs/architecture.md` (data model, visibility, routes, MCP scope).

### Verification Plan
- `python3 -m compileall -q src/server/app` exits 0.
- `python3 -m pytest src/server -q` with `TEST_DATABASE_URL` set: only the
  baseline failures. `test_architecture.py` passes.
- `git diff --exit-code -- src/server/tests/fixtures/mcp_contract.json` exits 0.
- `cd src/client && npm run build && npm test -- --run` passes.
- The three-user `db` test shows: the recipient lists and opens the plan with
  `access: "read"`, gets 403 on PUT, DELETE and share; the stranger gets 404 on
  all of them; MCP `get_release_plan` as the recipient answers not found.

### Phase Summary
_(write when phase completes)_

## Phase 3: See and revoke access
Status: Not started
Covers: R8 (S25, S26, S27, S29)

### API Changes

| Change | Contract | Description |
| --- | --- | --- |
| New | `GET /api/plan/{id}/share` | Users the plan is shared with |
| New | `DELETE /api/plan/{id}/share/{userId}` | Revoke a user's access |

- `GET`, 200: `{"items": [{"userId", "name", "email", "access"}]}`, every user,
  ordered by name and then email. Empty list when the plan isn't shared.
- `DELETE`, 204. 404 `This plan is not shared with user {userId}.` when there is
  nothing to revoke.
- Both answer 404 or 403 for non-owners, as in Phase 2.

### Data Model Changes

None.

### Tasks

- [ ] Server: add `list_shares.py` and `revoke_share.py` with their own queries,
  using `require_owner`. The item schema is now used by two slices, so move it to
  the module's `schemas.py`. Revoking leaves `updated_at` unchanged.
- [ ] Client: add `listShares` and `revokeShare` to `planApi.ts`.
- [ ] `SharePlanModal.tsx`: add an accessible tab bar, **Share** (default) and
  **Shared with**. The selection survives switching tabs. The second tab loads
  the list when it is shown, with loading, empty and error (Retry) states, and
  shows name, email, level and a remove button named `Remove access of <name>`.
- [ ] Revoking asks through `ConfirmDialog` (`Remove <name>'s access?`), then
  toasts and refetches the list. A failure toasts the error and refetches too.
- [ ] Unit tests for both slices and the tab (list, empty, error, confirm, cancel,
  already revoked), and a `db` test: after revoking, the recipient's list, get
  and PUT no longer find the plan. Update `tests/fixtures/openapi.json`.
- [ ] Update `docs/release-plan.md` and the route table in `docs/architecture.md`.

### Verification Plan
- `python3 -m compileall -q src/server/app` exits 0.
- `python3 -m pytest src/server -q` with `TEST_DATABASE_URL` set: only the
  baseline failures.
- `cd src/client && npm run build && npm test -- --run` passes.

### Phase Summary
_(write when phase completes)_

## Phase 4: Full access
Status: Not started
Covers: R4, R7, R8 (S28)

### API Changes

| Change | Contract | Description |
| --- | --- | --- |
| Modified | `POST /api/plan/{id}/share` | `access` also accepts `"write"` |

The 422 message becomes `Access must be read or write.`. `GET /api/plan`,
`GET /api/plan/{id}`, `PUT /api/plan/{id}` and `GET /api/plan/{id}/share` now
return `"write"` for these users, with the shape of Phase 2.

### Data Model Changes

None. The check constraint already allows `write`.

### Tasks

- [ ] Server: accept `write` in `share_plan.py`. Check that PUT with `write`
  access updates the plan, keeps `owner_id` and returns `access: "write"`.
- [ ] `SharePlanModal.tsx`: two toggles, **Read only** (on by default) and **Full
  access**, as a radio group styled like the Autosave switch, so exactly one is
  on. The level applies to every selected user.
- [ ] Show "Can edit" for `write` in the badge of the list and the board, and
  "Full access" in the **Shared with** tab.
- [ ] `usePlanPersistence.ts`: on a 403, stop saving, treat nothing as unsaved (no
  leave warning), toast the server's message and call a new `onReadOnly`
  callback. `ReleasePlanBoardPage` then clears the store and fetches the plan
  again; the effect skips the fetch while the store holds the same id, so clear
  it first. The reloaded plan opens in read-only mode.
- [ ] `usePlanPersistence.ts`: the 404 message becomes `This release plan is no
  longer available.`, because access may have been revoked.
- [ ] Unit tests: toggles, both levels in the request, 403 with unsaved changes
  and with a change made during the request, and 404.
- [ ] Integration tests: a `write` recipient saves and the owner reads the change;
  sync by the recipient uses their own PAT, and without one fails without using
  the owner's. Update `tests/fixtures/openapi.json`.
- [ ] Update `docs/release-plan.md` (both levels, last save wins between users).

### Verification Plan
- `python3 -m compileall -q src/server/app` exits 0.
- `python3 -m pytest src/server -q` with `TEST_DATABASE_URL` set: only the
  baseline failures.
- `git diff --exit-code -- src/server/tests/fixtures/mcp_contract.json` exits 0.
- `cd src/client && npm run build && npm test -- --run` passes.

### Phase Summary
_(write when phase completes)_
