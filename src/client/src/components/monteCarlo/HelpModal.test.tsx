import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { HelpModal } from "./HelpModal";

describe("HelpModal", () => {
  it("describes how sprints are named the same way for both data sources", () => {
    render(<HelpModal open onClose={vi.fn()} />);
    const dialog = screen.getByRole("dialog", { name: "How to Use This Application" });
    expect(dialog).toHaveTextContent(
      "With either data source, each sprint is named after its full Iteration path without the project name (e.g. Release 1\\Sprint 1)",
    );
    expect(dialog).toHaveTextContent("Work directly on the project root is named after the project.");
    expect(dialog).toHaveTextContent(
      "e.g. Project\\Release 1\\Sprint 12. The sprint is named after the path without its first (project) segment, here Release 1\\Sprint 12.",
    );
    expect(dialog).toHaveTextContent("A path with only one segment is kept whole.");
    expect(dialog).not.toHaveTextContent(/last segment/i);
  });
});
