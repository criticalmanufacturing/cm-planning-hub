import type { ReleasePlan } from "./types";

/** Source of a saved plan's project; same codes as `PlanSource.kind` (`onprem` = On Prem, `cloud` = Collaboration Hub). */
export type PlanProjectType = "onprem" | "cloud";

/** The signed-in user's access to a plan. */
export type PlanAccess = "owner" | "write" | "read";

/** A level a plan can be shared with; ownership is never granted by sharing. */
export type ShareAccess = Exclude<PlanAccess, "owner">;

/** A saved plan as listed by `GET /api/plan` (no state). Timestamps are UTC ISO-8601. */
export interface PlanSummary {
  id: number;
  name: string;
  projectType: PlanProjectType;
  projectName: string;
  createdAt: string;
  updatedAt: string;
  access: PlanAccess;
}

/**
 * A saved plan with its board. `state` is the stored JSON as the server
 * returns it: not yet normalized, so callers must run `normalizePlan` on it
 * before use (hence `unknown`, not `ReleasePlan`).
 */
export interface PlanDetail extends PlanSummary {
  state: unknown;
}

/** `PUT /api/plan/{id}` response: the saved plan, without the user's access (the client keeps the one it has). */
export type PlanUpdateResponse = Omit<PlanDetail, "access">;

/** `GET /api/plan?page=N`: one page of summaries, newest update first. */
export interface PlanListResponse {
  items: PlanSummary[];
  total: number;
  page: number;
  pageSize: number;
}

/** `POST /api/plan` body; `state` is the board being saved. */
export interface PlanCreateRequest {
  name: string;
  projectType: PlanProjectType;
  projectName: string;
  state: ReleasePlan;
}

/** `PUT /api/plan/{id}` body (the project is fixed at creation). */
export interface PlanUpdateRequest {
  name: string;
  state: ReleasePlan;
}

/** A registered user a plan can be shared with. */
export interface ShareUser {
  id: number;
  name: string;
  email: string;
}

/** `GET /api/plan/{id}/share/users?search=`: at most 10 users without access to the plan. */
export interface ShareUsersResponse {
  items: ShareUser[];
}

/** `POST /api/plan/{id}/share` body; one level for every user. */
export interface PlanShareRequest {
  userIds: number[];
  access: ShareAccess;
}

/** A user's access to a shared plan. */
export interface PlanShare {
  userId: number;
  name: string;
  email: string;
  access: ShareAccess;
}

/** `POST /api/plan/{id}/share` response: the users just shared with. */
export interface PlanShareResponse {
  items: PlanShare[];
}
