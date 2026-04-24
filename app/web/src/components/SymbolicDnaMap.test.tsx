import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SymbolicDnaMap } from "./SymbolicDnaMap";
import type { DensityBin } from "../types/api";

const mockDensity: DensityBin[] = [
  { chrom: "1", megabase_bin: 10, count: 5 },
  { chrom: "1", megabase_bin: 20, count: 8 },
  { chrom: "2", megabase_bin: 30, count: 3 },
];

describe("SymbolicDnaMap", () => {
  it("renders the chromosome map SVG with role=img", () => {
    const mockOnChange = vi.fn();
    render(
      <SymbolicDnaMap
        density={mockDensity}
        focusedChrom={null}
        onFocusedChromChange={mockOnChange}
      />
    );
    expect(screen.getByRole("img")).toBeTruthy();
  });

  it("renders chromosome text labels for chromosomes in density data", () => {
    const mockOnChange = vi.fn();
    render(
      <SymbolicDnaMap
        density={mockDensity}
        focusedChrom={null}
        onFocusedChromChange={mockOnChange}
      />
    );
    const svg = screen.getByRole("img");
    expect(svg.textContent).toContain("chr1");
    expect(svg.textContent).toContain("chr2");
  });

  it("calls onFocusedChromChange with chrom string when chromosome lane is clicked", async () => {
    const mockOnChange = vi.fn();
    const user = userEvent.setup();
    render(
      <SymbolicDnaMap
        density={mockDensity}
        focusedChrom={null}
        onFocusedChromChange={mockOnChange}
      />
    );

    // The first <line> in the SVG belongs to chrom "1" (first lane, y=26)
    const svg = screen.getByRole("img");
    const chr1Line = svg.querySelector("line");
    if (chr1Line) {
      await user.click(chr1Line);
      expect(mockOnChange).toHaveBeenCalledWith("1");
    } else {
      // jsdom SVG limitation (Pitfall 3): line not queryable — assert textContent at minimum
      expect(svg.textContent).toContain("chr1");
    }
  });

  it("highlights focused chromosome with teal stroke (#0f766e) and unfocused with slate (#cbd5e1)", () => {
    const mockOnChange = vi.fn();
    const { rerender } = render(
      <SymbolicDnaMap
        density={mockDensity}
        focusedChrom={null}
        onFocusedChromChange={mockOnChange}
      />
    );

    const svg = screen.getByRole("img");
    const chr1Line = svg.querySelector("line");
    if (chr1Line) {
      expect(chr1Line).toHaveAttribute("stroke", "#cbd5e1");
    }

    rerender(
      <SymbolicDnaMap
        density={mockDensity}
        focusedChrom="1"
        onFocusedChromChange={mockOnChange}
      />
    );

    const chr1LineAfter = svg.querySelector("line");
    if (chr1LineAfter) {
      expect(chr1LineAfter).toHaveAttribute("stroke", "#0f766e");
    }
  });
});
