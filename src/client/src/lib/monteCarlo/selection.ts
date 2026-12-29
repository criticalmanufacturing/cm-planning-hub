import type { SprintSummaryRecord } from "./types";

/** A copy of the summary ordered by Recency Rank (newest first), then sprint name. */
export function sortSummary(summary: readonly SprintSummaryRecord[]): SprintSummaryRecord[] {
  return [...summary].sort((a, b) => a["Recency Rank"] - b["Recency Rank"] || a.Sprint.localeCompare(b.Sprint));
}

/**
 * A copy of the summary with `In Sampling Pool` false for the excluded sprint
 * names. It only ever removes sprints from the pool, so one the server left out
 * (a latest sprint) stays out. Unknown names are ignored.
 */
export function applySelection(
  summary: readonly SprintSummaryRecord[],
  excludedSprints: readonly string[],
): SprintSummaryRecord[] {
  const excluded = new Set(excludedSprints);
  return summary.map((row) => ({ ...row, "In Sampling Pool": row["In Sampling Pool"] && !excluded.has(row.Sprint) }));
}
