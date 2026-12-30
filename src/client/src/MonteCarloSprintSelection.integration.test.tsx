import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, Outlet, RouterProvider, useLocation, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { appRoutes } from "./App";
import { AuthProvider } from "./authStore";
import { ToastProvider } from "./components/Toast";
import type { SprintSummaryRecord, ValidateResponse } from "./lib/monteCarlo/types";
import { ForecastProvider } from "./monteCarloStore";
import { SettingsProvider } from "./settingsStore";
import { ADO_CREDENTIALS, makeConnectResponse } from "./test/adoFixtures";
import { TEST_USER } from "./test/authFixtures";
import { makeSprintHistory, result } from "./test/monteCarloFixtures";

// QA full-app integration for include/exclude sprints on Data Validation
// (plans/monte-carlo-exclude-sprints): real routes, pages, store and api.ts;
// only `fetch` and the Plotly chart are mocked. Synthetic data only.
vi.mock("./components/monteCarlo/HistogramChart", () => ({ default: () => <div data-testid="histogram" /> }));

/** Current path plus the browser Back button (the wizard has none of its own). */
function RouterProbe() {
  const navigate = useNavigate();
  return (
    <div>
      <div data-testid="location">{useLocation().pathname}</div>
      <button type="button" data-testid="go-back" onClick={() => navigate(-1)} />
    </div>
  );
}

function renderApp() {
  const router = createMemoryRouter(
    [
      {
        element: (
          <>
            <Outlet />
            <RouterProbe />
          </>
        ),
        children: appRoutes,
      },
    ],
    { initialEntries: ["/monte-carlo"] },
  );
  return render(
    <ToastProvider>
      <AuthProvider initialUser={TEST_USER}>
        <SettingsProvider initialItems={ADO_CREDENTIALS}>
          <ForecastProvider>
            <RouterProvider router={router} />
          </ForecastProvider>
        </SettingsProvider>
      </AuthProvider>
    </ToastProvider>,
  );
}

/** Four sprints in the server's order (by name); "Sprint D" is the newest. */
const SPRINTS = ["Sprint A", "Sprint B", "Sprint C", "Sprint D"];

/** Answers like `/api/validate`: the pool flag and params follow the submitted form. */
function validateResponse(form: FormData): ValidateResponse {
  const excludeLatest = Number(form.get("exclude_latest_sprints"));
  const text = (name: string) => String(form.get(name));
  return {
    summary: SPRINTS.map((name, index) => ({
      Sprint: name,
      "Items Resolved": index + 1,
      "Story Points": (index + 1) * 3,
      "Last Resolved Date": `2025-0${index + 1}-10`,
      "Recency Rank": SPRINTS.length - index,
      "In Sampling Pool": SPRINTS.length - index > excludeLatest,
    })),
    params: {
      target_type: text("target_type"),
      target_value: text("target_value"),
      num_simulations: text("num_simulations"),
      exclude_latest_sprints: text("exclude_latest_sprints"),
      sprint_start_date: text("sprint_start_date"),
      sprint_length: text("sprint_length"),
      team_capacity_factor: text("team_capacity_factor"),
      skip_validation: form.has("skip_validation"),
    },
  };
}

interface SimulateBody {
  summary: SprintSummaryRecord[];
  params: ValidateResponse["params"];
}

let validated: ValidateResponse[] = [];
let simulated: SimulateBody[] = [];

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });

async function fakeServer(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  switch (String(input)) {
    case "/api/ado/connect":
      return json(makeConnectResponse());
    case "/api/ado/sprint-history":
      return json(makeSprintHistory());
    case "/api/validate": {
      const response = validateResponse(init.body as FormData);
      validated.push(response);
      return json(response);
    }
    case "/api/simulate":
      simulated.push(JSON.parse(String(init.body)) as SimulateBody);
      return json(result);
    default:
      throw new Error(`unexpected ${String(input)}`);
  }
}

type User = ReturnType<typeof userEvent.setup>;
type Source = "Excel" | "Azure DevOps";

const FLOW_TIMEOUT_MS = 40_000;
const FIND = { timeout: 5_000 };

const location = () => screen.getByTestId("location").textContent;
const include = (sprint: string) => screen.getByRole("checkbox", { name: `Include ${sprint}` });
const uncheckedSprints = () => SPRINTS.filter((name) => !(include(name) as HTMLInputElement).checked);
const lastSimulate = () => simulated[simulated.length - 1];
const excludedFromPool = () => lastSimulate().summary.filter((row) => !row["In Sampling Pool"]).map((row) => row.Sprint);

/** On the data source page: load the history (the same file / Iteration path every time). */
async function loadSource(user: User, source: Source) {
  if (source === "Excel") {
    await user.click(screen.getByRole("button", { name: /Import an Excel file/ }));
    const file = new File(["xlsx"], "Sprint_History.xlsx", { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
    await user.upload(screen.getByLabelText("Sprint history file"), file);
    await user.click(screen.getByRole("button", { name: "Continue" }));
  } else {
    await user.click(screen.getByRole("button", { name: /Load from Azure DevOps/ }));
    const dialog = screen.getByRole("dialog", { name: "Load from Azure DevOps" });
    await user.selectOptions(within(dialog).getByLabelText("Project"), "Proj");
    await user.click(within(dialog).getByRole("button", { name: "Connect" }));
    const tree = await within(dialog).findByRole("tree", { name: "Iteration path" }, FIND);
    await user.click(within(tree).getByRole("treeitem", { name: /^Phase 1/ }));
    await user.click(within(dialog).getByRole("button", { name: "Add" }));
    await user.click(within(dialog).getByRole("button", { name: "Load sprint history" }));
  }
  await waitFor(() => expect(location()).toBe("/monte-carlo/input"), FIND);
}

/** Fills the (freshly mounted) input form, submits and waits for the next step. */
async function submit(user: User, { skip = false, latest = "0", targetType = "Items Resolved" } = {}) {
  await user.selectOptions(screen.getByLabelText(/Target Type/), targetType);
  await user.type(screen.getByLabelText(/Target Value/), "100");
  fireEvent.change(screen.getByLabelText(/Sprint Start Date/), { target: { value: "2026-01-05" } });
  fireEvent.change(screen.getByLabelText(/Exclude Latest Sprints from Sampling/, { selector: "input" }), { target: { value: latest } });
  if (skip) {
    await user.click(screen.getByLabelText(/Skip Historical Sprint Validation/));
  }
  fireEvent.submit(screen.getByRole("button", { name: "Continue" }).closest("form")!);
  if (skip) {
    await screen.findByText("Calendar View", undefined, FIND);
  } else {
    await screen.findByRole("button", { name: "Confirm and Run Simulation" }, FIND);
  }
}

async function run(user: User) {
  await user.click(screen.getByRole("button", { name: "Confirm and Run Simulation" }));
  await screen.findByText("Calendar View", undefined, FIND);
}

async function back(user: User, to: string) {
  await user.click(screen.getByTestId("go-back"));
  await waitFor(() => expect(location()).toBe(to), FIND);
}

async function changeDataSource(user: User) {
  await user.click(screen.getByRole("link", { name: "Change data source" }));
  expect(location()).toBe("/monte-carlo");
}

describe("Monte Carlo – choosing the sampled sprints (full app)", () => {
  beforeEach(() => {
    validated = [];
    simulated = [];
    vi.spyOn(window, "scrollTo").mockImplementation(() => {});
    vi.stubGlobal("fetch", vi.fn(fakeServer));
    window.localStorage.clear();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it.each<[Source, string]>([
    ["Excel", "Items Resolved"],
    ["Excel", "Story Points"],
    ["Azure DevOps", "Items Resolved"],
    ["Azure DevOps", "Story Points"],
  ])("%s source, %s: simulate receives the excluded sprints out of the pool and everything else verbatim (S6)", async (source, targetType) => {
    const user = userEvent.setup();
    renderApp();
    await loadSource(user, source);
    await submit(user, { latest: "1", targetType });

    await user.click(include("Sprint B"));
    expect(screen.getByText("2 of 4 sprints will be sampled")).toBeInTheDocument();
    await run(user);

    const [server] = validated;
    expect(server.params.target_type).toBe(targetType);
    expect(simulated).toHaveLength(1);
    // Same records in the server's order (not the table's), only the flag of Sprint B changed.
    expect(lastSimulate()).toEqual({
      summary: server.summary.map((row) => (row.Sprint === "Sprint B" ? { ...row, "In Sampling Pool": false } : row)),
      params: server.params,
    });
    expect(excludedFromPool()).toEqual(["Sprint B", "Sprint D"]);
  }, FLOW_TIMEOUT_MS);

  it.each<Source>(["Excel", "Azure DevOps"])("%s source without changing a checkbox: simulate gets the validate response verbatim (S7)", async (source) => {
    const user = userEvent.setup();
    renderApp();
    await loadSource(user, source);
    await submit(user, { latest: "1" });
    await run(user);

    expect(lastSimulate()).toEqual(validated[0]);
  }, FLOW_TIMEOUT_MS);

  it("skipping validation ignores the selection, which is still there on the next validation (S8)", async () => {
    const user = userEvent.setup();
    renderApp();
    await loadSource(user, "Excel");
    await submit(user);
    await user.click(include("Sprint A"));
    await user.click(include("Sprint C"));
    await back(user, "/monte-carlo/input");

    await submit(user, { skip: true, latest: "1" });
    expect(location()).toBe("/monte-carlo/results");
    expect(simulated).toHaveLength(1);
    expect(lastSimulate()).toEqual(validated[1]);
    expect(excludedFromPool()).toEqual(["Sprint D"]);

    await back(user, "/monte-carlo/input");
    await submit(user);
    expect(uncheckedSprints()).toEqual(["Sprint A", "Sprint C"]);
    await run(user);
    expect(excludedFromPool()).toEqual(["Sprint A", "Sprint C"]);
  }, FLOW_TIMEOUT_MS);

  it("keeps the selection when returning from Results and when resubmitting from Data Input (S11)", async () => {
    const user = userEvent.setup();
    renderApp();
    await loadSource(user, "Azure DevOps");
    await submit(user);
    await user.click(include("Sprint B"));
    await run(user);

    await back(user, "/monte-carlo/confirm");
    expect(uncheckedSprints()).toEqual(["Sprint B"]);

    // Change the selection and run again without reloading data.
    await user.click(include("Sprint C"));
    await run(user);
    expect(excludedFromPool()).toEqual(["Sprint B", "Sprint C"]);

    await back(user, "/monte-carlo/confirm");
    await back(user, "/monte-carlo/input");
    await submit(user);
    expect(uncheckedSprints()).toEqual(["Sprint B", "Sprint C"]);
    expect(screen.getByText("2 of 4 sprints will be sampled")).toBeInTheDocument();
  }, FLOW_TIMEOUT_MS);

  it("a hand exclusion survives being locked by latest-N, Clear while locked, and unlocking (S12)", async () => {
    const user = userEvent.setup();
    renderApp();
    await loadSource(user, "Excel");
    await submit(user);
    await user.click(include("Sprint D"));
    await back(user, "/monte-carlo/input");

    await submit(user, { latest: "1" });
    expect(include("Sprint D")).toBeDisabled();
    expect(include("Sprint D")).not.toBeChecked();
    await user.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.getByText("0 of 4 sprints will be sampled")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm and Run Simulation" })).toBeDisabled();
    await back(user, "/monte-carlo/input");

    await submit(user);
    expect(include("Sprint D")).toBeEnabled();
    expect(uncheckedSprints()).toEqual(SPRINTS);
    expect(simulated).toHaveLength(0);
  }, FLOW_TIMEOUT_MS);

  it("an untouched hand exclusion is still unchecked after being locked and unlocked (S12)", async () => {
    const user = userEvent.setup();
    renderApp();
    await loadSource(user, "Excel");
    await submit(user);
    await user.click(include("Sprint D"));
    await back(user, "/monte-carlo/input");
    await submit(user, { latest: "1" });
    expect(include("Sprint D")).toBeDisabled();
    await back(user, "/monte-carlo/input");

    await submit(user);
    expect(include("Sprint D")).toBeEnabled();
    expect(uncheckedSprints()).toEqual(["Sprint D"]);
    await run(user);
    expect(excludedFromPool()).toEqual(["Sprint D"]);
  }, FLOW_TIMEOUT_MS);

  it.each<[Source, Source]>([
    ["Excel", "Excel"],
    ["Azure DevOps", "Azure DevOps"],
    ["Excel", "Azure DevOps"],
  ])("loading a source clears the selection: %s then %s (S13)", async (first, second) => {
    const user = userEvent.setup();
    renderApp();
    await loadSource(user, first);
    await submit(user);
    await user.click(include("Sprint B"));
    await back(user, "/monte-carlo/input");

    await changeDataSource(user);
    await loadSource(user, second);
    await submit(user);

    expect(uncheckedSprints()).toEqual([]);
    await run(user);
    expect(lastSimulate()).toEqual(validated[1]);
  }, FLOW_TIMEOUT_MS);
});

// Sprints of both sources are named by their Iteration path, so names hold backslashes.
describe("Monte Carlo – sprints of different branches (full app)", () => {
  const NAMES = ["Proj", "Release 1\\Sprint 1", "Release 2\\Sprint 1"];
  let posted: SimulateBody | undefined;

  async function branchServer(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
    if (String(input) === "/api/validate") {
      const { params } = validateResponse(init.body as FormData);
      const summary = NAMES.map((name, index) => ({
        Sprint: name,
        "Items Resolved": index + 1,
        "Story Points": index + 2,
        "Last Resolved Date": `2025-0${index + 1}-10`,
        "Recency Rank": NAMES.length - index,
        "In Sampling Pool": true,
      }));
      return json({ summary, params });
    }
    if (String(input) === "/api/simulate") {
      posted = JSON.parse(String(init.body)) as SimulateBody;
    }
    return fakeServer(input, init);
  }

  beforeEach(() => {
    posted = undefined;
    vi.spyOn(window, "scrollTo").mockImplementation(() => {});
    vi.stubGlobal("fetch", vi.fn(branchServer));
    window.localStorage.clear();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it.each<Source>(["Excel", "Azure DevOps"])("%s source: excludes one of two same-named sprints, keeps that across Results and posts the full names", async (source) => {
    const user = userEvent.setup();
    renderApp();
    await loadSource(user, source);
    await submit(user);

    await user.click(include("Release 1\\Sprint 1"));
    expect(include("Release 2\\Sprint 1")).toBeChecked();
    expect(screen.getByText("2 of 3 sprints will be sampled")).toBeInTheDocument();
    await run(user);

    expect(posted?.summary.map((row) => [row.Sprint, row["In Sampling Pool"]])).toEqual([
      ["Proj", true],
      ["Release 1\\Sprint 1", false],
      ["Release 2\\Sprint 1", true],
    ]);
    await back(user, "/monte-carlo/confirm");
    expect(include("Release 1\\Sprint 1")).not.toBeChecked();
    expect(include("Release 2\\Sprint 1")).toBeChecked();
  }, FLOW_TIMEOUT_MS);
});
