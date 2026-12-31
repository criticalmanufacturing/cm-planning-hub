# Release Plan user guide

The Release Plan tool (**Planning → Release Plan**, `/release-plan`) is an
interactive drag-and-drop board for planning which Epics and Features ship in
which release or sprint.

It lays out a plan's Epics and Features on a board:
Epics are columns, and each Feature sits in the row (band) of the milestone
it is planned for, or in **Unplanned**. Plans are created from Azure DevOps
and stored on the server, so they are available from any browser.

The entry page has the **Create from Azure DevOps** card and the list of
**Saved release plans**. Each board has its own address, `/release-plan/<id>`,
so it can be reloaded or sent as a link to someone who has access to it; an
unknown or deleted plan, or one you have no access to, sends you back to
`/release-plan`.

AI agents can also create and update plans: see
[Using the Release Plan from an AI agent](../README.md#using-the-release-plan-from-an-ai-agent-mcp).

## Creating a board

- **Create from Azure DevOps** — choose a project saved in **Settings** (with
  its **Personal Access Token**) and an Area or Iteration Path, and give the
  plan a **Plan name** (pre-filled with `<project> – Feature Release Plan`, up
  to 200 characters). Click **Create board** to build the board from the
  project's backlog; the plan is saved and opened at `/release-plan/<id>`.

## Saved release plans

The entry page lists your plans and the ones shared with you, most recently
modified first, 10 per page (**Previous** / **Next**). Each row shows the plan name (a link that
opens the board), the project (`On Prem · <project>` or
`Collaboration Hub · <project>`), and when it was created and last modified.
**Delete** asks for confirmation and removes the plan permanently, also for the
people it is shared with. Plan names don't have to be unique.

## Sharing a plan

Only you see the plans you create, until you share them:

1. Click **Share** in the plan's row or in the board toolbar.
2. Type the characters of a person's name or email and choose them from
   the suggestions. Only people who have already signed in to the Planning Hub
   can be found. Repeat for everyone you want to add.
3. Click **Share**. Everyone selected gets **Read only** access.

A plan shared with you appears in your list with a **Shared with you** badge and
your access level. Only its owner can share or delete it.

A **Read only** board says so at the top. You can use every view, zoom, the
filters, the work-item details and Export PNG, but you can't change, sync or
save it. Reopen the board to see the owner's latest changes.

AI agents work only on plans you own, not on plans shared with you.

## The board

- **Summary** — one box per milestone (Feature count, size chips, Epics
  completed), one for Unplanned, and one per milestone flag (cumulative
  counts up to that flag).
- **Milestones** — the frozen left column lets you rename, date, reorder or
  delete a milestone (its Features become Unplanned); the **+** between
  milestones inserts a new one or, in Sprints mode, an additional milestone flag.
- **Releases / Sprints** — Releases mode uses free-form milestones; Sprints
  mode creates one milestone per Iteration Path sprint and plans each
  Feature in its sprint. Switching modes (after a confirmation) discards
  manual planning and flags.
- **Planning on the board**:
  - **Drag and drop** — drag an Epic header (or use ◀/▶) to reorder Epics;
    drag a Feature card onto another band to plan it for that milestone, or
    onto another column of the same Epic to reorder it. Valid drop targets
    are highlighted, and Features can't move to another Epic.
  - **Multi-select** — **Ctrl+click** (⌘+click on Mac) Feature cards of one
    Epic to drag them together; a plain click, **Esc** or a click on the
    background clears the selection.
  - **Auto-scroll** while dragging near the board's top or bottom edge, and
    **Zoom** (−/+, **Fit**).
  - **Flip Board** — toggle the board's orientation between horizontal and vertical.
- **Table view** — the same plan as a table, with search, Epic and
  milestone filters, and a milestone select per Feature.
- **Work-item details** — click a Feature card or Epic title to see its
  state, size, milestone, Iteration Path and description.
- **Sync from ADO / Export PNG** — refresh the board from Azure DevOps, or
  download an image of the board.

## Saving

- **Autosave** (toolbar toggle, on by default) saves the plan to the server
  3 seconds after the last change. The setting is remembered per browser and
  applies to every plan.
- With autosave off, use the **Save** button. It also appears when a save
  fails, so you can retry.
- The toolbar shows the status: **Saved**, **Unsaved changes**, **Saving…**
  or **Save failed**.
- Leaving the board with unsaved changes asks you to **Save**, **Discard**
  or **Cancel**; reloading or closing the tab shows the browser's own
  warning.
- If two people edit the same plan, the last save wins.
