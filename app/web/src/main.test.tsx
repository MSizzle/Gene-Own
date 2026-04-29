import { describe, it, expect, vi, beforeAll } from "vitest";
import { render, screen } from "@testing-library/react";
import { App } from "./main";

// Mock fetch so App() does not actually hit /api/* endpoints.
beforeAll(() => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({}),
  }));
});

describe("App root layout (UI-07 + UI-08)", () => {
  it("renders the research disclaimer text in a fixed-position overlay", () => {
    render(<App />);
    const disclaimer = screen.getByTestId("research-disclaimer");
    expect(disclaimer.textContent).toContain("For Research and Educational Use Only");
    expect(disclaimer.style.position).toBe("fixed");
    expect(disclaimer.style.pointerEvents).toBe("none");
  });

  it("renders the Prometheus watermark in the bottom-right", () => {
    render(<App />);
    const watermark = screen.getByTestId("prometheus-watermark");
    expect(watermark.textContent).toBe("Prometheus");
    expect(watermark.style.position).toBe("fixed");
    expect(watermark.style.pointerEvents).toBe("none");
  });
});
