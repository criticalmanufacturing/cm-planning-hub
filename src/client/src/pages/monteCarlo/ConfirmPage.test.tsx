import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../lib/monteCarlo/api";
import { ApiError } from "../../lib/monteCarlo/api";
import type { ValidateResponse } from "../../lib/monteCarlo/types";
import { result, validation } from "../../test/monteCarloFixtures";
import { renderAt } from "../../test/render";
import { ConfirmPage } from "./ConfirmPage";

vi.mock("../../lib/monteCarlo/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../lib/monteCarlo/api")>();
  return { ...actual, simulate: vi.fn() };
});

const simulateMock = vi.mocked(api.simulate);

/** 12 sprints, the newest (Sprint 12) locked as a latest sprint. */
const history: ValidateResponse = {
  ...validation,
  summary: Array.from({ length: 12 }, (_, i) => ({
    Sprint: `Sprint ${String(i + 1).padStart(2, "0")}`,
    "Items Resolved": i + 1,
    "Story Points": i + 2,
    "Last Resolved Date": "2025-01-10",
    "Recency Rank": 12 - i,
    "In Sampling Pool": i < 11,
  })),
};

const include = (sprint: string) => screen.getByRole("checkbox", { name: `Include ${sprint}` });
const poolCell = (sprint: string) => within(screen.getByRole("row", { name: new RegExp(sprint) })).getAllByRole("cell")[6];

describe("ConfirmPage", () => {
  beforeEach(() => {
    simulateMock.mockReset();
  });

  it("redirects to the data source step without validation state", () => {
    renderAt("/monte-carlo/confirm", <ConfirmPage />);
    expect(screen.getByTestId("location")).toHaveTextContent(/^\/monte-carlo$/);
    expect(screen.getByText("data source page")).toBeInTheDocument();
  });

  it("renders the sprint summary table", () => {
    renderAt("/monte-carlo/confirm", <ConfirmPage />, { validation });
    const rows = screen.getAllByRole("row");
    expect(within(rows[0]).getAllByRole("columnheader").map((h) => h.textContent)).toEqual([
      "Include", "Sprint", "Items Resolved", "Story Points", "Last Resolved Date", "Recency Rank", "In Sampling Pool?",
    ]);
    expect(rows).toHaveLength(3);
    // Newest first: Sprint 2 (rank 1) comes before Sprint 1 (rank 2).
    expect(within(rows[1]).getAllByRole("cell").map((c) => c.textContent)).toEqual([
      "", "Sprint 2", "12", "25", "2025-01-24", "1", "No – latest sprint",
    ]);
    expect(within(rows[2]).getAllByRole("cell").map((c) => c.textContent)).toEqual([
      "", "Sprint 1", "10", "21", "2025-01-10", "2", "Yes",
    ]);
  });

  it("keeps Azure DevOps sprints with the same leaf name apart, each excludable on its own", async () => {
    const names = ["Release 1\\Sprint 1", "Release 2\\Sprint 1", "MES Core"];
    const adoValidation: ValidateResponse = {
      ...validation,
      summary: names.map((name, i) => ({
        Sprint: name,
        "Items Resolved": i + 1,
        "Story Points": i + 2,
        "Last Resolved Date": "2025-01-10",
        "Recency Rank": i + 1,
        "In Sampling Pool": true,
      })),
    };
    renderAt("/monte-carlo/confirm", <ConfirmPage />, { validation: adoValidation });
    const rows = screen.getAllByRole("row").slice(1);
    expect(rows.map((row) => within(row).getAllByRole("cell")[1].textContent)).toEqual(names);

    await userEvent.click(include("Release 1\\Sprint 1"));
    expect(include("Release 1\\Sprint 1")).not.toBeChecked();
    expect(include("Release 2\\Sprint 1")).toBeChecked();
    expect(include("MES Core")).toBeChecked();
    expect(screen.getByText("2 of 3 sprints will be sampled")).toBeInTheDocument();
  });

  it("runs the simulation and goes to results", async () => {
    simulateMock.mockResolvedValue(result);
    renderAt("/monte-carlo/confirm", <ConfirmPage />, { validation });
    await userEvent.click(screen.getByRole("button", { name: "Confirm and Run Simulation" }));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent(/^\/monte-carlo\/results$/));
    expect(simulateMock).toHaveBeenCalledWith(validation.summary, validation.params);
  });

  it("shows simulation errors in a toast and stays on the confirm step", async () => {
    simulateMock.mockRejectedValue(new ApiError(["No sprints are available in the sampling pool."], 422));
    renderAt("/monte-carlo/confirm", <ConfirmPage />, { validation });
    await userEvent.click(screen.getByRole("button", { name: "Confirm and Run Simulation" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Simulation error");
    expect(alert).toHaveTextContent("No sprints are available in the sampling pool.");
    expect(screen.getByTestId("location")).toHaveTextContent(/^\/monte-carlo\/confirm$/);
    expect(screen.getByRole("button", { name: "Confirm and Run Simulation" })).toBeEnabled();
  });

  it("checks every sprint but the latest, which is locked", () => {
    renderAt("/monte-carlo/confirm", <ConfirmPage />, { validation });
    expect(include("Sprint 1")).toBeChecked();
    expect(include("Sprint 1")).toBeEnabled();
    expect(include("Sprint 2")).not.toBeChecked();
    expect(include("Sprint 2")).toBeDisabled();
  });

  it("excludes and re-includes a sprint", async () => {
    renderAt("/monte-carlo/confirm", <ConfirmPage />, { validation: history });
    await userEvent.click(include("Sprint 03"));
    expect(include("Sprint 03")).not.toBeChecked();
    expect(poolCell("Sprint 03")).toHaveTextContent(/^No$/);

    await userEvent.click(include("Sprint 03"));
    expect(include("Sprint 03")).toBeChecked();
    expect(poolCell("Sprint 03")).toHaveTextContent(/^Yes$/);
  });

  it("clears and selects all, leaving the locked sprint unchanged", async () => {
    renderAt("/monte-carlo/confirm", <ConfirmPage />, { validation: history, excludedSprints: ["Sprint 03"] });
    await userEvent.click(screen.getByRole("button", { name: "Clear" }));
    for (const box of screen.getAllByRole("checkbox")) {
      expect(box).not.toBeChecked();
    }
    expect(screen.getByText("0 of 12 sprints will be sampled")).toBeInTheDocument();
    expect(include("Sprint 12")).toBeDisabled();

    await userEvent.click(screen.getByRole("button", { name: "Select all" }));
    expect(screen.getByText("11 of 12 sprints will be sampled")).toBeInTheDocument();
    expect(include("Sprint 12")).not.toBeChecked();
    expect(poolCell("Sprint 12")).toHaveTextContent("No – latest sprint");
  });

  it("counts the sprints that will be sampled", async () => {
    renderAt("/monte-carlo/confirm", <ConfirmPage />, { validation: history });
    expect(screen.getByText("11 of 12 sprints will be sampled")).toBeInTheDocument();
    for (const name of ["Sprint 01", "Sprint 02", "Sprint 03"]) {
      await userEvent.click(include(name));
    }
    expect(screen.getByText("8 of 12 sprints will be sampled")).toBeInTheDocument();
  });

  it("simulates with only the checked sprints and leaves the stored summary as it was", async () => {
    simulateMock.mockResolvedValue(result);
    const original = structuredClone(history);
    renderAt("/monte-carlo/confirm", <ConfirmPage />, { validation: history });
    await userEvent.click(include("Sprint 03"));
    await userEvent.click(screen.getByRole("button", { name: "Confirm and Run Simulation" }));

    await waitFor(() => expect(simulateMock).toHaveBeenCalled());
    const [summary, params] = simulateMock.mock.calls[0];
    expect(summary.filter((row) => !row["In Sampling Pool"]).map((row) => row.Sprint)).toEqual(["Sprint 03", "Sprint 12"]);
    expect(summary).toHaveLength(12);
    expect(params).toEqual(history.params);
    expect(history).toEqual(original);
  });

  it.each([
    ["every sprint is excluded or locked", validation, ["Sprint 1"], "0 of 2 sprints will be sampled"],
    ["the history has no completed sprint", { ...validation, summary: [] }, [], "0 of 0 sprints will be sampled"],
  ])("disables the run when %s", (_case, state, excludedSprints, count) => {
    renderAt("/monte-carlo/confirm", <ConfirmPage />, { validation: state, excludedSprints });
    const run = screen.getByRole("button", { name: "Confirm and Run Simulation" });
    expect(run).toBeDisabled();
    expect(run).toHaveAccessibleDescription(/No sprint is left to sample/);
    expect(screen.getByText(/Include a sprint or lower .Exclude Latest Sprints from Sampling./)).toBeInTheDocument();
    expect(screen.getByText(count)).toBeInTheDocument();
  });
});
