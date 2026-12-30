# Load Sprint History from Multiple Iteration Paths

Let Monte Carlo load the Azure DevOps sprint history from up to 20 Iteration
paths, keeping sprints of different branches apart. Requirements:
[spec.md](spec.md).

## For Future Agents
Read `spec.md` first. As work proceeds: mark checkboxes `- [x]` as items
complete; when a phase is done, set its status to `Complete` and write its
**Phase Summary** (what was done, key decisions, anything needed to continue
with zero context); run the phase's **Verification Plan** and record the result
before moving on.

## Phase 1: Separate Azure DevOps sprints by full path
Status: Complete
Covers: R4

### API Changes

None. (`POST /api/validate` keeps its input and output shape; only the `Sprint`
values differ for Azure DevOps items.)

### Data Model Changes

None.

### Tasks

- [x] In `app/api/features/monte_carlo/validate.py`, make
  `parse_sprint_history_items` provide the sprint name (Iteration path without
  its first `\` segment; the whole value when there is only one segment) and
  make `build_sprint_summary` use it, falling back to the last segment for
  Excel data.
- [x] Unit tests in `tests/test_data_processing.py`: same leaf name in two
  branches, project root, Excel unchanged. Update tests and client fixtures
  that expect leaf names for Azure DevOps data.
- [x] Check that long names stay readable in the Data Validation sprint table.
- [x] Update `docs/monte-carlo.md` and `HelpModal.tsx` to describe how sprints
  are named for each source.

### Verification Plan
- `cd src/server && pytest` passes.
- `cd src/client && npm test -- --run && npm run build` passes.

### Phase Summary
- `validate.py`: `parse_sprint_history_items` adds an internal `_sprint_name`
  column (path without the project segment), used by `build_sprint_summary`;
  Excel data falls back to the last segment. API unchanged.
- Client: new `SprintName.tsx` wraps long names only after a `\`; `HelpModal`
  and `docs/monte-carlo.md` describe naming per source.
- Verification (2026-12-29): client build and 1139 tests pass; server 1643
  passed, 116 skipped, 3 failed. The same 3 failed before this work
  (`test_config::test_settings_from_process_environment`,
  `test_contract_snapshot::test_mcp_contract_is_unchanged`,
  `test_mcp_auth_integration` metadata path). Long names checked in a headless
  browser at 1280px and 390px with a mocked API. Real Azure DevOps not tried.
- QA: no Blocker or Major findings, one cycle. Accepted edge case: work on the
  root `Proj` and on a child `Proj\Proj` share the name `Proj` and are merged.
- For Phase 2: the server tests need `requirements.txt` installed in a venv.

## Phase 2: Select several Iteration paths
Status: Complete
Covers: R1, R2, R3

### API Changes

| Change | Contract | Description |
| --- | --- | --- |
| Modified | `POST /api/ado/sprint-history` | `iterationPath: string` → `iterationPaths: string[]`, in request and response |

Request: `{source, projectUrl, pat?, iterationPaths: ["Proj\\Release 1", …]}`.
The server trims the paths, matches them case-insensitively against the tree and
drops repeats, keeping the first.

Response 200: as today, with `iterationPaths` (tree spelling, request order)
instead of `iterationPath`.

422 `{errors: [str]}`:

- `Choose an Iteration path.`: missing, not a list, empty, or with a non-string
  or blank entry.
- `Choose at most 20 Iteration paths.`: more than 20 entries.
- `Unknown Iteration path: <p1>, <p2>.`: every unknown path is named.
- `No resolved User Stories or Bugs were found under Iteration path: <p1>, <p2>.`:
  all paths empty.

Warnings: for each empty path (when others have items and the 20000 cap was not
reached), `No resolved User Stories or Bugs were found under Iteration path: <p>.`

The only consumer is the SPA, shipped with the server, so the old field is not
kept.

### Data Model Changes

None.

### Tasks

Server (`app/api/features/ado/sprint_history.py`):

- [x] Replace `iteration_path` by `iteration_paths` in the request and response
  models and `iteration_path_errors` (messages above, limit constant 20).
- [x] `wiql_query` takes the paths and builds one parenthesised
  `[System.IterationPath] UNDER '…' OR …` clause, escaping quotes.
- [x] `fetch_sprint_history`: resolve and dedupe the paths, fail on unknown
  ones, and add the empty-path warnings (an item belongs to a path when its
  iteration equals it or starts with `path\`, ignoring case).
- [x] Make the WIQL fake in `tests/ado_fakes.py` evaluate the `OR`ed `UNDER`
  clauses; update the sprint-history tests and `tests/fixtures/openapi.json`.

Client:

- [x] `components/ado/AdoConnectModal.tsx`: optional `multiPath: {max}` prop.
  When set, show `PathTree` with an "Add" button and, beside it, a "Selected
  paths" list with a remove button per entry (accessible name includes the
  path), "Remove all", a count and the limit message; two columns stacking on
  narrow screens, wider dialog. Submit needs a non-empty list; `load` receives
  the list as an extra argument. Clear it wherever `scopePath` is cleared, and
  disable its controls while busy. Release Plan behavior stays unchanged.
- [x] `AdoSprintHistoryModal.tsx`: pass `multiPath={{ max: 20 }}` and send
  `iterationPaths`.
- [x] `lib/monteCarlo/types.ts`, `api.ts`, `DataSourcePage.tsx`: use
  `iterationPaths` in the request, response and `DataSource`.
- [x] `DataSourceCard.tsx`: list every path ("Iteration Path" / "Iteration
  Paths" heading).
- [x] Update the Data Source page card text, `HelpModal.tsx`,
  `docs/monte-carlo.md` and `docs/architecture.md` for multiple paths.
- [x] Unit tests for the modal (S1–S8, and single mode unchanged), the card and
  the route (S9–S14); update the existing Monte Carlo ADO tests and fixtures.

### Verification Plan
- `cd src/server && pytest` passes.
- `cd src/client && npm test -- --run && npm run build` passes.
- `grep -rnE "iterationPath\b" src/client/src/lib/monteCarlo` shows only the
  work item's own field.

### Phase Summary
- Server: `sprint_history.py` takes and returns `iterationPaths` (limit 20,
  one `OR`ed WIQL clause, `resolve_paths` / `empty_paths`). The limit counts
  entries as sent, before repeats are dropped.
- Client: `AdoConnectModal` has an optional `multiPath` mode with the new
  `SelectedPaths.tsx`; `load` receives the paths as a fourth argument. In that
  mode `scopePath` holds the first path, and the line under the tree reads
  "Highlighted: …".
- Verification (2026-12-30): client build and 1152 tests pass; server 1673
  passed, 116 skipped, only the 3 failures recorded in Phase 1; the grep shows
  only the work item's `iterationPath`. The two edited database test files ran
  against Postgres: 28 passed, 2 MCP auth tests failed, also on a clean HEAD.
  Layout checked at 1280px and 390px with a mocked API. Real Azure DevOps and
  the docker compose stack not tried.
- QA: no Blocker or Major findings, one cycle. Open minor findings: one short
  toast per empty path piles up with many paths; an added path is not announced
  to screen readers, and the limit message is not linked to "Add".

## Phase 3: Name Excel sprints by full path
Status: Complete
Covers: R4 (S19)

Added after Phase 1; independent of Phase 2.

### API Changes

None. (Only the `Sprint` values of `POST /api/validate` differ for Excel files.)

### Data Model Changes

None.

### Tasks

- [x] `validate.py`: `build_sprint_summary` names every sprint by the Iteration
  path without its first segment; drop the separate Azure DevOps column.
- [x] Update the tests and fixtures that expect Excel leaf names.
- [x] Update `HelpModal.tsx` and `docs/monte-carlo.md` (including the Excel
  column table).

### Verification Plan
- `cd src/server && pytest`: only the 3 failures recorded in Phase 1.
- `cd src/client && npm test -- --run && npm run build` passes.

### Phase Summary
- `build_sprint_summary` applies one naming rule to every source; the separate
  Azure DevOps column from Phase 1 is gone. API unchanged.
- Verification (2026-12-29): client build and 1140 tests pass; server 1647
  passed, 116 skipped, only the 3 failures recorded in Phase 1.
- QA: no Blocker or Major findings, one cycle. Accepted edge cases of the naming
  rule: `Proj` and `Proj\Proj` merge; an Excel file mixing projects merges
  same-named branches; a leading `\` keeps the project part in the name.
