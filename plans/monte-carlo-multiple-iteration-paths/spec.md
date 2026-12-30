# Load Sprint History from Multiple Iteration Paths

## Why

Monte Carlo loads the Azure DevOps sprint history from a single Iteration path.
Users whose history is spread over several branches of the iteration tree need
to pick all of them in one load.

## What Changes?

- **Changed:** the "Load from Azure DevOps" modal selects one Iteration path →
  up to 20, shown in a "Selected paths" list beside the Iteration path tree.
- **New:** paths are added with an "Add" button ("+" icon, beside the search
  field) and removed one by one (bin icon) or with "Remove all".
- **New:** a selected path without resolved work is reported as a warning.
- **Changed:** sprints (Azure DevOps and Excel) are grouped by the last part of
  the Iteration path → by the full path, shown without the project name.
- **Changed:** the Data Source card lists every loaded Iteration path.

## Goals / Non-Goals

**Goals**

- Build one sprint history from several Iteration paths.
- Keep sprints with the same name in different branches apart.

**Non-Goals**

- Release Plan: its modal keeps selecting a single Area or Iteration path.
- Remembering the selected paths between modal openings or page reloads.
- Selecting paths from more than one Azure DevOps project.
- Adding by double-click or drag and drop.

## Decisions

- **Adding:** the user highlights a path in the tree, then presses "Add"
  (rejected: a click in the tree toggles the path).
- **Layout:** tree on the left, selected list on the right, stacked on narrow
  screens (rejected: list below the tree).
- **Parent and child:** both can be selected; each work item is counted once
  (rejected: the parent absorbing its children).
- **Limit:** at most 20 paths.
- **Empty path:** the load succeeds with a warning; it fails only when every
  selected path is empty.
- **Unknown path:** a selected path that no longer exists fails the load.
- **Sprint identity:** for both sources, one sprint per distinct Iteration path,
  also when a single path is selected. The name is the path without its first
  (project) segment (a path with one segment is kept whole), e.g. `Release 1\Sprint 1`. Work directly on the project
  root is named after the project.

## Requirements

### R1: Select several Iteration paths

**Reason:** the history can be spread over several branches.

#### S1: Add paths

- **GIVEN** the user connected to a project in the modal
- **WHEN** they highlight a path in the tree and press "Add"
- **THEN** the path appears, with its full path, at the end of the "Selected
  paths" list
- **AND** "Load sprint history" is enabled

#### S2: Nothing added

- **GIVEN** the selected list is empty
- **WHEN** a path is only highlighted in the tree
- **THEN** "Load sprint history" is disabled

#### S3: Add is not possible

- **GIVEN** no path is highlighted, or the highlighted path is already in the
  list
- **WHEN** the user looks at "Add"
- **THEN** it is disabled

#### S4: Remove paths

- **GIVEN** several paths are in the list
- **WHEN** the user removes one
- **THEN** only that path leaves the list
- **AND** "Remove all" empties the list and disables "Load sprint history"

#### S5: Limit

- **GIVEN** 20 paths are in the list
- **WHEN** the user highlights another one
- **THEN** "Add" is disabled and a message says at most 20 paths can be selected

#### S6: The project changes

- **GIVEN** paths are in the list
- **WHEN** the user picks another project
- **THEN** the list is cleared

#### S7: Reopening the modal

- **GIVEN** the user loaded or cancelled with paths in the list
- **WHEN** they open the modal again
- **THEN** the list is empty

#### S8: While loading

- **GIVEN** the sprint history is loading
- **WHEN** the user tries to add or remove a path
- **THEN** the list cannot be changed

### R2: Load one history from the selected paths

**Reason:** the simulation needs a single combined history.

#### S9: Combined load

- **GIVEN** two paths in different branches are selected
- **WHEN** the user loads the sprint history
- **THEN** the resolved User Stories and Bugs under either path (children
  included) are loaded

#### S10: Overlapping paths

- **GIVEN** a path and one of its children are selected
- **WHEN** the history is loaded
- **THEN** each work item appears once

#### S11: One path is empty

- **GIVEN** one selected path has resolved work and another has none
- **WHEN** the history is loaded
- **THEN** it loads and a toast names the empty path

#### S12: Every path is empty

- **GIVEN** no selected path has resolved User Stories or Bugs
- **WHEN** the user loads
- **THEN** the modal stays open with an error naming the paths

#### S13: A path no longer exists

- **GIVEN** a selected path was deleted in Azure DevOps after Connect
- **WHEN** the user loads
- **THEN** nothing is loaded and the modal shows an error naming the path

#### S14: Too many results

- **GIVEN** the selected paths hold more than 20000 matching work items
- **WHEN** the history is loaded
- **THEN** the first 20000 are loaded with the "narrow the scope" warning
- **AND** no empty-path warning is shown, since a path may be empty only
  because of the cap

### R3: Show the loaded paths

**Reason:** the user must know what the forecast is based on.

#### S15: Data Source card

- **GIVEN** a history was loaded from several paths
- **WHEN** the input form is shown
- **THEN** the Data Source card lists all of them in the order they were added

### R4: Keep sprints with the same name apart

**Reason:** merging "Sprint 1" of two branches inflates its throughput.

#### S16: Same name in two branches

- **GIVEN** an Azure DevOps history with work in `Proj\Release 1\Sprint 1` and
  `Proj\Release 2\Sprint 1`
- **WHEN** the Data Validation step is shown
- **THEN** there are two sprints, `Release 1\Sprint 1` and `Release 2\Sprint 1`,
  each with its own totals
- **AND** they can be excluded from sampling independently

#### S17: Work on the project root

- **GIVEN** resolved work assigned to the project root iteration
- **WHEN** the Data Validation step is shown
- **THEN** its sprint is named after the project

#### S18: Removed

Excel files no longer group by the last part of the path (decided with the user
after Phase 1). Replaced by S19.

#### S19: Excel follows the same rule

- **GIVEN** an Excel file with work in `Proj\Release 1\Sprint 1` and
  `Proj\Release 2\Sprint 1`
- **WHEN** the Data Validation step is shown
- **THEN** there are two sprints, `Release 1\Sprint 1` and `Release 2\Sprint 1`
