import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ADO_CREDENTIALS, makeConnectResponse } from "../../test/adoFixtures";
import { SignedIn } from "../../test/SignedIn";
import { AdoConnectModal } from "./AdoConnectModal";

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });

describe("AdoConnectModal without multiPath", () => {
  beforeEach(() => window.localStorage.clear());
  afterEach(() => {
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });

  it("picks a single path, with no 'Add' button or selected list, and loads it", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", vi.fn(async () => json(makeConnectResponse())));
    const load = vi.fn().mockResolvedValue("data");
    const onLoaded = vi.fn();
    render(
      <SignedIn credentials={ADO_CREDENTIALS}>
        <AdoConnectModal open title="Pick" submitLabel="Create" scopeTypes={["area"]} connectionKey="k" onClose={vi.fn()} load={load} onLoaded={onLoaded} />
      </SignedIn>,
    );
    await user.selectOptions(screen.getByLabelText("Project"), "Proj");
    await user.click(screen.getByRole("button", { name: "Connect" }));
    await user.click(await screen.findByRole("treeitem", { name: /^Team A/ }));

    expect(screen.getByTestId("ado-selected-path")).toHaveTextContent("Selected: Proj\\Team A");
    expect(screen.queryByRole("button", { name: "Add" })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Selected paths" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Create" }));
    await vi.waitFor(() => expect(onLoaded).toHaveBeenCalledTimes(1));
    expect(load.mock.calls[0]?.[0]).toMatchObject({ scopeType: "area", scopePath: "Proj\\Team A" });
    expect(load.mock.calls[0]?.[3]).toEqual([]);
  });
});
