# Select Sprints to Exclude from Sampling

Let users include or exclude individual sprints on the Monte Carlo Data
Validation step (issue #26). Client-only change. Requirements:
[spec.md](spec.md).

## For Future Agents
Read `spec.md` first. As work proceeds: mark checkboxes `- [x]` as items
complete; when a phase is done, set its status to `Complete` and write its
**Phase Summary** (what was done, key decisions, anything needed to continue
with zero context); run the phase's **Verification Plan** and record the result
before moving on.

## Phase 1: Sprint selection on Data Validation
Status: Complete   <!-- Not started | In progress | Complete -->
Covers: R1, R2, R3, R4

One phase: the selection, its effect on the simulation and its lifetime are not
useful on their own.

Design notes:

- **No server change.** `/api/simulate` already samples only the records with
  `In Sampling Pool: true`. The Confirm page sends the validate summary with
  that flag set to `serverFlag && !manuallyExcluded`. `params` are unchanged.
- **Don't write the selection into `validation`.** The stored summary keeps the
  server's flag, which is what identifies a locked latest sprint
  (`In Sampling Pool === false`).
- **Skip path (S8)** needs no code: `InputPage` runs the unmodified validate
  response.

### API Changes

None.

### Data Model Changes

None.

### Tasks

- [x] `src/client/src/monteCarloStore.tsx`: add `excludedSprints` (sprint names,
      in memory) and its setter, plus an `initialExcludedSprints` provider prop
      for tests. Clear it inside `setDataSource`, so every new source resets it
      (S13).
- [x] `src/client/src/lib/monteCarlo/selection.ts`: pure functions that sort the
      summary (Recency Rank ascending, then sprint name) and apply the excluded
      names to `In Sampling Pool`, without mutating the input. Names that aren't
      in the summary are ignored.
- [x] `src/client/src/pages/monteCarlo/ConfirmPage.tsx`: add a checkbox column
      (accessible name `Include <sprint>`); locked rows are unchecked, disabled
      and read "No – latest sprint" in "In Sampling Pool?"; other rows read
      "Yes"/"No" from the effective flag. Render rows in the sorted order.
- [x] Same page: "Select all" (empties `excludedSprints`) and "Clear" (adds
      every unlocked sprint, keeping names already there) buttons, and the
      "N of M sprints will be sampled" text.
- [x] Same page: when N is 0, disable "Confirm and Run Simulation" and show the
      message of S10. Send the effective summary to `runSimulation`.
- [x] Use the existing theme tokens (`text-fg-subtle`, `border-line`, …) so the
      controls work in both themes.
- [x] Unit tests: `selection.test.ts`; `ConfirmPage.test.tsx` (S1–S5, S9, S10;
      update the column headers and row order assertions);
      `monteCarloStore.test.tsx` (reset on `setDataSource`).
- [x] Integration tests: exclude a sprint and assert the `/api/simulate` body,
      for an Excel and an Azure DevOps source (S6, S7); skip validation after a
      selection (S8); selection kept after going back and resubmitting, also
      with a changed latest-N (S11, S12); cleared after loading a source (S13).
- [x] Docs: update `docs/monte-carlo.md` (steps 2 and 3), the tips in
      `components/monteCarlo/HelpModal.tsx` and the `monteCarloStore.tsx` row of
      the client state table in `docs/architecture.md`.

### Verification Plan
- `cd src/client && npm test -- --run`: all tests pass.
- `cd src/client && npm run build`: type-check and build succeed.
- `git diff --stat main -- src/server`: empty (no server change).

### Phase Summary
Users can include or exclude each sprint on Data Validation. Client only.

- Done: `excludedSprints` in `monteCarloStore.tsx` (cleared by `setDataSource`),
  pure `sortSummary`/`applySelection` in `lib/monteCarlo/selection.ts`, the
  checkboxes, "Select all"/"Clear", sampled count and empty-pool guard in
  `ConfirmPage.tsx`, the help tips and the docs.
- Decisions: only the table is sorted; `/api/simulate` receives the server's row
  order, so an untouched selection sends the same body as before (S7). Same-rank
  ties use `localeCompare`. A locked row reads "No – latest sprint". An empty
  history shows the same message as S10.
- Tests: unit tests for the selection, store and page;
  `src/MonteCarloSprintSelection.integration.test.tsx` (S6-S8, S11-S13).
- Verification: client build OK; client tests 1134 passed; server compiles,
  1640 passed, 116 skipped; no diff in `src/server`. Not checked visually in a
  browser (light and dark themes).
- Open minor finding: the disabled checkbox of a locked row has no
  `aria-describedby` pointing to the reason shown in its row.
