import { describe, it, expect } from "vitest";
import { cn } from "./utils";

describe("cn", () => {
  it("merges separate class strings", () => {
    const result = cn("px-2", "py-1");
    expect(result).toBe("px-2 py-1");
  });

  it("deduplicates conflicting Tailwind classes (last wins)", () => {
    const result = cn("px-2", "px-4");
    expect(result).toBe("px-4");
  });

  it("handles conditional classes via objects (true includes, false excludes)", () => {
    const result = cn("base", { highlight: true, hidden: false });
    expect(result).toContain("highlight");
    expect(result).not.toContain("hidden");
  });

  it("returns empty string for no arguments", () => {
    const result = cn();
    expect(result).toBe("");
  });
});
