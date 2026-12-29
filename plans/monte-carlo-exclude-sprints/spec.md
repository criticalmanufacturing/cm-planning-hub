# Select Sprints to Exclude from Sampling

## Why

Users can only leave the latest N sprints out of the Monte Carlo sampling pool.
They need to leave out any sprint that isn't representative (holidays, an
incident, low capacity, an outlier). Issue: #26.

## What Changes?

- **New:** each sprint on the Data Validation step has a checkbox to include or
  exclude it from sampling, with "Select all" and "Clear" actions.
- **New:** the step shows how many sprints will be sampled.
- **Changed:** the sprint table is sorted newest first (by Recency Rank)
  instead of by sprint name.
- **Changed:** "Confirm and Run Simulation" is disabled when no sprint is left
  to sample (today it is enabled and the server returns an error).

## Goals / Non-Goals

**Goals**

- Leave specific sprints out of a forecast without editing the data source.
- Change the selection and run the forecast again without reloading data.

**Non-Goals**

- Any change to the Results page, including showing the number of sampled
  sprints or the excluded sprints there. This drops "the results make clear how
  many sprints were sampled" from the issue (decided with the user).
- A Back button on the Data Validation step, or keeping the Data Input form
  values when going back to it.
- New columns, such as sprint start/end dates or a first resolved date.
- Saving the selection across page reloads or sessions.
- Suggesting or detecting outliers.

## Decisions

- **Checkbox meaning:** checked = sampled. Every sprint starts checked
  (rejected: checked = excluded).
- **Latest sprints:** a sprint excluded by "Exclude Latest Sprints from
  Sampling" is shown unchecked, disabled and labelled as a latest sprint. It can
  only be included again by lowering that number.
- **Skipped validation:** when "Skip Historical Sprint Validation" is ticked,
  the manual selection is ignored (only the latest-N setting applies). The
  selection is kept for the next time the step is shown.
- **Lifetime:** the selection lasts as long as the loaded data source. Loading
  any source or file, including the same one again, clears it.
- **Identity:** a manual exclusion belongs to the sprint name shown in the
  table.
- **Select all / Clear:** "Select all" removes every manual exclusion. "Clear"
  excludes every sprint that isn't locked as a latest sprint.

## Requirements

### R1: Choose the sprints to sample

**Reason:** sprints that are not representative distort the forecast.

#### S1: Default selection

- **GIVEN** a data source was just loaded
- **WHEN** the user reaches the Data Validation step
- **THEN** every historical sprint is listed with its name, Items Resolved,
  Story Points, Last Resolved Date, Recency Rank and "In Sampling Pool?"
- **AND** every sprint is checked except those excluded by the latest-N setting
- **AND** the rows are ordered by Recency Rank, newest first; sprints with the
  same rank are ordered by name

#### S2: Exclude and re-include a sprint

- **GIVEN** a checked sprint on the Data Validation step
- **WHEN** the user unchecks it
- **THEN** it stays in the list and its "In Sampling Pool?" reads "No"
- **AND** checking it again makes it read "Yes"

#### S3: Select all and Clear

- **GIVEN** some sprints are unchecked
- **WHEN** the user chooses "Select all"
- **THEN** every sprint that isn't a locked latest sprint is checked
- **AND** choosing "Clear" unchecks every sprint that isn't locked

#### S4: A latest sprint is locked

- **GIVEN** "Exclude Latest Sprints from Sampling" is 1
- **WHEN** the user reaches the Data Validation step
- **THEN** the newest sprint is unchecked, its checkbox is disabled and its row
  says it is excluded as a latest sprint
- **AND** "Select all" and "Clear" leave it unchanged

### R2: Simulate with the selected sprints only

**Reason:** the forecast must reflect the selection.

#### S5: Excluded sprints are not sampled

- **GIVEN** some sprints are unchecked and others are locked as latest sprints
- **WHEN** the user runs the simulation
- **THEN** only the checked sprints are sampled

#### S6: Both target types and both sources

- **GIVEN** an Excel file or Azure DevOps source, with target "Items Resolved"
  or "Story Points"
- **WHEN** the user excludes sprints and runs the simulation
- **THEN** the excluded sprints are not sampled

#### S7: No manual selection

- **GIVEN** the user doesn't change any checkbox
- **WHEN** the simulation runs
- **THEN** the sampled sprints are the same as before this feature

#### S8: Validation skipped after a selection

- **GIVEN** the user excluded sprints and went back to Data Input without
  loading another data source
- **WHEN** they submit with "Skip Historical Sprint Validation" ticked
- **THEN** all sprints except the latest N are sampled
- **AND** if they later submit with validation, the earlier exclusions are
  still unchecked

### R3: Show the effective number of sampled sprints

**Reason:** the user must see how much history the forecast will use.

#### S9: The count follows the selection

- **GIVEN** 12 sprints, 1 of them locked as a latest sprint
- **WHEN** the user unchecks 3 others
- **THEN** the step shows "8 of 12 sprints will be sampled"

#### S10: No sprint left

- **GIVEN** every sprint is unchecked or locked, or the history has no
  completed sprint
- **WHEN** the step is shown
- **THEN** "Confirm and Run Simulation" is disabled
- **AND** a message says no sprint is left to sample and that the user must
  include one or lower "Exclude Latest Sprints from Sampling"

### R4: Keep the selection while the data source is loaded

**Reason:** users adjust parameters and compare forecasts without picking the
sprints again.

#### S11: Moving between steps

- **GIVEN** the user excluded sprints
- **WHEN** they go back to Data Input or return from Results, and reach the Data
  Validation step again without loading another data source
- **THEN** the same sprints are unchecked

#### S12: The latest-N setting changes

- **GIVEN** the user unchecked a sprint by hand, and then resubmits with a
  latest-N value that locks it
- **WHEN** they later lower the value so it is no longer locked
- **THEN** the sprint is still unchecked

#### S13: A new data source

- **GIVEN** the user excluded sprints
- **WHEN** they load an Excel file or Azure DevOps history (also the same one)
- **THEN** the selection is cleared
