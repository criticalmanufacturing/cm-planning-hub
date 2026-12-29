---
name: refine-and-plan
description: Use when a new or changed feature needs its requirements refined and an implementation plan written, starting from a description or a GitHub issue ("issue 12", "read the description of issue 12"). Writes plans/<feature>/spec.md (functional requirements) and plan.md (phased, resumable plan), and updates them when the folder already exists. Use when the user wants to refine a feature, create, design or update a plan, or mentions "refine and plan".
argument-hint: <description of the feature> | issue <number>
disable-model-invocation: true
---

# Refine and Plan

Turn a feature request into two durable files. They, not the conversation, are
the source of truth: any future agent must be able to resume from them with zero
prior context.

```text
plans/<feature-name>/
├── spec.md   # what and why: functional requirements
└── plan.md   # how: phases, checkboxes, verification, summaries
```

Work in this order: **resolve the input → refine → write `spec.md` and `plan.md`**.
Writing these two files is all this skill does: don't change `src/`, don't write
tests and don't start implementing.

## 1. Resolve the input

The input is one of:

- **A description** of a new or changed feature, in the user's words.
- **A GitHub issue** of this repository ("issue 12", "#12", "read the
  description of issue 12", an issue URL). Read it with its comments:
  `gh issue view <number> --comments`. If it can't be read, say why and ask for
  the text; don't guess its content. The issue is a starting point to refine,
  not a finished spec: confirm with the user anything the comments changed or
  contradict.

Then look for existing work before creating anything:

- List `plans/`. If a folder already covers the feature (same topic or same
  issue number), **update its files**; don't create a second folder. If you
  aren't sure it is the same feature, ask.
- Otherwise name a new folder in kebab-case that identifies the feature at a
  glance (`release-plan-duplicate`, not `issue-12` or `new-feature`).
- Older plans are single files (`plans/<name>.md`). Read the related ones for
  context, but don't move or convert them unless asked.

## 2. Refine the requirements

Define the specification and the new or changing requirements **before**
thinking about the implementation.

1. Read the relevant `specs/`, `plans/` and, if needed, the code, to learn the
   current behavior. Don't ask what the repository already answers.
2. Relentlessly ask the user questions until you both share a complete
   understanding with **no gaps**: treat an unasked question as a future bug.
   - Don't stop at the first round; keep going until **no open decision**,
     ambiguity or assumption remains. Probe the edges: scope (in/out),
     dependencies, constraints, success criteria, data, failure cases.
   - Surface every assumption for the user to confirm. If an answer opens a new
     unknown, ask the follow-up; drill down recursively.
   - Use `AskUserQuestion` (or your tool's equivalent) for concrete choices.
3. Once nothing is open, write both files without asking for a final
   confirmation. The user reviews them afterwards and, if needed, asks for an
   update.

The goal is a set of structured functional requirements good enough to generate
the plan from.

## 3. Write `spec.md`

Keep it **functional**: behavior a user or API consumer can observe. Classes,
files, libraries and schemas belong in `plan.md`.

| Section | Content |
| --- | --- |
| **Why** | 1 or 2 sentences on the request. Link the issue, if any. |
| **What Changes?** | Bullet list of changes, specific about new capabilities and requirements, changes and removals. |
| **Goals / Non-Goals** | What this design achieves and what it explicitly excludes. |
| **Decisions** | Functional decisions taken with the user that the plan must respect. |
| **Requirements** | Each with a title, a reason and one or more acceptance criteria scenarios in GIVEN / WHEN / THEN form. |

Number the requirements (`R1`, `R2`, …) and the scenarios (`S1`, `S2`, …) so
the plan can refer to them. Scenario numbers run through the whole spec; they
don't restart in each requirement. When updating a spec, keep the existing
numbers, give new items the next free one, and mark a dropped requirement or
scenario as `Removed` with the reason instead of reusing its number.

Don't stop for a review of `spec.md`: go straight on to `plan.md`, so the user
gets both files at the same time.

### Template

```markdown
# <Feature Title>

## Why

<1-2 sentences. Issue: #<number>, if any.>

## What Changes?

- **New:** <capability or requirement>
- **Changed:** <current behavior> → <new behavior>
- **Removed:** <capability> (<why>)

## Goals / Non-Goals

**Goals**

- <what this design achieves>

**Non-Goals**

- <what is explicitly excluded>

## Decisions

- **<Decision>:** <what was agreed> (<why, or the alternative rejected>)

## Requirements

### R1: <Title>

**Reason:** <why this is needed>

#### S1: <name>

- **GIVEN** <starting state>
- **WHEN** <action or event>
- **THEN** <observable result>
- **AND** <further result, if any>

#### S2: <failure or edge case>

- **GIVEN** …
- **WHEN** …
- **THEN** …
```

### Example

An illustration of the level of detail, not a real requirement:

```markdown
# Duplicate a Release Plan

## Why

Users rebuild a board by hand to try an alternative schedule. They want to copy
a saved plan and change the copy. Issue: #12.

## What Changes?

- **New:** a saved plan can be duplicated from the saved plans list.

## Goals / Non-Goals

**Goals**

- Try an alternative schedule without touching the original plan.

**Non-Goals**

- Comparing or merging two plans.

## Decisions

- **Ownership:** the copy belongs to the user who duplicates it, also when the
  original has no owner (rejected: keeping it unowned).
- **Name:** `<original name> (copy)`, cut to the maximum name length.

## Requirements

### R1: Duplicate a saved plan

**Reason:** an alternative schedule must start from the current board.

#### S1: Copy a visible plan

- **GIVEN** a user sees a saved plan in the list
- **WHEN** they duplicate it
- **THEN** a new plan with the same project and board appears at the top of
  the list
- **AND** the original plan is unchanged

#### S2: The plan no longer exists

- **GIVEN** the plan was deleted after the list was loaded
- **WHEN** the user duplicates it
- **THEN** an error is shown and no plan is created
```

## 4. Write `plan.md`

Generate the plan from `spec.md`. If a technical decision only the
user can make comes up, ask; if it changes behavior, update `spec.md` first.

### Phases

One phase is fine for a small feature. With more than one, make each phase an
**independent, deliverable slice**: it leaves the app working and gives value or
feedback on its own.

- Slice vertically (the client, server and data needed for one behavior), not
  by layer: no "backend phase" followed by a "frontend phase".
- Split with **SPIDR**: **S**pike (an unknown to investigate first), **P**aths
  (main path, then alternatives), **I**nterfaces, **D**ata (subsets or types),
  **R**ules (simple rules first, then the rest).
- Check each phase against **INVEST**: Independent, Negotiable, Valuable,
  Estimable, Small, Testable.
- Say which requirements each phase covers. Every requirement is covered by at
  least one phase.

### API and data model changes

Every phase has both sections; write `None.` when there is nothing to report.

- **API Changes:** a table of the **new, modified or removed contracts** (REST
  routes and MCP tools). A change only in the logic behind a route, with the
  same input and output, is not listed. Below the table, give the request and
  response shapes and the 422 `{errors: [str]}` and other error cases of each
  new or modified contract.
- **Data Model Changes:** changes to the underlying database schema only
  (tables, columns, indexes, constraints), including the migration and what
  happens to existing rows. Changes to in-memory models or to the content of a
  JSON column are not schema changes.

### Template

```markdown
# <Feature Title>

<1-2 sentence goal and scope.> Requirements: [spec.md](spec.md).

## For Future Agents
Read `spec.md` first. As work proceeds: mark checkboxes `- [x]` as items
complete; when a phase is done, set its status to `Complete` and write its
**Phase Summary** (what was done, key decisions, anything needed to continue
with zero context); run the phase's **Verification Plan** and record the result
before moving on.

## Phase 1: <Title>
Status: Not started   <!-- Not started | In progress | Complete -->
Covers: R1, R2

### API Changes

| Change | Contract | Description |
| --- | --- | --- |
| New / Modified / Removed | `<METHOD /api/path>` or MCP `<tool>` | <what differs in input or output> |

<request and response shapes, error cases>

### Data Model Changes

- <table, column or index: change, migration, existing rows>

### Tasks

- [ ] <concrete, actionable item>
- [ ] <concrete, actionable item>

### Verification Plan
- <command/check the agent can run autonomously, with expected result>

### Phase Summary
_(write when phase completes)_

## Phase 2: <Title>
…
```

The plan ends with its last phase: no final recap and no deployment plan.

### Updating an existing plan

Don't rewrite history: leave `Complete` phases, their checkboxes and their
summaries as they are, and put new or changed work in unfinished or new phases.

## 5. Hand over

Give the user the paths of both files and a short summary of the phases, then
stop. Revise the files if they ask for changes.

## Common mistakes

- **Vague items:** each checkbox is a concrete task ("Add retry logic to
  `PaymentClient.Charge`"), not a theme ("improve payments").
- **Untestable requirements:** "the list loads fast" is not a scenario; state
  what is observed.
- **Non-autonomous verification:** give runnable commands with expected output,
  not "test it manually".
- **Wrong location:** always a folder under the repository root's `plans/`.
- **Pre-filling summaries:** phase summaries stay as placeholders until that
  work actually completes.
