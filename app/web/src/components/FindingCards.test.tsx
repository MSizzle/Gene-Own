import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { FindingCards } from "./FindingCards";
import type { Variant, ExplainResponse } from "../types/api";

const mockVariants: Variant[] = [
  {
    variant_id: "var-test-001",
    upload_id: "up-test-001",
    chrom: "1",
    pos: 1000,
    ref: "A",
    alt: "T",
    is_high_impact: false,
    gene: "BRCA1",
    qual: 60,
    filter: "PASS",
    impact: null,
  },
];

describe("FindingCards", () => {
  it("renders variant gene name and position", () => {
    const mockOnExplain = vi.fn();
    render(
      <FindingCards
        variants={mockVariants}
        explanations={{}}
        onExplain={mockOnExplain}
      />
    );
    expect(screen.getByText("BRCA1")).toBeTruthy();
  });

  it("shows loading text when explanations[id] is the generating sentinel string", () => {
    const mockOnExplain = vi.fn();
    const explanations: Record<string, ExplainResponse | string> = {
      "var-test-001": "Generating local summary...",
    };
    render(
      <FindingCards
        variants={mockVariants}
        explanations={explanations}
        onExplain={mockOnExplain}
      />
    );
    expect(screen.getByText("Generating local summary...")).toBeTruthy();
  });

  it("explain button is present and clickable", async () => {
    const mockOnExplain = vi.fn();
    const user = userEvent.setup();
    render(
      <FindingCards
        variants={mockVariants}
        explanations={{}}
        onExplain={mockOnExplain}
      />
    );
    const btn = screen.getByRole("button", { name: /explain locally/i });
    expect(btn).toBeTruthy();
    await user.click(btn);
    expect(mockOnExplain).toHaveBeenCalledWith("var-test-001");
  });

  it("renders Model declined fallback when entry.refusal && entry.fallback (Phase 3 refusal branch)", () => {
    const mockOnExplain = vi.fn();
    const refusalEntry: ExplainResponse = {
      explanation: "I cannot provide that information.",
      disclaimer: "Research only.",
      warnings: [],
      refusal: true,
      fallback: {
        message: "Fallback data",
        variant: {
          chrom: "1",
          pos: 1000,
          ref: "A",
          alt: "T",
          gene: "BRCA1",
          consequence: null,
          qual: 60,
          filter: "PASS",
          impact_flags: [],
        },
      },
    };
    const explanations: Record<string, ExplainResponse | string> = {
      "var-test-001": refusalEntry,
    };
    render(
      <FindingCards
        variants={mockVariants}
        explanations={explanations}
        onExplain={mockOnExplain}
      />
    );
    // Phase 3 exact refusal string from FindingCards.tsx must be present (D-09 CONTEXT.md)
    expect(
      screen.getByText("Model declined — here's the raw variant record.")
    ).toBeTruthy();
  });

  it("renders advisory banner when entry.warnings.length > 0", () => {
    const mockOnExplain = vi.fn();
    const warningEntry: ExplainResponse = {
      explanation: "This variant may diagnose something.",
      disclaimer: "Research only.",
      warnings: [{ verb: "diagnose", offset: 19, context: "may diagnose" }],
      refusal: false,
      fallback: null,
    };
    const explanations: Record<string, ExplainResponse | string> = {
      "var-test-001": warningEntry,
    };
    render(
      <FindingCards
        variants={mockVariants}
        explanations={explanations}
        onExplain={mockOnExplain}
      />
    );
    // Advisory banner renders "Advisory:" text and shows the forbidden verb
    expect(screen.getByText(/Advisory:/)).toBeTruthy();
    // "diagnose" appears in both the banner and the explanation paragraph — use getAllByText
    expect(screen.getAllByText(/diagnose/).length).toBeGreaterThanOrEqual(1);
  });
});
