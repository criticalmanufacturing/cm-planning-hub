import { describe, expect, it } from "vitest";
import { applySelection, sortSummary } from "./selection";
import type { SprintSummaryRecord } from "./types";

function sprint(name: string, rank: number, inPool = true): SprintSummaryRecord {
  return {
    Sprint: name,
    "Items Resolved": 1,
    "Story Points": 2,
    "Last Resolved Date": "2025-01-10",
    "Recency Rank": rank,
    "In Sampling Pool": inPool,
  };
}

const summary = [sprint("A", 3), sprint("C", 1, false), sprint("D", 2), sprint("B", 2)];
const flags = (rows: SprintSummaryRecord[]) => rows.map((row) => [row.Sprint, row["In Sampling Pool"]]);

describe("sortSummary", () => {
  it("orders by recency rank, then by name, without mutating the input", () => {
    expect(sortSummary(summary).map((row) => row.Sprint)).toEqual(["C", "B", "D", "A"]);
    expect(summary.map((row) => row.Sprint)).toEqual(["A", "C", "D", "B"]);
  });
});

describe("applySelection", () => {
  it("takes the excluded sprints out of the pool and keeps the order", () => {
    expect(flags(applySelection(summary, ["A", "B"]))).toEqual([["A", false], ["C", false], ["D", true], ["B", false]]);
  });

  it("keeps the server's flags without exclusions and ignores unknown names", () => {
    expect(applySelection(summary, [])).toEqual(summary);
    expect(applySelection(summary, ["Nope"])).toEqual(summary);
  });

  it("does not mutate the input", () => {
    applySelection(summary, ["A"]);
    expect(summary[0]["In Sampling Pool"]).toBe(true);
  });
});
