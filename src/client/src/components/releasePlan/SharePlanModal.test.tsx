import { act, fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../../lib/monteCarlo/api";
import { searchShareUsers, sharePlan } from "../../lib/releasePlan/planApi";
import type { PlanShareResponse, ShareUser, ShareUsersResponse } from "../../lib/releasePlan/planTypes";
import { renderAt } from "../../test/render";
import { SEARCH_DELAY_MS, SharePlanModal } from "./SharePlanModal";

vi.mock("../../lib/releasePlan/planApi", () => ({ searchShareUsers: vi.fn(), sharePlan: vi.fn() }));

const searchMock = vi.mocked(searchShareUsers);
const shareMock = vi.mocked(sharePlan);

const ANA: ShareUser = { id: 7, name: "Ana Silva", email: "ana@example.com" };
const ANDRE: ShareUser = { id: 9, name: "André Costa", email: "andre@example.com" };

const shared = (...users: ShareUser[]): PlanShareResponse => ({
  items: users.map((u) => ({ userId: u.id, name: u.name, email: u.email, access: "read" })),
});

function Host({ onClose }: { onClose: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Open
      </button>
      <SharePlanModal
        plan={open ? { id: 5, name: "Roadmap" } : null}
        onClose={() => {
          setOpen(false);
          onClose();
        }}
      />
    </>
  );
}

async function openModal() {
  const user = userEvent.setup();
  const onClose = vi.fn();
  renderAt("/release-plan", <Host onClose={onClose} />);
  await user.click(screen.getByRole("button", { name: "Open" }));
  return { user, onClose };
}

const dialog = () => screen.getByRole("dialog", { name: "Share release plan" });
const input = () => screen.getByRole("combobox", { name: "Search users" });
const shareButton = () => within(dialog()).getByRole("button", { name: "Share" });
const findOption = (name: RegExp) => screen.findByRole("option", { name });

beforeEach(() => {
  searchMock.mockReset();
  shareMock.mockReset();
  searchMock.mockResolvedValue({ items: [ANA, ANDRE] });
});

afterEach(() => vi.useRealTimers());

describe("SharePlanModal", () => {
  it("opens with a focused search field, nobody selected and Share disabled", async () => {
    await openModal();
    expect(input()).toHaveFocus();
    expect(input()).toHaveValue("");
    expect(input()).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("list", { name: "Selected users" })).not.toBeInTheDocument();
    expect(shareButton()).toBeDisabled();
    expect(dialog()).toHaveAccessibleDescription(/can view Roadmap but not change it/);
  });

  it("searches 300 ms after typing stops, with the trimmed text, and only from 2 characters", async () => {
    await openModal();
    vi.useFakeTimers();
    const type = (value: string) => fireEvent.change(input(), { target: { value } });
    type(" a ");
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(searchMock).not.toHaveBeenCalled();
    type(" an ");
    await act(() => vi.advanceTimersByTimeAsync(SEARCH_DELAY_MS - 1));
    expect(searchMock).not.toHaveBeenCalled();
    expect(screen.getByText("Searching…")).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(1));
    expect(searchMock).toHaveBeenCalledTimes(1);
    expect(searchMock).toHaveBeenCalledWith(5, "an", expect.any(AbortSignal));
    expect(screen.getAllByRole("option")).toHaveLength(2);
  });

  it("aborts the previous search and ignores its late answer", async () => {
    await openModal();
    vi.useFakeTimers();
    const pending: Array<{ signal?: AbortSignal; resolve: (value: ShareUsersResponse) => void }> = [];
    searchMock.mockImplementation((_id, _term, signal) => new Promise((resolve) => pending.push({ signal, resolve })));
    fireEvent.change(input(), { target: { value: "an" } });
    await act(() => vi.advanceTimersByTimeAsync(SEARCH_DELAY_MS));
    fireEvent.change(input(), { target: { value: "and" } });
    expect(pending[0].signal?.aborted).toBe(true);
    await act(() => vi.advanceTimersByTimeAsync(SEARCH_DELAY_MS));
    await act(async () => pending[1].resolve({ items: [ANDRE] }));
    await act(async () => pending[0].resolve({ items: [ANA] }));
    expect(screen.getAllByRole("option")).toHaveLength(1);
    expect(screen.getByRole("option", { name: /André Costa/ })).toBeInTheDocument();
  });

  it("shows each suggestion's name and email", async () => {
    const { user } = await openModal();
    await user.type(input(), "an");
    const option = await findOption(/Ana Silva/);
    expect(within(option).getByText("ana@example.com")).toBeInTheDocument();
    expect(input()).toHaveAttribute("aria-expanded", "true");
    expect(input()).toHaveAttribute("aria-controls", screen.getByRole("listbox").id);
  });

  it("says when no users were found", async () => {
    searchMock.mockResolvedValue({ items: [] });
    const { user } = await openModal();
    await user.type(input(), "zz");
    expect(await screen.findByText("No users found")).toBeInTheDocument();
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("shows the server's message when the search fails", async () => {
    searchMock.mockRejectedValue(new ApiError(["Search contains invalid characters."], 422));
    const { user } = await openModal();
    await user.type(input(), "an");
    expect(await screen.findByText("Search contains invalid characters.")).toBeInTheDocument();
  });

  it("selects with the mouse, clears the search, stops suggesting the user and removes with X", async () => {
    const { user } = await openModal();
    await user.type(input(), "an");
    await user.click(await findOption(/Ana Silva/));
    expect(input()).toHaveValue("");
    expect(input()).toHaveFocus();
    const list = screen.getByRole("list", { name: "Selected users" });
    expect(within(list).getByText("ana@example.com")).toBeInTheDocument();
    expect(shareButton()).toBeEnabled();

    await user.type(input(), "an");
    await findOption(/André Costa/);
    expect(screen.queryByRole("option", { name: /Ana Silva/ })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Remove Ana Silva" }));
    expect(screen.queryByRole("list", { name: "Selected users" })).not.toBeInTheDocument();
    expect(shareButton()).toBeDisabled();
  });

  it("moves through the suggestions with the arrow keys and selects with Enter", async () => {
    const { user } = await openModal();
    await user.type(input(), "an");
    const first = await findOption(/Ana Silva/);
    const second = screen.getByRole("option", { name: /André Costa/ });
    expect(first).toHaveAttribute("aria-selected", "true");
    expect(input()).toHaveAttribute("aria-activedescendant", first.id);
    await user.keyboard("{ArrowDown}");
    expect(second).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{ArrowDown}");
    expect(first).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{ArrowUp}{Enter}");
    expect(within(screen.getByRole("list", { name: "Selected users" })).getByText("André Costa")).toBeInTheDocument();
    expect(input()).toHaveValue("");
    expect(shareMock).not.toHaveBeenCalled();
  });

  it("Esc closes only the suggestions when they are open, then the dialog", async () => {
    const { user, onClose } = await openModal();
    await user.type(input(), "an");
    await findOption(/Ana Silva/);
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(dialog()).toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    await user.keyboard("{Escape}{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("shares with every selected user as read only, then closes and confirms", async () => {
    shareMock.mockResolvedValue(shared(ANA, ANDRE));
    const { user, onClose } = await openModal();
    for (const name of [/Ana Silva/, /André Costa/]) {
      await user.type(input(), "an");
      await user.click(await findOption(name));
    }
    await user.click(shareButton());
    expect(shareMock).toHaveBeenCalledTimes(1);
    expect(shareMock).toHaveBeenCalledWith(5, { userIds: [7, 9], access: "read" }, expect.any(AbortSignal));
    expect(await screen.findByText("Plan shared with 2 user(s): Roadmap")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("sends one request however often Share is clicked", async () => {
    let resolve: (value: PlanShareResponse) => void = () => undefined;
    shareMock.mockImplementation(() => new Promise((res) => (resolve = res)));
    const { user } = await openModal();
    await user.type(input(), "an");
    await user.click(await findOption(/Ana Silva/));
    const button = shareButton();
    fireEvent.click(button);
    fireEvent.click(button);
    expect(shareMock).toHaveBeenCalledTimes(1);
    expect(button).toBeDisabled();
    expect(button).toHaveTextContent("Sharing…");
    expect(screen.getByRole("button", { name: "Remove Ana Silva" })).toBeDisabled();
    await act(async () => resolve(shared(ANA)));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("stays open with the selection and the errors when sharing fails, and can retry", async () => {
    shareMock.mockRejectedValueOnce(new ApiError(["Unknown user: 7.", "Access must be read."], 422)).mockResolvedValueOnce(shared(ANA));
    const { user, onClose } = await openModal();
    await user.type(input(), "an");
    await user.click(await findOption(/Ana Silva/));
    await user.click(shareButton());
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Unknown user: 7.");
    expect(alert).toHaveTextContent("Access must be read.");
    expect(screen.getByRole("button", { name: "Remove Ana Silva" })).toBeEnabled();
    expect(onClose).not.toHaveBeenCalled();
    await user.click(shareButton());
    expect(await screen.findByText("Plan shared with 1 user(s): Roadmap")).toBeInTheDocument();
  });

  it("starts empty when opened again", async () => {
    const { user } = await openModal();
    await user.type(input(), "an");
    await user.click(await findOption(/Ana Silva/));
    await user.type(input(), "and");
    await user.click(within(dialog()).getByRole("button", { name: "Cancel" }));
    await user.click(screen.getByRole("button", { name: "Open" }));
    expect(input()).toHaveValue("");
    expect(screen.queryByRole("list", { name: "Selected users" })).not.toBeInTheDocument();
    expect(shareButton()).toBeDisabled();
  });
});
