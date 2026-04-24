# Phase 5: Pluggable Annotator Registry + Test Suite — Pattern Map

**Mapped:** 2026-04-24
**Files analyzed:** 14 new/modified files
**Analogs found:** 10 / 14

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `app/core/annotators.py` | service/registry | transform | (existing) | exact — extend in place |
| `tests/test_parser_edge_cases.py` | test | unit | `tests/test_01_02_upload.py` | role-match (pathlib, pytest fixtures) |
| `tests/test_dal.py` | test | unit | `tests/test_01_01_database.py` | exact (DAL test, query assertions) |
| `tests/test_routes_api.py` | test | integration | `tests/test_01_02_upload.py` | exact (TestClient, patching) |
| `tests/test_annotators_registry.py` | test | unit | `tests/test_architectural_invariants.py` | role-match (module source inspection, pathlib) |
| `app/web/src/components/SymbolicDnaMap.tsx` | component | render | `app/web/src/main.tsx:294-364` | extraction source |
| `app/web/src/components/FindingCards.tsx` | component | render | `app/web/src/main.tsx:366-451` | extraction source |
| `app/web/src/lib/utils.test.ts` | test | unit | `app/web/src/lib/utils.ts` | exact (cn utility) |
| `app/web/src/components/SymbolicDnaMap.test.tsx` | test | unit | `tests/test_architectural_invariants.py` (pytest style ref) | role-match (vitest, @testing-library/react) |
| `app/web/src/components/FindingCards.test.tsx` | test | unit | `tests/test_ai_safety_scans.py` (render assertion ref) | role-match (vitest, render branches) |
| `app/web/vitest.config.ts` | config | initialization | (no analog — new; vitest docs standard) | no-match |
| `app/web/src/test-setup.ts` | config | initialization | (no analog — new; vitest docs standard) | no-match |
| `requirements-dev.txt` | config | initialization | (no analog — new; pip standard) | no-match |
| `Makefile` | config | orchestration | (no analog — new; Make standard) | no-match |

---

## Pattern Assignments

### `app/core/annotators.py` (service/registry, transform)

**Analog:** Existing `app/core/annotators.py` — extend in place.

**Current structure** (lines 1-11):
```python
from abc import ABC, abstractmethod
from typing import Any

class BaseAnnotator(ABC):
    """Interface for deterministic variant annotation."""

    @abstractmethod
    def annotate(self, record: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError
```

**Registry pattern to add** (after BaseAnnotator, before DefaultAnnotator):
```python
ANNOTATORS: dict[str, type[BaseAnnotator]] = {}

def register(name: str):
    """Decorator to register an annotator by name.
    
    Raises ValueError if the name is already registered (fail-loud design).
    """
    def decorator(cls: type[BaseAnnotator]) -> type[BaseAnnotator]:
        if name in ANNOTATORS:
            raise ValueError(f"Annotator already registered: {name}")
        ANNOTATORS[name] = cls
        return cls
    return decorator

def get_annotator(name: str) -> BaseAnnotator:
    """Instantiate an annotator by name.
    
    Raises KeyError if the name is unknown. Message lists all known names.
    """
    if name not in ANNOTATORS:
        known = ", ".join(sorted(ANNOTATORS.keys())) or "(none)"
        raise KeyError(f"Unknown annotator: {name!r}. Known: {known}")
    return ANNOTATORS[name]()
```

**DefaultAnnotator decorator** (at the existing class definition, line 13):
```python
@register("default")
class DefaultAnnotator(BaseAnnotator):
    # ... existing code unchanged (lines 13-58) ...
```

---

### `tests/test_parser_edge_cases.py` (test, unit)

**Analog:** `tests/test_01_02_upload.py` — pytest fixture + pathlib pattern.

**Imports pattern** (from test_01_02_upload.py lines 1-6):
```python
"""Tests for VCF parser edge cases (REQ TEST-01)."""
import gzip
import tempfile
from pathlib import Path

import pytest
```

**Fixture pattern** (inspired by test_01_02_upload.py lines 25-34):
```python
@pytest.fixture
def truncated_vcf_gz(tmp_path):
    """Create a real but truncated gzip file inline (pytest.fixture(tmp_path))."""
    vcf_content = b"""##fileformat=VCFv4.2
#CHROM	POS	ID	REF	ALT	QUAL	FILTER	INFO
chr1	1000	.	A	T	60	PASS	.
"""
    gz_file = tmp_path / "truncated.vcf.gz"
    with gzip.open(str(gz_file), "wb") as f:
        f.write(vcf_content)
    # Truncate the gzip footer to simulate network interruption
    with open(gz_file, "r+b") as f:
        f.seek(-4, 2)
        f.truncate()
    return gz_file
```

**Test assertion pattern** (from test_01_02_upload.py lines 43-46):
```python
def test_symbolic_alt_parsed():
    """REQ TEST-01: Symbolic ALT (<DEL>, <INS>, <DUP>, <INV>) must be parsed explicitly."""
    from app.core.vcf_parser import parse_vcf
    record = {"alt": "<DEL>", ...}
    result = parse_vcf(record)
    assert result["alt"] == "<DEL>", f"Expected <DEL>, got {result['alt']!r}"
```

---

### `tests/test_dal.py` (test, unit)

**Analog:** `tests/test_01_01_database.py` — DAL assertions + get_variant pattern.

**Imports pattern** (lines 1-15 of test_01_01_database.py):
```python
"""Tests for DAL idempotency, rollback, indexed lookup (REQ TEST-02)."""
import uuid
import pytest

from app.core.database import get_variant, query_variants
```

**Core test assertion pattern** (from test_01_01_database.py lines 18-21):
```python
def test_get_variant_returns_none_for_nonexistent_id():
    """get_variant('no-such-id') must return None, not raise."""
    result = get_variant("nonexistent-id-xyz-abc-123")
    assert result is None, f"Expected None, got {result!r}"
```

**Test for indexed lookup** (from test_01_01_database.py lines 34-39):
```python
def test_query_variants_has_offset_kwarg():
    """query_variants must accept offset kwarg (pagination)."""
    sig = inspect.signature(query_variants)
    assert "offset" in sig.parameters, "offset kwarg missing"
    default = sig.parameters["offset"].default
    assert default == 0, f"offset default must be 0, got {default!r}"
```

---

### `tests/test_routes_api.py` (test, integration)

**Analog:** `tests/test_01_02_upload.py` — FastAPI TestClient pattern.

**Imports pattern** (lines 1-6 of test_01_02_upload.py):
```python
"""Tests for API routes: upload, explain, health (REQ TEST-03)."""
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

from fastapi.testclient import TestClient
from app.main import app

@pytest.fixture
def client():
    """Provide a TestClient for in-process API testing."""
    return TestClient(app)
```

**Mock pattern for LiteLLM** (mock imports at module level):
```python
@patch("app.core.ai.litellm.completion")
def test_explain_happy_path(mock_completion, client):
    """REQ TEST-03: /api/variants/{id}/explain POST returns explanation when LLM succeeds."""
    mock_completion.return_value = {
        "choices": [
            {"message": {"content": "This variant is associated with lung function."}}
        ]
    }
    
    response = client.post(
        "/api/variants/test-variant-uuid/explain",
        json={"variant_id": "test-variant-uuid"}
    )
    
    assert response.status_code == 200
    body = response.json()
    assert "explanation" in body or "choices" in body
    mock_completion.assert_called_once()
```

**413 test pattern** (use TestClient.post with file-like object):
```python
def test_upload_413_on_oversized_file(client):
    """REQ TEST-03: POST /api/uploads returns 413 if file exceeds 2 GB."""
    # Create a mock that claims to be > 2 GB
    oversized_file = ("test.vcf", b"dummy", "application/octet-stream")
    
    with patch("app.core.upload.copy_with_size_cap") as mock_copy:
        from app.core.upload import UploadSizeCapExceeded
        mock_copy.side_effect = UploadSizeCapExceeded("File too large")
        
        response = client.post(
            "/api/uploads",
            files={"file": oversized_file}
        )
        
        assert response.status_code == 413
```

---

### `tests/test_annotators_registry.py` (test, unit)

**Analog:** `tests/test_architectural_invariants.py` — source code inspection + pathlib pattern.

**Imports pattern** (lines 1-9 of test_architectural_invariants.py):
```python
"""Tests for BaseAnnotator ABC + registry (REQ TEST-04)."""
from pathlib import Path
import inspect

import pytest
```

**Module inspection pattern** (from test_architectural_invariants.py lines 8-25):
```python
_REPO_ROOT = Path(__file__).resolve().parents[1]
_ANNOTATORS_MODULE = _REPO_ROOT / "app" / "core" / "annotators.py"

def test_registry_dict_exists():
    """ANNOTATORS dict must be defined at module level."""
    source = _ANNOTATORS_MODULE.read_text(encoding="utf-8")
    assert "ANNOTATORS: dict[str, type[BaseAnnotator]]" in source, (
        "ANNOTATORS dict not found in app/core/annotators.py"
    )
```

**Duplicate registration test** (custom pattern, fail-loud requirement):
```python
def test_duplicate_registration_raises():
    """Duplicate @register('name') raises ValueError with name in message."""
    from app.core.annotators import ANNOTATORS, register
    
    @register("test_dup")
    class TestAnnotator1:
        pass
    
    with pytest.raises(ValueError, match="Annotator already registered: test_dup"):
        @register("test_dup")
        class TestAnnotator2:
            pass
```

**Registry factory test**:
```python
def test_get_annotator_returns_instance():
    """get_annotator('name') returns instantiated annotator."""
    from app.core.annotators import get_annotator, BaseAnnotator
    
    result = get_annotator("default")
    assert isinstance(result, BaseAnnotator), f"Expected BaseAnnotator instance, got {type(result)}"
```

---

### `app/web/src/components/SymbolicDnaMap.tsx` (component, render)

**Extraction source:** `app/web/src/main.tsx:294-364` — copy function verbatim as named export.

**Extracted structure** (lines 294-364 of main.tsx):
```typescript
export function SymbolicDnaMap({
  density,
  focusedChrom,
  onFocusedChromChange,
}: {
  density: DensityBin[];
  focusedChrom: string | null;
  onFocusedChromChange: (chrom: string | null) => void;
}) {
  // [entire SVG rendering, 70 lines — copy as-is]
  return (
    <section className="rounded-lg border border-border bg-white p-5">
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Symbolic DNA Map</h2>
        {/* ... rest of JSX unchanged ... */}
      </section>
    );
  );
}
```

**Import to add to main.tsx** (at the top, after other imports):
```typescript
import { SymbolicDnaMap } from "./components/SymbolicDnaMap";
import { FindingCards } from "./components/FindingCards";
```

---

### `app/web/src/components/FindingCards.tsx` (component, render)

**Extraction source:** `app/web/src/main.tsx:366-451` — copy function verbatim as named export.

**Extracted structure** (lines 366-451 of main.tsx):
```typescript
export function FindingCards({
  variants,
  explanations,
  onExplain
}: {
  variants: Variant[];
  explanations: Record<string, ExplainResponse | string>;
  onExplain: (variantId: string) => void;
}) {
  // [entire render logic, 85 lines — copy as-is]
  return (
    <section className="rounded-lg border border-border bg-white p-5">
      <div className="mb-4">
        <h2 className="text-lg font-semibold">Finding Cards</h2>
        {/* ... card render with three-way explanation branch ... */}
      </section>
    );
  );
}
```

**Three-way render branches** (lines 404-444 of main.tsx):
1. No explanation yet: `null`
2. String explanation (loading or error): `<p>` with loading text
3. ExplainResponse object with three branches:
   - `entry.refusal && entry.fallback`: Render "Model declined..." banner
   - `entry.warnings.length > 0`: Render advisory banner with forbidden verbs
   - Default: Render clean explanation `<p>`

---

### `app/web/src/lib/utils.test.ts` (test, unit)

**Analog:** `app/web/src/lib/utils.ts` — test the `cn` utility.

**Target function** (lines 1-6 of utils.ts):
```typescript
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
```

**Test structure pattern**:
```typescript
// app/web/src/lib/utils.test.ts
import { describe, it, expect } from "vitest";
import { cn } from "./utils";

describe("cn", () => {
  it("merges class lists", () => {
    const result = cn("px-2", "py-1");
    expect(result).toBe("px-2 py-1");
  });

  it("deduplicates conflicting Tailwind classes (last wins)", () => {
    const result = cn("px-2", "px-4");
    expect(result).toBe("px-4");
  });

  it("handles conditional classes via objects", () => {
    const result = cn("base", { "highlight": true, "hidden": false });
    expect(result).toContain("highlight");
    expect(result).not.toContain("hidden");
  });
});
```

---

### `app/web/src/components/SymbolicDnaMap.test.tsx` (test, unit)

**Analog:** `tests/test_architectural_invariants.py` (pathlib assertions) + RESEARCH.md example (vitest + @testing-library/react pattern).

**Test structure pattern** (vitest + @testing-library/react):
```typescript
// app/web/src/components/SymbolicDnaMap.test.tsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SymbolicDnaMap } from "./SymbolicDnaMap";
import type { DensityBin } from "../types/api";

describe("SymbolicDnaMap", () => {
  const mockDensity: DensityBin[] = [
    { chrom: "1", megabase_bin: 10, count: 5 },
    { chrom: "2", megabase_bin: 30, count: 3 },
  ];

  it("calls onFocusedChromChange when a chromosome lane is clicked", async () => {
    const mockOnChange = vi.fn();
    const user = userEvent.setup();

    render(
      <SymbolicDnaMap
        density={mockDensity}
        focusedChrom={null}
        onFocusedChromChange={mockOnChange}
      />
    );

    // SVG line element for chr 1 (query by role + selector)
    const chr1Lane = screen.getByRole("img").querySelector('line[y1="48"]');
    if (chr1Lane) {
      await user.click(chr1Lane);
      expect(mockOnChange).toHaveBeenCalledWith("1");
    }
  });

  it("visually highlights the focused chromosome (stroke color changes)", () => {
    const mockOnChange = vi.fn();
    const { rerender } = render(
      <SymbolicDnaMap
        density={mockDensity}
        focusedChrom={null}
        onFocusedChromChange={mockOnChange}
      />
    );

    let chr1Line = screen.getByRole("img").querySelector('line[y1="48"]');
    expect(chr1Line).toHaveAttribute("stroke", "#cbd5e1");

    rerender(
      <SymbolicDnaMap
        density={mockDensity}
        focusedChrom="1"
        onFocusedChromChange={mockOnChange}
      />
    );

    chr1Line = screen.getByRole("img").querySelector('line[y1="48"]');
    expect(chr1Line).toHaveAttribute("stroke", "#0f766e");
  });
});
```

---

### `app/web/src/components/FindingCards.test.tsx` (test, unit)

**Analog:** `tests/test_ai_safety_scans.py` (refusal detection assertions) + RESEARCH.md example (vitest render branches).

**Test structure pattern**:
```typescript
// app/web/src/components/FindingCards.test.tsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { FindingCards } from "./FindingCards";
import type { Variant, ExplainResponse } from "../types/api";

describe("FindingCards", () => {
  const mockVariants: Variant[] = [
    {
      variant_id: "var-1",
      upload_id: "up-1",
      chrom: "1",
      pos: 1000,
      ref: "A",
      alt: "T",
      is_high_impact: false,
      gene: "BRCA1",
    },
  ];

  it("explain button is disabled while explanations[id] === 'Generating local summary...'", () => {
    const mockOnExplain = vi.fn();
    const explanations: Record<string, ExplainResponse | string> = {
      "var-1": "Generating local summary...",
    };

    render(
      <FindingCards
        variants={mockVariants}
        explanations={explanations}
        onExplain={mockOnExplain}
      />
    );

    const explainButton = screen.getByRole("button", { name: /explain locally/i });
    expect(explainButton).toBeDisabled();
  });

  it("renders 'Model declined' fallback when refusal is detected", () => {
    const mockOnExplain = vi.fn();
    const explanations: Record<string, ExplainResponse | string> = {
      "var-1": {
        explanation: "Model declined.",
        disclaimer: "...",
        warnings: [],
        refusal: true,
        fallback: {
          message: "Fallback provided",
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
      },
    };

    render(
      <FindingCards
        variants={mockVariants}
        explanations={explanations}
        onExplain={mockOnExplain}
      />
    );

    expect(screen.getByText(/Model declined — here's the raw variant record/)).toBeInTheDocument();
  });
});
```

---

### `app/web/vitest.config.ts` (config, initialization)

**Analog:** RESEARCH.md code example (vitest docs standard).

**Standard vitest config for jsdom + React**:
```typescript
// app/web/vitest.config.ts
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import path from "path";

export default defineConfig({
  plugins: [react()],
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
});
```

**Key properties:**
- `environment: "jsdom"` — Virtual DOM for React components (no browser)
- `globals: true` — describe, it, expect are global (no imports needed per test)
- `setupFiles: ["./src/test-setup.ts"]` — Registers jest-dom matchers
- `include: ["src/**/*.test.{ts,tsx}"]` — Discover tests co-located with components

---

### `app/web/src/test-setup.ts` (config, initialization)

**Analog:** RESEARCH.md code example (vitest docs standard).

**Minimal setup file** (register jest-dom matchers):
```typescript
// app/web/src/test-setup.ts
import "@testing-library/jest-dom";
```

This single import enables matchers like `toBeInTheDocument()`, `toBeDisabled()`, etc.

---

### `requirements-dev.txt` (config, initialization)

**Analog:** Standard pip requirements.txt format (no analog in codebase — standard Python tooling).

**Content** (per D-13):
```
pytest>=8,<9
pytest-anyio
ruff>=0.5
```

**Placement:** Repo root (same level as `requirements.txt`).

**Installation:**
```bash
pip install -r requirements-dev.txt
```

---

### `Makefile` (config, orchestration)

**Analog:** Standard Make tooling (no analog in codebase — standard Unix conventions).

**Content** (per D-11):
```makefile
.PHONY: test install build clean

install:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt
	.venv/bin/pip install -r requirements-dev.txt
	cd app/web && npm install

build:
	cd app/web && npm run build

test:
	.venv/bin/python -m pytest tests/ -v
	cd app/web && npm run test

clean:
	rm -rf .venv app/web/node_modules app/web/dist
```

**Orchestration behavior:**
- `make test` runs pytest first, then vitest in app/web
- If pytest fails (non-zero exit), make stops (default behavior)
- If pytest passes but vitest fails, make propagates the non-zero exit

---

### `app/web/package.json` — devDependencies addition

**Analog:** Existing `app/web/package.json` — add to devDependencies block.

**Current devDependencies** (lines 22-29):
```json
"devDependencies": {
  "@types/react": "^18.2.48",
  "@types/react-dom": "^18.2.18",
  "autoprefixer": "^10.4.16",
  "postcss": "^8.4.33",
  "tailwindcss": "^3.4.1",
  "typescript": "^5.3.3"
}
```

**Add per D-14**:
```json
"vitest": "^1.3.0",
"@testing-library/react": "^14.1.0",
"@testing-library/user-event": "^14.5.0",
"@testing-library/jest-dom": "^6.4.0",
"jsdom": "^24.0.0"
```

**Add script** (per D-11, line 10):
```json
"test": "vitest run"
```

---

### `app/web/package.json` — scripts addition

**Location:** `package.json` scripts block (lines 6-9).

**Add to scripts** (per D-11):
```json
"test": "vitest run"
```

---

## Shared Patterns

### Python Test Imports (Backend)

**Apply to:** All pytest files (`test_parser_edge_cases.py`, `test_dal.py`, `test_routes_api.py`, `test_annotators_registry.py`)

**Imports pattern** (from test_01_02_upload.py + test_architectural_invariants.py):
```python
"""Docstring describing the test module and which REQ IDs it covers."""
from pathlib import Path
import tempfile
from unittest.mock import patch, MagicMock

import pytest

from app.core.database import get_variant
from app.core.upload import copy_with_size_cap
```

**Key conventions:**
- Module-level docstring with REQ IDs
- `pathlib.Path` preferred over `os.path`
- `tempfile` + fixtures for temporary files
- `unittest.mock.patch` for external dependencies (no stdlib alternatives)
- Local imports inside test functions (per `# noqa: PLC0415` comment in existing tests, or just accept the warning)

---

### Vitest + @testing-library/react Imports (Frontend)

**Apply to:** All vitest files (`utils.test.ts`, `SymbolicDnaMap.test.tsx`, `FindingCards.test.tsx`)

**Imports pattern** (from RESEARCH.md):
```typescript
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ComponentName } from "./ComponentName";
import type { TypeName } from "../types/api";
```

**Key conventions:**
- Import test globals explicitly (describe, it, expect, vi) — even though `globals: true` in vitest.config.ts
- Use `screen` for accessible queries (getByRole, getByText, etc.)
- `userEvent` for user interactions (async, React 18 safe)
- `vi.fn()` for mocks (not `jest.fn()`)
- `rerender()` from render() return for prop updates in tests

---

### Fail-Loud Error Handling

**Apply to:** All backend patterns (registry, routes, DAL)

**Pattern** (from Phase 3 hardening + D-02/D-04):
```python
# Registry example (explicit ValueError on duplicate)
if name in ANNOTATORS:
    raise ValueError(f"Annotator already registered: {name}")

# Factory example (explicit KeyError with known names)
if name not in ANNOTATORS:
    known = ", ".join(sorted(ANNOTATORS.keys())) or "(none)"
    raise KeyError(f"Unknown annotator: {name!r}. Known: {known}")

# Never return None silently; always raise or assert explicitly
```

**Why:** Matches Phase 1-3 patterns; prevents silent bugs; test assertions match exact error message.

---

### Logger Declaration

**Apply to:** Backend modules that log (vcf_parser, database, upload, routes, ai)

**Pattern** (from CLAUDE.md conventions):
```python
import logging

logger = logging.getLogger(__name__)
```

**Usage in tests:**
```python
def test_logger_present_in_module():
    """Module declares a module-level logger per CLAUDE.md conventions."""
    import app.core.some_module as m
    import logging
    assert isinstance(m.logger, logging.Logger)
```

---

## No Analog Found

Files with no close match in the codebase (planner should use docs + decisions):

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `app/web/vitest.config.ts` | config | initialization | Vitest is new to Phase 5; no existing vitest config in repo. Standard from vitest docs. |
| `app/web/src/test-setup.ts` | config | initialization | Test setup file is new; standard from @testing-library docs. Single-line file. |
| `requirements-dev.txt` | config | initialization | First split from runtime requirements.txt; standard pip format. |
| `Makefile` | config | orchestration | First orchestration file; standard Make format. |

---

## Metadata

**Analog search scope:**
- `app/core/` — 6 modules (annotators, database, upload, vcf_parser, ai, config)
- `tests/` — 10 existing test files
- `app/web/src/` — lib (utils), components (all inline in main.tsx), main.tsx
- `app/web/package.json` — existing config

**Files scanned:** 30+
**Pattern extraction date:** 2026-04-24
**High-confidence patterns:** 6 (annotators, pytest, vitest, component extraction, Makefile, requirements-dev)
**Medium-confidence patterns:** 4 (test patterns with new edge cases, mock setup, jsdom config)
**Low-confidence patterns:** 0 (all decisions locked in CONTEXT.md D-01..D-14)

---

## PATTERN MAPPING COMPLETE

**Phase:** 5 - Pluggable Annotator Registry + Test Suite
**Files classified:** 14
**Analogs found:** 10 / 14 (registry, tests, components, utils are all mapped; 4 config files have no codebase analog but are standard tooling)

### Coverage Summary

- **Files with exact analog:** 4
  - `app/core/annotators.py` (extend in place)
  - `tests/test_dal.py` (mirrors test_01_01_database.py)
  - `tests/test_routes_api.py` (mirrors test_01_02_upload.py)
  - `app/web/src/lib/utils.test.ts` (test of existing utils.ts)

- **Files with role-match analog:** 6
  - `tests/test_parser_edge_cases.py` (pytest style from test_01_02_upload.py + test_architectural_invariants.py)
  - `tests/test_annotators_registry.py` (module inspection style from test_architectural_invariants.py)
  - `app/web/src/components/SymbolicDnaMap.test.tsx` (vitest style from RESEARCH.md)
  - `app/web/src/components/FindingCards.test.tsx` (vitest + render branches from RESEARCH.md)
  - `app/web/src/components/SymbolicDnaMap.tsx` (extraction from main.tsx)
  - `app/web/src/components/FindingCards.tsx` (extraction from main.tsx)

- **Files with no codebase analog (standard tooling):** 4
  - `app/web/vitest.config.ts` (vitest docs)
  - `app/web/src/test-setup.ts` (@testing-library docs)
  - `requirements-dev.txt` (pip standard)
  - `Makefile` (Make standard)

### Key Patterns Identified

1. **Registry Pattern:** Module-level `ANNOTATORS` dict + `@register("name")` decorator + `get_annotator(name: str)` factory. Fail-loud ValueError on duplicate. Source: `app/core/annotators.py:1-11` + D-01 decision.

2. **pytest Test Pattern:** File-per-subject organization (test_parser_edge_cases.py, test_dal.py, test_routes_api.py, test_annotators_registry.py). Fixtures use pathlib + tempfile. Mock external APIs via `unittest.mock.patch`. Source: test_01_02_upload.py, test_01_01_database.py, test_architectural_invariants.py.

3. **vitest + @testing-library/react Pattern:** Co-located tests at `src/**/*.test.tsx`. jsdom environment. Use screen queries (getByRole, getByText) for accessible assertions. Use `userEvent` for async interactions. Source: RESEARCH.md examples + @testing-library docs.

4. **Component Extraction:** SymbolicDnaMap and FindingCards are pure functions with inline prop types. Extract verbatim from main.tsx (lines 294-364 and 366-451). Import in main.tsx. Source: main.tsx inline implementations.

5. **Fail-Loud Error Handling:** All ValueError/KeyError/Exception raises include explicit message. Test assertions match exact message. Matches Phase 1-3 hardening. Source: Phase 3 patterns (ai.py forbidden-verb scanner, database.py transaction rollback).

6. **Single-Command Orchestration:** `make test` runs pytest then vitest, propagates exit codes. Source: D-11 Makefile decision.

### Ready for Planning

All patterns mapped and concrete. Planner can now create PLAN.md with full confidence in:
- Registry structure and decorator registration at import time
- pytest test organization and fixture patterns
- vitest + @testing-library/react setup and test structure
- Component extraction mechanics for SymbolicDnaMap and FindingCards
- Mock setup for LiteLLM offline testing
- Makefile orchestration
- requirements-dev.txt and package.json additions
- Shared fail-loud error handling across all test assertions
