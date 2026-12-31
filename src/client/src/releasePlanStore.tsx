import { createContext, useCallback, useContext, useEffect, useMemo, useReducer, type Dispatch, type ReactNode } from "react";
import { planReducer, type PlanAction } from "./lib/releasePlan/reducer";
import type { PlanAccess } from "./lib/releasePlan/planTypes";
import type { ReleasePlan } from "./lib/releasePlan/types";

/** localStorage key of the board autosave of earlier versions; removed once on start (plans now live on the server). */
const LEGACY_STORAGE_KEY = "cmPlanningHub.releasePlan.v1";

interface ReleasePlanState {
  /** The current plan, `null` when no board is open. */
  plan: ReleasePlan | null;
  /** Applies a `PlanAction`; ignored while the plan is read only. */
  dispatch: Dispatch<PlanAction>;
  /** Server id of the saved plan being edited, `null` when no plan is open. */
  planId: number | null;
  /** The signed-in user's access to the open plan, `null` when no plan is open. */
  access: PlanAccess | null;
  /** The open plan can be browsed but not changed. */
  readOnly: boolean;
  /** Makes `plan` the current board, saved on the server as `id`, with the user's `access` to it. */
  loadPlan: (id: number, plan: ReleasePlan, access: PlanAccess) => void;
  /** Closes the board: no plan, no id. */
  clearPlan: () => void;
}

/** The open plan with its server id and access, kept together so the read-only rule always matches the plan. */
interface StoreState {
  plan: ReleasePlan | null;
  planId: number | null;
  access: PlanAccess | null;
}

type StoreAction =
  | { type: "load"; id: number; plan: ReleasePlan; access: PlanAccess }
  | { type: "clear" }
  | { type: "edit"; action: PlanAction };

function storeReducer(state: StoreState, action: StoreAction): StoreState {
  switch (action.type) {
    case "load":
      return { plan: action.plan, planId: action.id, access: action.access };
    case "clear":
      return { plan: null, planId: null, access: null };
    case "edit": {
      // Safety net behind the disabled controls: a read-only plan never changes.
      if (state.access === "read") {
        return state;
      }
      const plan = planReducer(state.plan, action.action);
      return plan === state.plan ? state : { ...state, plan };
    }
  }
}

const ReleasePlanContext = createContext<ReleasePlanState | null>(null);

/**
 * Holds the Release Plan board being edited (`useReducer` over `planReducer`)
 * the server id it is saved under and the user's access to it. In memory only: persistence is the
 * board page's job (`usePlanPersistence`). `initialPlan` / `initialPlanId` /
 * `initialAccess` (tests) start with a board open. On mount it removes the legacy localStorage
 * autosave key. Mounted in `App.tsx` around the routes (not in `main.tsx`).
 */
export function ReleasePlanProvider({
  children,
  initialPlan = null,
  initialPlanId = null,
  initialAccess = "owner",
}: {
  children: ReactNode;
  initialPlan?: ReleasePlan | null;
  initialPlanId?: number | null;
  initialAccess?: PlanAccess;
}) {
  const [{ plan, planId, access }, send] = useReducer(storeReducer, {
    plan: initialPlan,
    planId: initialPlanId,
    access: initialPlan ? initialAccess : null,
  });

  useEffect(() => {
    try {
      window.localStorage.removeItem(LEGACY_STORAGE_KEY);
    } catch {
      // Storage unavailable: nothing to clean up.
    }
  }, []);

  const dispatch = useCallback((action: PlanAction) => send({ type: "edit", action }), []);
  const loadPlan = useCallback((id: number, next: ReleasePlan, level: PlanAccess) => send({ type: "load", id, plan: next, access: level }), []);
  const clearPlan = useCallback(() => send({ type: "clear" }), []);

  const value = useMemo(
    () => ({ plan, dispatch, planId, access, readOnly: access === "read", loadPlan, clearPlan }),
    [plan, dispatch, planId, access, loadPlan, clearPlan],
  );
  return <ReleasePlanContext.Provider value={value}>{children}</ReleasePlanContext.Provider>;
}

/** The Release Plan store; throws outside a `ReleasePlanProvider`. */
export function useReleasePlan(): ReleasePlanState {
  const state = useContext(ReleasePlanContext);
  if (!state) {
    throw new Error("useReleasePlan must be used within a ReleasePlanProvider");
  }
  return state;
}
