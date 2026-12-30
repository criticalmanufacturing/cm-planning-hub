# Monte Carlo user guide

The Monte Carlo tool (**Estimations → Monte Carlo**, `/monte-carlo`) forecasts
how many sprints are needed to hit a target (Items Resolved or Story Points).
It runs thousands of simulations sampled from a team's historical sprint
throughput. Instead of a single-point estimate, it reports a range of outcomes
(e.g. "95% of simulations reach the target within 8 sprints") with a projected
completion date for each confidence level.

The entry page lets you choose how to import the sprint history (**Import from
an Excel file** or **Import from Azure DevOps**), then a three-step wizard
follows. The **How to Use** button next to the step breadcrumb opens the in-app
help. Results and validation data are kept in memory only, so reloading the
Confirm or Results page sends you back to `/monte-carlo`.

## 1. Data Input

Initially the user selects the data source: an Excel file containing an extract of the sprints historical data or a direct connection to Azure DevOps, using a project and __Personal Access Token__ saved in **Settings**.

When loading from Azure DevOps, pick a project and press **Connect**, then build
the **Selected paths** list: highlight an Iteration path in the tree and press
**+** (Add) beside the search field. You can add up to 20 paths, remove them one
by one with the bin icon or all at once with **Remove all**, and then press **Load sprint history**.

- Child paths are included. Selecting a parent and one of its children is
  allowed; each work item is counted once.
- A selected path with no resolved User Stories or Bugs is reported as a
  warning. The load fails only if all of them are empty, or if a path no longer
  exists.
- The list starts empty every time the dialog is opened.

The user then must fill in the simulation parameters:

| Parameter                            | Required | Description                                                                                                        |
| ------------------------------------ | -------- | ------------------------------------------------------------------------------------------------------------------ |
| Target Type                          | Yes      | "Items Resolved" or "Story Points" — the metric the simulation forecasts against                                   |
| Target Value                         | Yes      | The number of items/story points to reach                                                                          |
| Number of Simulations                | Yes      | How many Monte Carlo runs to perform (capped at 20000). Default: `10000`                                            |
| Sprint Start Date                    | Yes      | Start date of the first simulated sprint                                                                           |
| Sprint Length                        | Yes      | Length of each sprint, in business days. Default: `10` days                                                       |
| Team Capacity Factor                 | Yes      | Team capacity relative to the historical data (default `1.0`). E.g., `1.2` means 20% more capacity than historical |
| Skip Historical Sprint Validation    | No       | Bypasses step 2 and jumps straight to execution                                                                    |
| Exclude Latest Sprints from Sampling | No       | Number of most recent sprints to leave out of the random sampling pool (e.g. to exclude an in-progress sprint)     |

## 2. Data Validation (optional)

Unless skipped, the app validates the uploaded file and parameters, then
summarizes the historical data it parsed — one row per sprint, newest first,
showing items resolved, story points, last resolved date, a recency rank, and
whether that sprint is included in the simulation's sampling pool. The user
reviews this summary and confirms before running the simulation.

For both data sources, each distinct Iteration path is one sprint, named after
the path without its first (project) part, e.g. `Release 1\Sprint 1`. Sprints
with the same name in different branches stay apart. A path with a single part,
such as work directly on the project's root iteration, is kept whole.

Every sprint has a checkbox: checked sprints are sampled. Untick any sprint
that isn't representative (holidays, an incident, low capacity, an outlier).

- **Select all** checks every sprint again and **Clear** unchecks them all.
- Sprints left out by "Exclude Latest Sprints from Sampling" are unchecked and
  locked; lower that number to include them.
- The step shows how many sprints will be sampled. With none left, the
  simulation can't be run.
- The selection is kept while the same data source is loaded, so you can change
  parameters and compare forecasts. Loading a source or file (even the same
  one) clears it, as does reloading the page.
- With "Skip Historical Sprint Validation" ticked the selection is ignored
  (only the latest-sprints setting applies), but it is not lost.

## 3. Simulation Execution

The app runs the requested number of simulations, each one randomly
sampling from the historical sprint data (respecting the sampling-pool
exclusions from steps 1 and 2) until the target is reached or a 50-sprint window
is exceeded. Each sampled Items Resolved / Story Points value is scaled by
the Team Capacity Factor before being compared against the target, so a
factor above 1.0 reaches the target in fewer sprints than the raw
historical data would suggest, and a factor below 1.0 takes more. Results
are presented per confidence level — P50, P70, P85, and P95 — showing the
number of sprints required and the projected completion date (business
days only), including a calendar view, plus a histogram of the full distribution of outcomes.

## Sprint History Excel file format

The uploaded file must contain one worksheet with these columns:

| Column Name        | Data Type | Mandatory | Notes                                                                                                   |
| ------------------ | --------- | --------- | ------------------------------------------------------------------------------------------------------- |
| **State**          | String    | **Yes**   | Only rows where State is `Resolved`, `Done`, or `Closed` (case-sensitive) count toward a sprint         |
| **Iteration Path** | String    | **Yes**   | The sprint is the path without its first part, e.g. `Project\Release 1\Sprint 12` → `Release 1\Sprint 12` |
| **Resolved Date**  | Date      | **Yes**   | Used to determine each sprint's most recent completion date and recency rank. Format: `MM/dd/yyyy [hh:mm]` (time optional), e.g. `03/27/2025 14:30` |
| **Story Points**   | Numeric   | **Yes**   | Defaults to 0 for rows where it's missing                                                               |

Date columns must use the `MM/dd/yyyy [hh:mm]` format (month first; the
time part is optional), e.g. `03/27/2025` or `03/27/2025 14:30`.

If a mandatory column is missing, or the file can't be parsed as Excel, the
app reports the specific problem instead of failing silently.
