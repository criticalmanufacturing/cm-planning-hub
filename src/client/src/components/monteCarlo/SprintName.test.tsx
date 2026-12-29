import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SprintName } from "./SprintName";

const segments = (container: HTMLElement) => Array.from(container.querySelectorAll("span"), (span) => span.textContent);

describe("SprintName", () => {
  it("keeps each segment of a path unbroken, with a break opportunity after each backslash", () => {
    const { container } = render(<SprintName name={"Release 1\\Team Alpha\\Sprint 1"} />);
    expect(container).toHaveTextContent("Release 1\\Team Alpha\\Sprint 1");
    expect(segments(container)).toEqual(["Release 1\\", "Team Alpha\\", "Sprint 1"]);
    for (const span of container.querySelectorAll("span")) {
      expect(span).toHaveClass("whitespace-nowrap");
      expect(span.nextElementSibling?.tagName).toBe("WBR");
    }
  });

  it("renders a name without a backslash as a single segment", () => {
    const { container } = render(<SprintName name="Sprint 1" />);
    expect(segments(container)).toEqual(["Sprint 1"]);
  });
});
