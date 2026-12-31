import { act, fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { PlanAccess } from "../../lib/releasePlan/planTypes";
import { planDetail } from "../../test/planServer";
import { samplePlan } from "../../test/releasePlanFixtures";
import { BOARD_TEST_TIMEOUT_MS, renderBoard } from "../../test/renderBoard";
import type { ReleasePlan } from "../../lib/releasePlan/types";

/** The sample board with a dated flag after its first milestone. */
function flaggedPlan(): ReleasePlan {
  const plan = samplePlan();
  return { ...plan, flags: [{ id: "fl_1", name: "Go live", date: "2026-12-01", afterMsId: plan.milestones[0].id }] };
}

const open = (access: PlanAccess, plan = flaggedPlan()) => renderBoard(plan, undefined, access);
const toolbarButton = (name: string) => screen.queryByRole("button", { name });
const notice = () => screen.queryByRole("note");

/** Whether closing the tab would ask for confirmation. */
function leaveIsBlocked(): boolean {
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  return event.defaultPrevented;
}

afterEach(() => {
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

describe("Board page by access level", { timeout: BOARD_TEST_TIMEOUT_MS }, () => {
  it("gives the owner Share and every editing control, with no notice or badge", () => {
    open("owner");
    expect(toolbarButton("Share")).toBeInTheDocument();
    expect(toolbarButton("Sync from ADO")).toBeInTheDocument();
    expect(screen.getByRole("switch", { name: "Autosave" })).toBeInTheDocument();
    expect(screen.getByLabelText("Plan name")).toBeInTheDocument();
    expect(notice()).not.toBeInTheDocument();
    expect(screen.queryByText(/Shared with you/)).not.toBeInTheDocument();
  });

  it("opens the share dialog from the toolbar", async () => {
    open("owner");
    await userEvent.setup().click(screen.getByRole("button", { name: "Share" }));
    expect(screen.getByRole("dialog", { name: "Share release plan" })).toHaveTextContent("Sample Release Plan");
  });

  it("shows a user who can edit the badge instead of Share, and keeps editing", () => {
    open("write");
    expect(screen.getByText("Shared with you · Can edit")).toBeInTheDocument();
    expect(toolbarButton("Share")).not.toBeInTheDocument();
    expect(toolbarButton("Sync from ADO")).toBeInTheDocument();
    expect(screen.getByLabelText("Plan name")).toBeInTheDocument();
    expect(notice()).not.toBeInTheDocument();
  });

  it("shows a read-only notice and badge, the name as text and no save, sync or share controls", () => {
    open("read");
    expect(notice()).toHaveTextContent("This release plan is read only.");
    expect(screen.getByText("Shared with you · Read only")).toBeInTheDocument();
    expect(screen.getByText("Sample Release Plan")).toBeInTheDocument();
    expect(screen.queryByLabelText("Plan name")).not.toBeInTheDocument();
    expect(screen.queryByRole("switch", { name: "Autosave" })).not.toBeInTheDocument();
    expect(screen.queryByTestId("save-status")).not.toBeInTheDocument();
    for (const name of ["Save", "Sync from ADO", "Share"]) {
      expect(toolbarButton(name)).not.toBeInTheDocument();
    }
    expect(screen.getByRole("button", { name: "Export PNG" })).toBeEnabled();
    const modes = within(screen.getByRole("radiogroup", { name: "Milestones as" })).getAllByRole("radio");
    modes.forEach((mode) => expect(mode).toBeDisabled());
  });

  it.each(["standard", "flipped"])("has nothing to edit or drag on the %s board", (orientation) => {
    const { container } = open("read");
    if (orientation === "flipped") {
      fireEvent.click(screen.getByRole("button", { name: "Flip board" }));
    }
    const board = within(screen.getByRole("region", { name: "Board" }));
    expect(container.querySelectorAll('[draggable="true"]')).toHaveLength(0);
    expect(board.queryAllByRole("textbox")).toHaveLength(0);
    expect(board.queryByRole("button", { name: /^(Move|Delete|Insert|Remove|Set flag)/ })).not.toBeInTheDocument();
    expect(container.querySelectorAll('input[type="date"]')).toHaveLength(0);
    expect(board.getByRole("group", { name: "Milestone MVP" })).toHaveTextContent("MVP");
    expect(board.getByRole("group", { name: "Milestone flag Go live" })).toHaveTextContent("Go live");
    const hint = container.querySelector(".hint");
    expect(hint).toHaveTextContent("Click any work item to see its description.");
    expect(hint).not.toHaveTextContent(/Drag|Ctrl|insert/);
  });

  it("opens details instead of selecting on Ctrl+click and on Enter, and keeps zoom", () => {
    const { container } = open("read");
    const card = container.querySelector<HTMLElement>(".fcard");
    if (!card) {
      throw new Error("no card");
    }
    expect(card.title).not.toMatch(/Ctrl/);
    fireEvent.click(card, { ctrlKey: true });
    expect(card).not.toHaveClass("selected");
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Close" }));
    fireEvent.keyDown(card, { key: "Enter" });
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Close" }));
    fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(screen.getByTestId("zoom-value")).toHaveTextContent("110%");
  });

  it("shows milestones as text in the table, with filters and details working", () => {
    open("read");
    fireEvent.click(screen.getByRole("tab", { name: "Table" }));
    const table = within(screen.getByRole("region", { name: "Table" }));
    expect(table.queryByRole("combobox", { name: /^Milestone for/ })).not.toBeInTheDocument();
    expect(table.getAllByText(/^MVP \(/).length).toBeGreaterThan(0);
    fireEvent.change(table.getByRole("combobox", { name: "Filter by milestone" }), { target: { value: "__none" } });
    expect(table.getByRole("status")).toHaveTextContent(/features shown/);
    fireEvent.click(table.getAllByRole("button", { name: /.+/ })[0]);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("loads a plan shared as read only and never saves it or warns on leaving", async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) =>
      new Response(JSON.stringify({ ...planDetail(1, flaggedPlan()), access: "read" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    renderBoard(null);
    expect(await screen.findByRole("region", { name: "Board" })).toBeInTheDocument();
    expect(notice()).toBeInTheDocument();
    vi.useFakeTimers();
    try {
      await act(() => vi.advanceTimersByTimeAsync(10_000));
    } finally {
      vi.useRealTimers();
    }
    expect(fetchMock.mock.calls.filter(([, init]) => init?.method === "PUT")).toHaveLength(0);
    expect(leaveIsBlocked()).toBe(false);
  });
});
