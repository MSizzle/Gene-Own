import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { DiagnosticsView } from "../main";
import type { Diagnostics, Health } from "../types/api";

const mockHealth: Health = {
  ok: true,
  disclaimer: "...",
  version: "1.0.0",
  git_sha: "abcdef1234567890",
  started_at: "2026-04-25T00:00:00+00:00",
  build_id: "1.0.0+abcdef1",
};

const mockDiagnostics: Diagnostics = {
  ollama: { ok: true, base_url: "http://localhost:11434", default_model: "llama3", models: ["llama3"] },
  storage: {
    database_path: "/tmp/test.duckdb",
    database_size_mb: 1,
    upload_count: 1,
    variant_count: 100,
    high_impact_count: 5,
  },
  uploads: [
    {
      upload_id: "u1",
      filename: "test.vcf",
      status: "completed",
      total_variants: 4,
      processed_variants: 4,
      high_impact_variants: 1,
      created_at: "2026-04-25T00:00:00Z",
      diagnostics: {
        qual_numeric: 3,
        qual_nan_inf_coerced: 1,
        qual_unparseable: 0,
        alt_symbolic: 2,
        alt_breakend: 0,
      },
    },
  ],
  errors: [],
};

describe("DiagnosticsView (UI-06 + PLAT-05 surfacing)", () => {
  it("renders build metadata strip with version, git_sha, started_at, build_id", () => {
    render(<DiagnosticsView diagnostics={mockDiagnostics} uploads={mockDiagnostics.uploads} health={mockHealth} />);
    expect(screen.getByText(/HelixArchive 1\.0\.0/)).toBeTruthy();
    expect(screen.getByText(/sha abcdef1/)).toBeTruthy();
    expect(screen.getByText(/2026-04-25T00:00:00\+00:00/)).toBeTruthy();
    expect(screen.getByText(/1\.0\.0\+abcdef1/)).toBeTruthy();
  });

  it("renders per-upload parser counter table from uploads[].diagnostics", () => {
    render(<DiagnosticsView diagnostics={mockDiagnostics} uploads={mockDiagnostics.uploads} health={mockHealth} />);
    const counterRow = screen.getByTestId("counter-u1");
    expect(counterRow.textContent).toContain("test.vcf");
    expect(counterRow.textContent).toContain("3 numeric");
    expect(counterRow.textContent).toContain("1 nan/inf coerced");
    expect(counterRow.textContent).toContain("2 symbolic ALTs");
  });
});
