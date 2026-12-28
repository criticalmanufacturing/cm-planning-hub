---
name: implement
description: Implement a plan from plans/ as written, or a small change described in free text, using the developer and QA subagents
argument-hint: <plans/feature> [phases or tasks] | <description of a small change>
disable-model-invocation: true
---

Implement an existing plan exactly as it is described, or a small change
described in free text.

The **input** is the text the user gave when invoking this skill: whatever
follows `/implement` or `@implement`. Depending on the tool, it is added at the
very end of these instructions or appears only
in the user's message. If `AGENTS.md` sent you here, the input is the user's
request.

## 1. Resolve the input

**No input:** change nothing. Show both ways to use the command, list the files
in `plans/` and stop.

**A plan:** the input starts with a path, a name ending in `.md`, or the name of
a folder or file in `plans/` (`plans/name`, `@plans/name/plan.md`,
`plans/name.md` or `name`).

- A folder `plans/<name>/` means its `plan.md`, with the requirements in the
  `spec.md` beside it. A single `.md` file under `plans/` is an older plan.
- It must resolve to an existing plan. If it doesn't (including a folder
  without `plan.md`), change nothing: say what is wrong, list the plans in
  `plans/` and stop. Don't guess the plan or treat the path as a description.
- Anything after it is the scope: the phases or tasks to implement. Without a
  scope, implement every phase and task that isn't done yet, in the plan's
  order. If the scope names something that isn't in the plan, stop and list the
  plan's phases.
- Read the whole plan and its `spec.md`, if any, including their decisions,
  API contract, "For Future Agents" section and the Phase Summaries of finished
  phases.
- Skip phases marked `Complete` and tasks already checked. If nothing is left in
  scope, say so and stop.
- If the scope depends on an earlier phase that isn't complete, stop and tell
  the user which one.

**A description:** any other text is the goal of the change.

- Read the relevant specs and code first, to judge its size. It must be small:
  one clear goal that fits in a single pass of the workflow below, with no
  design decision left for the user.
- If it is bigger than that (several phases, a new tool, a database migration, a
  change to authentication or security rules), change nothing: explain why and
  suggest writing a plan first. Continue without one only if the user insists.
- If the goal is ambiguous in a way that changes the result, ask before
  starting.
- Don't create a plan file.

Before starting, state in a few lines what you will implement: the plan and its
phases and tasks, or the goal and how you understood it.

## 2. Workflow

You are the **coordinator**: you prepare, delegate, verify and report. You don't
write production code or tests yourself. You edit only the plan and the docs, and
use the shell only to inspect and verify (tests, builds, `git diff`,
`git status`), never to commit, push or stash.

For a plan, run steps 1 to 5 once per phase, in order, and go on to the next
phase without waiting for confirmation. A description is a single pass.

1. **Prepare**
   - Read the relevant `specs/` and `plans/`. For a plan, set the phase's status
     to `In progress`.
   - Split the work into a backend task and a frontend task. If the change
     crosses the API, copy the API contract from the plan word for word, or
     write it once, and give the identical contract to both developers.
   - Record a baseline: `git status --short` and the pass/fail state of the
     verification commands, so failures that were already there are not blamed
     on, or hidden by, this work. In a fresh worktree run
     `cd src/client && npm ci` first.
2. **Develop**
   - Launch `backend-developer` and `frontend-developer` **in parallel** (one
     message, two subagent calls). Give each one the goal, its own task, the
     plan's path (if any), the API contract, the relevant spec sections and the
     files you expect it to touch. Skip an agent only if its side clearly needs
     no change.
   - When they finish, **re-run the verification commands yourself**; never
     advance on an agent's word alone.
   - Exit criteria: the server compiles and its tests pass; the client build
     (type-check) and tests pass; each developer added or updated unit tests for
     its change and no integration/e2e tests; changes stay in each agent's area
     (`git diff --stat`).
   - On failure, send the output back to the responsible developer and verify
     again. Never move on with a red build or test.
3. **QA**
   - Only after Develop passes, launch `qa-engineer` with the goal, the API
     contract, the changed files (`git diff --stat` against the baseline) and
     the relevant specs. It reviews against the specs and best practices, adds
     **integration / end-to-end tests**, never changes production code, and
     reports Blocker / Major / Minor findings.
   - Exit criteria: no open Blocker or Major findings, and the verification
     commands still pass when you re-run them.
4. **Fix loop**
   - Send each Blocker or Major finding back to the responsible developer, check
     the Develop exit criteria again, then re-run QA in full.
   - At most 3 Develop ↔ QA cycles. If defects remain, stop and report to the
     user; don't start the next phase.
   - Minor findings don't block; list them in the final report.
5. **Wrap up**
   - For a plan, run the phase's **Verification Plan** yourself, then update the
     plan as its "For Future Agents" section says: check the finished tasks and
     record the verification result. Once every task in the phase is done and
     verified, write the **Phase Summary** and set the status to `Complete`.
     Otherwise leave it `In progress`.
   - Update the docs if the architecture (`docs/architecture.md`), usage
     (`README.md`, the tool guides in `docs/`) or workflow and deployment
     (`AGENTS.md`) changed.

Verification commands (run from the repo root; all must pass):

```bash
python3 -m compileall -q src/server/app
python3 -m pytest src/server -q
(cd src/client && npm run build && npm test -- --run)
```

## 3. Stay within the request

- Don't add, drop, reorder or reinterpret tasks, and don't widen a described
  change. Report ideas and unrelated problems at the end instead of acting on
  them.
- Settle small open details by following the specs and the existing code, and
  note them in the Phase Summary or the final report.
- Stop and ask when the request can't be followed as written: it contradicts
  itself, a spec or the current code, or it needs a decision only the user can
  make. Don't change a plan's decisions or tasks without the user's agreement.
- Never mark a task done if it was skipped or couldn't be verified. Say so in
  the plan and in the report.
- Don't commit, push or deploy unless the user asks, even if the plan has a
  Deployment Plan.

## 4. Finish

When every phase of a plan is complete, fill in its **Final Recap** and
**Deployment Plan**, if it has those sections (older plans do).

Report, per phase or for the single change: agents used, files changed, tests
added (unit vs. integration/e2e), verification results, Develop ↔ QA cycles,
outstanding minor findings, and any phases or tasks that remain.
