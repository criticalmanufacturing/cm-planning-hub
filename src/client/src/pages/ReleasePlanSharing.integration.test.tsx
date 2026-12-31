// Sharing flows through the real app routes, pages, stores and API client; only `fetch` is mocked at the network boundary.
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, Outlet, RouterProvider, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { appRoutes } from "../App";
import { ToastProvider } from "../components/Toast";
import type { PlanAccess } from "../lib/releasePlan/planTypes";
import { ForecastProvider } from "../monteCarloStore";
import { SettingsProvider } from "../settingsStore";
import { TEST_USER } from "../test/authFixtures";
import { samplePlan } from "../test/releasePlanFixtures";
import { AuthProvider } from "../authStore";

const TIMEOUT = 30_000;
const FIND = { timeout: 5_000 };
const ANA = { id: 7, name: "Ana Silva", email: "ana@example.com" };

const PLANS: ReadonlyArray<{ id: number; name: string; access: PlanAccess }> = [
  { id: 2, name: "Their roadmap", access: "read" },
  { id: 1, name: "My roadmap", access: "owner" },
];

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const summary = (plan: (typeof PLANS)[number]) => ({
  ...plan,
  projectType: "cloud",
  projectName: "Proj",
  createdAt: "2026-10-01T10:00:00Z",
  updatedAt: "2026-10-02T11:30:00Z",
});

interface Call {
  method: string;
  url: string;
  headers: Headers;
  body?: unknown;
}

function fakeServer(shareAnswer: () => Response) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      calls.push({ method, url, headers: new Headers(init?.headers), body: init?.body ? JSON.parse(String(init.body)) : undefined });
      if (method === "GET" && url.startsWith("/api/plan?")) {
        return json({ items: PLANS.map(summary), total: PLANS.length, page: 1, pageSize: 10 });
      }
      if (method === "GET" && url.startsWith("/api/plan/1/share/users?")) {
        return json({ items: [ANA] });
      }
      if (method === "POST" && url === "/api/plan/1/share") {
        return shareAnswer();
      }
      const one = /^\/api\/plan\/(\d+)$/.exec(url);
      const plan = one && PLANS.find((p) => p.id === Number(one[1]));
      if (method === "GET" && plan) {
        return json({ ...summary(plan), state: samplePlan({ name: plan.name }) });
      }
      return json({ errors: ["Unexpected request."] }, 500);
    }),
  );
  return calls;
}

function renderApp(path: string) {
  function LocationProbe() {
    return <div data-testid="location">{useLocation().pathname}</div>;
  }
  const router = createMemoryRouter(
    [{ element: (<><Outlet /><LocationProbe /></>), children: appRoutes }],
    { initialEntries: [path] },
  );
  render(
    <ToastProvider>
      <AuthProvider initialUser={TEST_USER}>
        <SettingsProvider initialItems={[]}>
          <ForecastProvider>
            <RouterProvider router={router} />
          </ForecastProvider>
        </SettingsProvider>
      </AuthProvider>
    </ToastProvider>,
  );
  return router;
}

const location = () => screen.getByTestId("location").textContent;
const shared = () => json({ items: [{ userId: ANA.id, name: ANA.name, email: ANA.email, access: "read" }] });

async function selectAna(user: ReturnType<typeof userEvent.setup>) {
  const dialog = screen.getByRole("dialog", { name: "Share release plan" });
  await user.type(within(dialog).getByRole("combobox", { name: "Search users" }), "ana");
  await user.click(await screen.findByRole("option", { name: /Ana Silva/ }, FIND));
  return dialog;
}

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

describe("sharing a release plan", () => {
  it("shares from the list: search, select, confirm, with the CSRF header and no list change", { timeout: TIMEOUT }, async () => {
    const calls = fakeServer(shared);
    const user = userEvent.setup();
    renderApp("/release-plan");

    await user.click(await screen.findByRole("button", { name: "Share My roadmap" }, FIND));
    expect(screen.queryByRole("button", { name: "Share Their roadmap" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete Their roadmap" })).not.toBeInTheDocument();
    const dialog = await selectAna(user);
    await user.click(within(dialog).getByRole("button", { name: "Share" }));

    expect(await screen.findByText("Plan shared with 1 user(s): My roadmap", undefined, FIND)).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Share My roadmap" })).toHaveFocus();
    const posts = calls.filter((c) => c.method === "POST");
    expect(posts).toHaveLength(1);
    expect(posts[0].body).toEqual({ userIds: [ANA.id], access: "read" });
    expect(posts[0].headers.get("X-Requested-With")).toBe("planning-hub");
    expect(calls.filter((c) => c.url.startsWith("/api/plan?"))).toHaveLength(1);
  });

  it("keeps the dialog and the selection when the board's share is refused", { timeout: TIMEOUT }, async () => {
    fakeServer(() => json({ errors: ["Unknown user: 7."] }, 422));
    const user = userEvent.setup();
    renderApp("/release-plan/1");

    await user.click(await screen.findByRole("button", { name: "Share" }, FIND));
    const dialog = await selectAna(user);
    await user.click(within(dialog).getByRole("button", { name: "Share" }));

    expect(await within(dialog).findByRole("alert", undefined, FIND)).toHaveTextContent("Unknown user: 7.");
    expect(within(dialog).getByRole("button", { name: "Remove Ana Silva" })).toBeEnabled();
  });

  it("opens a shared plan by URL read only, then gives the own plan its editing back", { timeout: TIMEOUT }, async () => {
    const calls = fakeServer(shared);
    const user = userEvent.setup();
    const router = renderApp("/release-plan/2");

    expect(await screen.findByRole("note", undefined, FIND)).toHaveTextContent("This release plan is read only.");
    expect(screen.getByText("Shared with you · Read only")).toBeInTheDocument();
    expect(screen.queryByLabelText("Plan name")).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Table" }));
    expect(screen.queryByRole("combobox", { name: /^Milestone for/ })).not.toBeInTheDocument();
    expect(leaveIsBlocked()).toBe(false);

    await act(async () => void (await router.navigate("/release-plan")));
    await waitFor(() => expect(location()).toBe("/release-plan"));
    await user.click(await screen.findByRole("link", { name: "My roadmap" }, FIND));
    expect(await screen.findByLabelText("Plan name", undefined, FIND)).toHaveValue("My roadmap");
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Share" })).toBeInTheDocument();
    expect(screen.getByRole("switch", { name: "Autosave" })).toBeInTheDocument();
    expect(calls.filter((c) => c.method !== "GET")).toEqual([]);
  });
});
