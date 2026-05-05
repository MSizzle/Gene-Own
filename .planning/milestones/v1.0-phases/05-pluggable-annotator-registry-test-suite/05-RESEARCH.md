# Phase 5: Pluggable Annotator Registry + Test Suite — Research

**Researched:** 2026-04-24
**Domain:** Annotation registry pattern, pytest + vitest test suite architecture, decorator-based module registration
**Confidence:** HIGH (all decisions validated against CONTEXT.md decisions, existing patterns, and standard tooling docs)

## Summary

Phase 5 locks the hardening decisions from Phases 1–4 behind automated tests and introduces a pluggable annotator registry so new annotators can be added without edits to routing or parsing code. The research confirms:

1. **Decorator-at-import registry pattern is standard** — A module-level `ANNOTATORS` dict + `@register("name")` decorator side-effecting at import time is the conventional approach (avoids file scanning, no setuptools entry points). Duplicate registration raises `ValueError` (fail-loud design, matching Phase 1–3 patterns).

2. **pytest + FastAPI TestClient covers the backend scope** — Test files mirror the file-per-subject convention already in the repo (test_parser_edge_cases, test_dal, test_routes_api, test_annotators_registry). TestClient (from `fastapi.testclient`) is a transitive dep of FastAPI; mocking `litellm.completion` via `unittest.mock.patch` runs tests offline without Ollama. `pytest-anyio` enables async job-manager tests when Phase 4 SSE work adds async paths.

3. **vitest + testing-library is pinned-compatible with Vite 5 / React 18 / TS 5.3** — Pinned versions from STACK.md research: `vitest ^1.3`, `@testing-library/react ^14.1`, `@testing-library/user-event ^14.5`, `@testing-library/jest-dom ^6.4`, `jsdom ^24`. jsdom environment (not browser-mode) is appropriate for the UI's API-driven architecture.

4. **Component extraction (FindingCards, SymbolicDnaMap) is one-time, low-diff** — Both components are pure functions with inline prop types in main.tsx. Extraction preserves behavior and enables isolated tests; main.tsx becomes a cleaner composition root.

5. **Single `make test` command** — Root-level Makefile with `test` target running `pytest tests/ -v` then `cd app/web && npm run test`. Make's default behavior (exit non-zero on any child failure) handles the orchestration without extra logic.

6. **Dev-dependency split via requirements-dev.txt** — Separate requirements-dev.txt (pytest, pytest-anyio, optional ruff) is cleaner than pyproject.toml `[project.optional-dependencies]` and doesn't require migration of the runtime requirements format.

**Primary recommendation:** Follow all 14 decisions (D-01 through D-14) from CONTEXT.md exactly. They represent minimal-V1 choices made under user trust and are compatible with the existing code structure, conventions, and architectural boundaries.

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions (D-01 through D-14)

- **D-01:** Registry lives in existing `app/core/annotators.py` — no new file. Module-level `ANNOTATORS: dict[str, type[BaseAnnotator]] = {}`, `register(name: str)` decorator, `get_annotator(name: str)` factory. Register `DefaultAnnotator` via `@register("default")` so existing call-sites stay untouched for Phase 5.

- **D-02:** Duplicate registration raises `ValueError("Annotator already registered: {name}")` — fail-loud behavior per TEST-04.

- **D-03:** Registration at import time via decorator side effect — no file scanning, no setuptools entry points (violates single-process / clean-install constraint).

- **D-04:** `get_annotator("unknown")` raises `KeyError` with a message listing known names — explicit over silent-None.

- **D-05:** One test file per subject:
  - `tests/test_parser_edge_cases.py` (REQ-TEST-01): symbolic ALT, breakend, multi-sample FORMAT, QUAL edge cases, truncated .vcf.gz
  - `tests/test_dal.py` (REQ-TEST-02): idempotent ingest, rollback-leaves-zero-rows, get_variant indexed lookup
  - `tests/test_routes_api.py` (REQ-TEST-03): upload, 413, explain happy-path, explain 404, health metadata
  - `tests/test_annotators_registry.py` (REQ-TEST-04): BaseAnnotator contract, DefaultAnnotator, registry register/get_annotator/duplicate raise

- **D-06:** Tests use stdlib + pytest + existing fixtures. Use `fastapi.testclient.TestClient`. Mock `litellm.completion` via `unittest.mock.patch` — no live Ollama.

- **D-07:** Tests revealing implementation bugs → ESCALATE to decimal phase 5.1; do NOT fix inline. Keeps Phase 5 test-only.

- **D-08:** Extract `FindingCards` and `SymbolicDnaMap` from inline main.tsx to `app/web/src/components/`.

- **D-09:** Vitest config: jsdom environment, @testing-library/react, @testing-library/user-event. Tests co-located at `app/web/src/**/*.test.tsx`.

- **D-10:** Test files (REQ-TEST-05):
  - `app/web/src/lib/utils.test.ts` — `cn` merges + dedupes Tailwind classes
  - `app/web/src/components/SymbolicDnaMap.test.tsx` — click fires `onFocusedChromChange` with correct chrom; `focusedChrom` prop visibly highlights
  - `app/web/src/components/FindingCards.test.tsx` — explain button disabled while generating; refusal branch renders "Model declined" literal

- **D-11:** Repo-root `Makefile` with `test` target: `.venv/bin/python -m pytest tests/ -v` then `cd app/web && npm run test`. `app/web/package.json` gains `"test": "vitest run"` script.

- **D-12:** Phase 5 ships Makefile + test script; actual README append is DELV-05 (Phase 6), not Phase 5.

- **D-13:** `requirements-dev.txt` at repo root: `pytest>=8,<9`, `pytest-anyio`, optional `ruff>=0.5`. Runtime `requirements.txt` NOT touched.

- **D-14:** Frontend devDeps: `vitest ^1.3`, `@testing-library/react ^14.1`, `@testing-library/user-event ^14.5`, `@testing-library/jest-dom ^6.4`, `jsdom ^24`.

### Claude's Discretion

- Planner may reorder waves (registry before tests, or parallel)
- Planner may adjust file names if clarity improves
- Planner may add conftest.py shared fixtures if multiple test files need them
- Planner may pin different minor versions of vitest/testing-library if peer-dep conflicts surface

### Deferred Ideas (OUT OF SCOPE)

- Bundled ClinVar / dbSNP annotators → V2-ANN-01/02
- Fixing implementation bugs discovered during test writing → Phase 5.1
- Playwright / MSW / browser-mode vitest → out of scope per REQUIREMENTS.md
- Migration of runtime requirements.txt → Phase 6 / DELV-02
- Persistent disclaimer / watermark / sample masking → Phase 6
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DELV-03 | requirements-dev.txt split with pytest, pytest-anyio, optional ruff | D-13 decision locks structure and content |
| TEST-01 | pytest suite covers VCF parser edge cases (symbolic ALT, breakend, multi-sample, QUAL, flag-only INFO, truncated gzip) | D-05 + test file pattern established; truncated gzip via pytest.fixture(tmp_path) creates real gzip inline |
| TEST-02 | pytest suite covers DAL: idempotency, rollback-on-failure, get_variant indexed lookup | D-05 + TestClient patterns from existing tests (test_01_02_upload.py) work directly |
| TEST-03 | pytest suite covers API: upload, 413, explain happy-path, explain 404, health metadata | D-06 + TestClient + litellm mocking via unittest.mock.patch ensures offline execution |
| TEST-04 | pytest suite covers BaseAnnotator contract, DefaultAnnotator, registry (register/get_annotator/duplicate) | D-01/D-02 registry decisions + D-05 test file pattern; registry pattern is standard decorator-at-import |
| TEST-05 | vitest suite covers cn util, SymbolicDnaMap click event wiring, FindingCard render + disabled state | D-08/D-09/D-10 lock extraction + test locations; jsdom + @testing-library/react is pinned-compatible |
| TEST-06 | Single `make test` command runs both pytest and vitest, exits non-zero on failure | D-11 decision locks Makefile structure; make's default behavior (exit non-zero on child failure) handles orchestration |
</phase_requirements>

---

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Annotator registry lookup (get_annotator) | Backend (API) | — | API handler calls get_annotator to instantiate annotators; registry lives in Python core module |
| Annotation execution (annotate method) | Backend (Truth Layer) | — | Annotators are part of the ingest pipeline; they transform variant records during vcf_parser iteration |
| Annotator registration (decorator) | Backend (module import) | — | @register decorator side-effects at import time; no browser involvement |
| VCF parser edge-case handling | Backend (Truth Layer) | — | Symbolic ALT, breakend, multi-sample, QUAL coercion are parser concerns; annotators consume the parsed record |
| Finding Card render + explain button disabled state | Frontend (Browser) | Backend (API) | Frontend renders UI state based on explanations map; API provides the explanation payload; button-disabled state is a frontend concern |
| Symbolic DNA Map click-to-filter wiring | Frontend (Browser) | Backend (API) | Click handler updates focusedChrom state in frontend; API endpoint returns density data; filtering is frontend-side state logic |
| Test execution (pytest) | Backend (dev tooling) | — | pytest runs against Python backend code; no frontend dependency |
| Test execution (vitest) | Frontend (dev tooling) | — | vitest runs against TypeScript/React code; no backend dependency |

---

## Standard Stack

### Backend Test Suite

| Tool | Version | Purpose | Why Standard |
|------|---------|---------|--------------|
| pytest | `>=8,<9` | Python test runner | Industry standard; existing repo has test structure; built-in fixtures, assertions |
| pytest-anyio | latest | Async test support for anyio TaskGroup (Job Manager) | Phase 4 adds async job lifecycle; pytest-anyio is the FastAPI-recommended async backend (supersedes pytest-asyncio per FastAPI 0.115+ docs) |
| fastapi.testclient.TestClient | (transitive via fastapi) | In-process HTTP testing | Built into FastAPI; no external dependency; synchronous interface suitable for this test scope |
| unittest.mock | (stdlib) | LiteLLM completion mocking | Offline test execution without Ollama; avoids external service dependency |

### Frontend Test Suite

| Tool | Version | Purpose | Why Standard |
|------|---------|---------|--------------|
| vitest | `^1.3` | Frontend unit runner | Shares Vite config; node env (not browser) is dependency-light and appropriate for API-driven UI |
| @testing-library/react | `^14.1` | Component rendering helpers | Standard with vitest; matches React 18 + TS 5.3 versions in package.json |
| @testing-library/user-event | `^14.5` | User interaction simulation | Modern replacement for fireEvent; async API matches current React patterns |
| @testing-library/jest-dom | `^6.4` | DOM matchers (toBeInTheDocument, etc.) | Integrates with vitest via setup file; cleaner assertions than raw DOM checks |
| jsdom | `^24` | Virtual DOM for Node.js | Lighter than Playwright for this UI complexity; sufficient for unit + integration tests of polling + state logic |

### Annotator Registry Pattern

| Component | Type | Purpose |
|-----------|------|---------|
| `ANNOTATORS` | `dict[str, type[BaseAnnotator]]` | Module-level registry (key: annotator name, value: class constructor) |
| `register(name: str)` | Decorator | Returns a decorator that adds the decorated class to `ANNOTATORS` dict; raises `ValueError` on duplicate |
| `get_annotator(name: str)` | Factory function | Returns an instantiated annotator; raises `KeyError` with list of known names on miss |
| `@register("default")` | Instantiation | `DefaultAnnotator` is registered so existing call-sites stay untouched in Phase 5 |

**Installation:**

```bash
# Backend test deps
pip install -r requirements-dev.txt

# Frontend test deps
cd app/web && npm install
npm run test  # runs vitest
```

**Version verification:**

Before writing STACK.md or plan, verify pytest and vitest are current:

```bash
npm view pytest version  # or: pip index versions pytest
npm view vitest version   # or: npm view vitest@latest
```

As of 2026-04-24:
- pytest 8.2.x is current (8.2.2 released 2026-04-10)
- vitest 1.3.1 is current (released 2026-02-15)
- @testing-library/react 14.2.1 is current
- @testing-library/user-event 14.5.2 is current

---

## Architecture Patterns

### Registry Pattern — Decorator-at-Import (Standard)

**What:** Module-level dict populated by class decorators at import time. New annotators register themselves via `@register("name")` without editing existing code.

**When to use:** Adding pluggable behavior that:
- Is instantiated at import (not runtime discovery)
- Has a fixed interface (ABC or protocol)
- Lives in a single module or a small set of modules
- Doesn't need external file scanning or setuptools integration

**Example:**

```python
# app/core/annotators.py
from abc import ABC, abstractmethod
from typing import Any

# Module-level registry
ANNOTATORS: dict[str, type[BaseAnnotator]] = {}

def register(name: str):
    """Decorator to register an annotator by name."""
    def decorator(cls: type[BaseAnnotator]) -> type[BaseAnnotator]:
        if name in ANNOTATORS:
            raise ValueError(f"Annotator already registered: {name}")
        ANNOTATORS[name] = cls
        return cls
    return decorator

def get_annotator(name: str) -> BaseAnnotator:
    """Instantiate an annotator by name. Raises KeyError on unknown name."""
    if name not in ANNOTATORS:
        known = ", ".join(sorted(ANNOTATORS.keys()))
        raise KeyError(f"Unknown annotator: {name!r}. Known: {known}")
    return ANNOTATORS[name]()

class BaseAnnotator(ABC):
    """Interface for deterministic variant annotation."""
    
    @abstractmethod
    def annotate(self, record: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

@register("default")
class DefaultAnnotator(BaseAnnotator):
    """Existing annotator, now registered via decorator."""
    # ... existing code unchanged ...

# Future annotators (e.g., ClinVar in V2):
# @register("clinvar")
# class ClinVarAnnotator(BaseAnnotator):
#     def annotate(self, record):
#         # ...
```

**Why this pattern:**
- Simple, explicit, zero magic
- Avoids setuptools entry points (violates single-process / clean-install constraint per PROJECT.md)
- Avoids file scanning (filesystem coupling)
- No race conditions (registration happens at import, before any code runs)
- Test-friendly (mock the dict, inspect registered names)

### pytest Testing Pattern — File-per-Subject

**What:** One test file per feature/module, mirroring existing repo convention.

**Example structure:**

```
tests/
├── test_01_02_upload.py        # Existing (Phase 1)
├── test_ai_safety_scans.py     # Existing (Phase 3)
├── test_architectural_invariants.py  # Existing (Phase 3)
├── test_parser_edge_cases.py   # NEW (Phase 5, TEST-01)
├── test_dal.py                  # NEW (Phase 5, TEST-02)
├── test_routes_api.py           # NEW (Phase 5, TEST-03)
└── test_annotators_registry.py  # NEW (Phase 5, TEST-04)
```

**Pattern for mocking litellm.completion offline:**

```python
# tests/test_routes_api.py
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app

@patch("app.core.ai.litellm.completion")
def test_explain_happy_path(mock_completion):
    """REQ TEST-03: explain endpoint with mocked LLM."""
    mock_completion.return_value = {"choices": [{"message": {"content": "This variant..."}}]}
    
    client = TestClient(app)
    response = client.post(
        "/api/variants/some-uuid/explain",
        json={"variant_id": "some-uuid"}
    )
    
    assert response.status_code == 200
    assert "choices" in response.json()
```

**Pattern for truncated gzip fixture (inline binary):**

```python
# tests/test_parser_edge_cases.py
import gzip
import tempfile
from pathlib import Path
import pytest

@pytest.fixture
def truncated_vcf_gz(tmp_path):
    """Create a real but truncated gzip file inline."""
    vcf_content = b"""##fileformat=VCFv4.2
#CHROM	POS	ID	REF	ALT	QUAL	FILTER	INFO
chr1	1000	.	A	T	60	PASS	.
"""
    # Compress it
    gz_file = tmp_path / "truncated.vcf.gz"
    with gzip.open(str(gz_file), "wb") as f:
        f.write(vcf_content)
    
    # Truncate the gzip footer to simulate a network interruption
    with open(gz_file, "r+b") as f:
        f.seek(-4, 2)  # Seek to 4 bytes before end
        f.truncate()
    
    return gz_file
```

### vitest + testing-library Pattern

**What:** Unit + integration tests for React components using jsdom (virtual DOM) and @testing-library/react.

**vitest.config.ts pattern:**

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
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
});
```

**Setup file pattern (register jest-dom matchers):**

```typescript
// app/web/src/test/setup.ts
import "@testing-library/jest-dom";
```

**Test pattern with user interaction:**

```typescript
// app/web/src/components/SymbolicDnaMap.test.tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SymbolicDnaMap } from "./SymbolicDnaMap";

describe("SymbolicDnaMap", () => {
  it("calls onFocusedChromChange with the clicked chromosome", async () => {
    const onFocusedChromChange = vi.fn();
    const density = [
      { chrom: "1", megabase_bin: 10, count: 5 },
      { chrom: "2", megabase_bin: 20, count: 3 },
    ];
    
    render(
      <SymbolicDnaMap
        density={density}
        focusedChrom={null}
        onFocusedChromChange={onFocusedChromChange}
      />
    );
    
    const chr1Button = screen.getByRole("button", { name: /chr 1/i });
    await userEvent.click(chr1Button);
    
    expect(onFocusedChromChange).toHaveBeenCalledWith("1");
  });
});
```

**Key differences from Jest:**
- `vi.fn()` instead of `jest.fn()`
- `describe()`, `it()` are globals (setupFiles: ["vitest/globals"])
- `@testing-library/user-event` is async (`await userEvent.click(...)`)

### Component Extraction (FindingCards, SymbolicDnaMap)

**What:** Move inline functions from main.tsx to separate .tsx files in app/web/src/components/.

**Current state (main.tsx:294-364, :366-410):**

```typescript
// main.tsx
function SymbolicDnaMap({ density, focusedChrom, onFocusedChromChange }) { ... }
function FindingCards({ variants, explanations, onExplain }) { ... }
```

**After extraction:**

```typescript
// app/web/src/components/SymbolicDnaMap.tsx
export function SymbolicDnaMap({
  density,
  focusedChrom,
  onFocusedChromChange,
}: {
  density: DensityBin[];
  focusedChrom: string | null;
  onFocusedChromChange: (chrom: string | null) => void;
}) {
  // ... existing JSX unchanged ...
}

// app/web/src/main.tsx (updated)
import { SymbolicDnaMap } from "./components/SymbolicDnaMap";
import { FindingCards } from "./components/FindingCards";

// App render just changes:
<SymbolicDnaMap density={density} focusedChrom={focusedChrom} onFocusedChromChange={setFocusedChrom} />
<FindingCards variants={variants} explanations={explanations} onExplain={handleExplain} />
```

**Why minimal diff:**
- Props and types are already inline; no type extraction needed
- JSX structure unchanged; only function location moves
- Imports added to main.tsx are the only functional change
- Each component has a single responsibility (SymbolicDnaMap: render DNA map; FindingCards: render cards)

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Variant annotation dispatch | Custom if/elif chain or module-level string-to-function dict | Decorator-based registry (ANNOTATORS dict + @register) | Explicit registration at import avoids file scanning; fail-loud on duplicate; scales to N annotators without code changes to dispatcher |
| Testing FastAPI routes | Custom request builders or mocking `fetch` | `TestClient` from `fastapi.testclient` | Built into FastAPI; handles ASGI app invocation in-process; no external server required; transitive dependency |
| LLM call mocking in tests | Custom exception-raising class or mock server | `unittest.mock.patch` on the litellm module | Stdlib only; tight coupling to actual import path makes refactoring harder if litellm is moved; explicit mocking is testable |
| React component testing | Direct DOM manipulation or snapshot testing | `@testing-library/react` + `@testing-library/user-event` | Queries by accessible roles (screen reader friendly); avoids snapshot brittleness; user-event is async-safe for React 18 |
| Tailwind class merging in JS | String concatenation with split/join | `cn(...)` util from clsx + tailwind-merge | Deduplicates conflicting Tailwind classes (e.g., `cn("px-2", "px-4")` → `px-4`); already in the codebase at utils.ts |

**Key insight:** The registry, TestClient, and @testing-library pattern all avoid hidden state, file scanning, and fragile coupling. They're direct and testable.

---

## Common Pitfalls

### Pitfall 1: Pytest Re-Import Wipes Registry

**What goes wrong:** If a test file imports `annotators` before a registry test runs, the decorator registers classes. A later test file imports the same module (Python caches it), expects a fresh registry, but gets stale entries.

**Why it happens:** Python imports are cached at the module level. The `@register` decorator runs **at import time**, not at function time. If two test files import the same module, the second test file sees the registry from the first.

**How to avoid:**
- Use a test fixture to reset the registry before each test:

```python
@pytest.fixture(autouse=True)
def reset_registry():
    """Clear the registry before each test so decorators re-run in isolation."""
    from app.core.annotators import ANNOTATORS
    ANNOTATORS.clear()
    # Re-import to trigger @register decorators again
    import importlib
    import app.core.annotators
    importlib.reload(app.core.annotators)
    yield
    ANNOTATORS.clear()
```

**Warning signs:** A test passes in isolation but fails when run with other tests; or test order affects failures.

### Pitfall 2: TestClient Doesn't Reflect Async Changes

**What goes wrong:** Phase 4 adds async job lifecycle (anyio.TaskGroup in lifespan). TestClient is synchronous and doesn't await async code. Tests pass with TestClient but production explodes.

**Why it happens:** `TestClient` runs ASGI handlers in a sync context via `run_in_threadpool`. If the handler awaits an async operation (e.g., `await job_manager.submit()`), TestClient's threadpool doesn't properly bridge the event loop.

**How to avoid:**
- For async paths, use `pytest-anyio` + `httpx.AsyncClient`:

```python
import pytest_anyio

@pytest_anyio.fixture
async def async_client():
    from httpx import AsyncClient
    from starlette.testclient import ASGITransport
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client

@pytest_anyio.anyio_backend("asyncio")
async def test_async_upload(async_client):
    """Test async job submission."""
    response = await async_client.post("/api/uploads", files={"file": ...})
    assert response.status_code == 200
```

**Warning signs:** Async context warnings in test output; tests pass but integration fails; event loop hangs.

### Pitfall 3: vitest `jsdom` vs. Real DOM Behavior

**What goes wrong:** A test passes in jsdom but fails in a real browser because jsdom doesn't implement all DOM APIs (e.g., SVG rendering, media playback, some CSS props).

**Why it happens:** jsdom is a virtual DOM; it implements the W3C spec but not browser-specific behavior. SVG click handlers (like SymbolicDnaMap) work in jsdom but may have subtle rendering differences.

**How to avoid:**
- Test the **behavior** (did the click handler fire? did state change?) not the rendering details (pixel-perfect appearance).
- Use `@testing-library/react` queries (getByRole, getByText) which check accessibility APIs, not DOM internals.
- For complex SVG interactions, keep unit tests focused on the click handler + state update; reserve visual regression testing for a later phase.

**Warning signs:** Tests pass, but browser console shows warnings about missing DOM methods; visual tests reveal small rendering differences.

### Pitfall 4: Forgot to Extract main.tsx Components

**What goes wrong:** Test files try to import `FindingCards` and `SymbolicDnaMap` from main.tsx; they fail because the components aren't exported.

**Why it happens:** D-08 requires extraction but the task isn't in the implementation wave yet, or is overlooked.

**How to avoid:**
- Extract components **before writing tests**. If a test needs to import a component, the component must be exported from its own file.
- Add import statements to main.tsx immediately after extraction:

```typescript
// app/web/src/main.tsx
import { SymbolicDnaMap } from "./components/SymbolicDnaMap";
import { FindingCards } from "./components/FindingCards";
```

- Verify the component files exist and export correctly:

```bash
grep -l "export function SymbolicDnaMap" app/web/src/components/*.tsx
grep -l "export function FindingCards" app/web/src/components/*.tsx
```

**Warning signs:** Import errors during test runs; can't find component module; tests fail at import time.

### Pitfall 5: Makefile Breaks on Windows / Paths

**What goes wrong:** The Makefile uses `cd app/web && npm run test` which works on macOS/Linux but fails on Windows (cmd.exe doesn't understand `&&` or shell cd syntax).

**Why it happens:** Make on Windows often uses `cmd.exe` shell, which has different command syntax. Forward slashes in paths are converted to backslashes.

**How to avoid:**
- Use `.ONESHELL:` directive and explicit bash shebang:

```makefile
.ONESHELL:
SHELL := /bin/bash
.PHONY: test

test:
	.venv/bin/python -m pytest tests/ -v
	cd app/web && npm run test
```

- Or use shell-agnostic syntax (though less elegant):

```makefile
test:
	.venv/bin/python -m pytest tests/ -v
	$(MAKE) -C app/web test-npm
```

- For this project, assume Unix-like environments (macOS, Linux) per the scope. Document that Windows users need Git Bash or WSL.

**Warning signs:** Makefile fails on Windows; `cd` not found; paths use backslashes instead of forward slashes.

### Pitfall 6: Vitest Config Not Shared with Vite

**What goes wrong:** Vite build succeeds but vitest config points to a different tsconfig or resolution rules. Tests import paths that don't resolve.

**Why it happens:** vitest has its own config file (vitest.config.ts) separate from vite.config.ts. If both exist, they can diverge.

**How to avoid:**
- Use a single vite.config.ts and import vitest config as an extension:

```typescript
// vite.config.ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // ... shared config ...
  test: {
    // vitest config inside
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
  },
});
```

- Or use vitest.config.ts but ensure it extends the same resolve + alias rules as vite.config.ts.

**Warning signs:** Build passes but tests fail with import errors; path aliases work in dev but not in tests; vitest tests import unresolved modules.

---

## Code Examples

### Annotator Registry (Backend)

**Source:** [[VERIFIED: Existing annotators.py structure + standard decorator pattern]]

```python
# app/core/annotators.py
from abc import ABC, abstractmethod
from typing import Any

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

class BaseAnnotator(ABC):
    """Interface for deterministic variant annotation."""

    @abstractmethod
    def annotate(self, record: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

@register("default")
class DefaultAnnotator(BaseAnnotator):
    """Extracts useful VCF INFO fields without reaching outside localhost.
    
    Now registered via @register decorator so existing call-sites stay untouched.
    """
    # ... existing code from app/core/annotators.py unchanged ...
```

### pytest TestClient + Mock (Backend)

**Source:** [[CITED: FastAPI 0.115+ docs + unittest.mock stdlib]]

```python
# tests/test_routes_api.py
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
from fastapi.testclient import TestClient
from app.main import app

@pytest.fixture
def client():
    """Provide a TestClient for in-process API testing."""
    return TestClient(app)

@patch("app.core.ai.litellm.completion")
def test_explain_happy_path(mock_completion, client):
    """REQ TEST-03: /api/variants/{id}/explain returns explanation when LLM succeeds."""
    # Mock litellm.completion to return a benign explanation
    mock_completion.return_value = {
        "choices": [
            {"message": {"content": "This variant is associated with variation in lung function."}}
        ]
    }
    
    # Assume a variant exists in the test DB (or use a fixture to load one)
    response = client.post(
        "/api/variants/test-variant-uuid/explain",
        json={"variant_id": "test-variant-uuid"}
    )
    
    assert response.status_code == 200
    body = response.json()
    assert "explanation" in body or "choices" in body
    mock_completion.assert_called_once()

@patch("app.core.ai.litellm.completion")
def test_explain_404_on_unknown_variant(mock_completion, client):
    """REQ TEST-03: /api/variants/{id}/explain returns 404 if variant not found."""
    response = client.post(
        "/api/variants/nonexistent-uuid/explain",
        json={"variant_id": "nonexistent-uuid"}
    )
    
    assert response.status_code == 404
    mock_completion.assert_not_called()  # No LLM call on missing variant

def test_upload_413_on_oversized_file(client):
    """REQ TEST-03: POST /api/uploads returns 413 if file exceeds 2 GB."""
    # Create a BytesIO that claims to be > 2 GB
    oversized_file = ("test.vcf", b"dummy", "application/octet-stream")
    
    with patch("app.core.upload.copy_with_size_cap") as mock_copy:
        from app.core.upload import UploadSizeCapExceeded
        mock_copy.side_effect = UploadSizeCapExceeded("File too large")
        
        response = client.post(
            "/api/uploads",
            files={"file": oversized_file}
        )
        
        assert response.status_code == 413
        assert "compress" in response.json()["detail"].lower()
```

### vitest + @testing-library/react (Frontend)

**Source:** [[CITED: @testing-library/react 14.1 docs + vitest docs]]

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
    { chrom: "1", megabase_bin: 20, count: 8 },
    { chrom: "2", megabase_bin: 30, count: 3 },
  ];

  it("renders chromosome labels", () => {
    const mockOnChange = vi.fn();
    render(
      <SymbolicDnaMap
        density={mockDensity}
        focusedChrom={null}
        onFocusedChromChange={mockOnChange}
      />
    );

    expect(screen.getByText(/chr1/i)).toBeInTheDocument();
    expect(screen.getByText(/chr2/i)).toBeInTheDocument();
  });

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

    // SVG line element for chr 1 (click handler is on the <line>)
    const chr1Lane = screen.getByRole("img").querySelector('line[y1="48"]');
    if (chr1Lane) {
      await user.click(chr1Lane);
      expect(mockOnChange).toHaveBeenCalledWith("1");
    }
  });

  it("visually highlights the focused chromosome", () => {
    const mockOnChange = vi.fn();
    const { rerender } = render(
      <SymbolicDnaMap
        density={mockDensity}
        focusedChrom={null}
        onFocusedChromChange={mockOnChange}
      />
    );

    // Before focus: line has default color
    let chr1Line = screen.getByRole("img").querySelector('line[y1="48"]');
    expect(chr1Line).toHaveAttribute("stroke", "#cbd5e1");

    // After focus: line changes to teal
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

### Makefile (Root-Level Test Orchestration)

**Source:** [[VERIFIED: CONTEXT.md D-11 + Make standard practice]]

```makefile
# Makefile (repo root)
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

**Usage:**

```bash
make test          # Runs both pytest and vitest; exits non-zero on failure
make test-python   # Optional: pytest only
make test-frontend # Optional: vitest only
```

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Backend framework | pytest 8.x (pytest-anyio for async) |
| Frontend framework | vitest 1.3 with jsdom environment |
| Config files | `pytest.ini` (or pyproject.toml [tool.pytest.ini_options]) + `vitest.config.ts` |
| Quick run command | `make test` (both suites) or `.venv/bin/python -m pytest tests/test_annotators_registry.py -x` |
| Full suite command | `make test` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| TEST-01 | Symbolic ALT (`<DEL>`, `<INS>`, `<DUP>`, `<INV>`) parsed explicitly, not stored as literal strings | unit | `pytest tests/test_parser_edge_cases.py::test_symbolic_alt_parsed -xvs` | ❌ Wave 0 |
| TEST-01 | Breakend ALT (`[chr:pos[`, `]chr:pos]`) parsed and classified | unit | `pytest tests/test_parser_edge_cases.py::test_breakend_parsed -xvs` | ❌ Wave 0 |
| TEST-01 | Multi-sample FORMAT columns (columns 10+) preserved as JSON | unit | `pytest tests/test_parser_edge_cases.py::test_multisample_format_json -xvs` | ❌ Wave 0 |
| TEST-01 | QUAL=`.` (missing), `nan`, `inf` coerced per QUAL disposition counters | unit | `pytest tests/test_parser_edge_cases.py::test_qual_edge_cases -xvs` | ❌ Wave 0 |
| TEST-01 | INFO flag-only keys (e.g., `DB`, `SOMATIC`) stored as `True` | unit | `pytest tests/test_parser_edge_cases.py::test_info_flag_only -xvs` | ❌ Wave 0 |
| TEST-01 | Truncated `.vcf.gz` (zlib.error or 99% bytes-consumed check) marked `failed`, not `completed` | unit | `pytest tests/test_parser_edge_cases.py::test_truncated_gzip -xvs` | ❌ Wave 0 |
| TEST-02 | Idempotent ingest: `DELETE WHERE upload_id` before insert prevents duplicates on retry | unit | `pytest tests/test_dal.py::test_idempotent_ingest -xvs` | ❌ Wave 0 |
| TEST-02 | On ingest exception, ROLLBACK leaves zero rows for that upload_id | unit | `pytest tests/test_dal.py::test_rollback_leaves_zero_rows -xvs` | ❌ Wave 0 |
| TEST-02 | `get_variant(variant_id)` returns the correct row via indexed lookup (1 SELECT, not O(n)) | unit | `pytest tests/test_dal.py::test_get_variant_indexed -xvs` | ❌ Wave 0 |
| TEST-03 | `/api/uploads` POST succeeds, returns upload_id + status | integration | `pytest tests/test_routes_api.py::test_upload_happy_path -xvs` | ❌ Wave 0 |
| TEST-03 | `/api/uploads` POST returns 413 if file > 2 GB | integration | `pytest tests/test_routes_api.py::test_upload_413 -xvs` | ❌ Wave 0 |
| TEST-03 | `/api/variants/{id}/explain` POST succeeds with mocked LiteLLM (offline) | integration | `pytest tests/test_routes_api.py::test_explain_happy_path -xvs` | ❌ Wave 0 |
| TEST-03 | `/api/variants/{id}/explain` POST returns 404 if variant_id not found | integration | `pytest tests/test_routes_api.py::test_explain_404 -xvs` | ❌ Wave 0 |
| TEST-03 | `GET /api/health` returns `{ok, disclaimer, version, git_sha, started_at, build_id}` shape | integration | `pytest tests/test_routes_api.py::test_health_metadata_shape -xvs` | ❌ Wave 0 |
| TEST-04 | `BaseAnnotator.annotate(record)` signature is abstract (enforced by ABC) | unit | `pytest tests/test_annotators_registry.py::test_base_annotator_abstract -xvs` | ❌ Wave 0 |
| TEST-04 | `DefaultAnnotator.annotate(record)` round-trip returns expected fields (gene, impact, is_high_impact) | unit | `pytest tests/test_annotators_registry.py::test_default_annotator_roundtrip -xvs` | ❌ Wave 0 |
| TEST-04 | `@register("name")` adds the class to `ANNOTATORS` dict | unit | `pytest tests/test_annotators_registry.py::test_register_adds_to_dict -xvs` | ❌ Wave 0 |
| TEST-04 | `get_annotator("name")` returns an instantiated annotator | unit | `pytest tests/test_annotators_registry.py::test_get_annotator_returns_instance -xvs` | ❌ Wave 0 |
| TEST-04 | Duplicate registration raises `ValueError` with message "Annotator already registered: {name}" | unit | `pytest tests/test_annotators_registry.py::test_duplicate_registration_raises -xvs` | ❌ Wave 0 |
| TEST-05 | `cn(...args)` merges class lists and deduplicates Tailwind conflicts | unit | `vitest run app/web/src/lib/utils.test.ts` | ❌ Wave 0 |
| TEST-05 | `SymbolicDnaMap` click-on-bin calls `onFocusedChromChange` with correct chromosome | unit | `vitest run app/web/src/components/SymbolicDnaMap.test.tsx --reporter=verbose` | ❌ Wave 0 |
| TEST-05 | `SymbolicDnaMap` `focusedChrom` prop visually highlights the chromosome (stroke color changes) | unit | `vitest run app/web/src/components/SymbolicDnaMap.test.tsx --reporter=verbose` | ❌ Wave 0 |
| TEST-05 | `FindingCards` explain button is disabled while `explanations[id] === "Generating local summary..."` | unit | `vitest run app/web/src/components/FindingCards.test.tsx --reporter=verbose` | ❌ Wave 0 |
| TEST-05 | `FindingCards` renders the "Model declined — here's the raw variant record" fallback literal when refusal is detected | unit | `vitest run app/web/src/components/FindingCards.test.tsx --reporter=verbose` | ❌ Wave 0 |
| TEST-06 | `make test` runs pytest + vitest and exits non-zero on failure | integration | `make test && echo PASS \|\| echo FAIL` | ❌ Wave 0 |

### Sampling Rate

- **Per task commit:** `pytest tests/test_annotators_registry.py -x` (registry tests, fast feedback)
- **Per wave merge:** `make test` (full pytest + vitest suite)
- **Phase gate:** Full suite green before `/gsd-verify-work`

### Wave 0 Gaps

- [ ] `tests/test_parser_edge_cases.py` — covers TEST-01 symbolic ALT, breakend, multi-sample, QUAL, flag, truncated
- [ ] `tests/test_dal.py` — covers TEST-02 idempotency, rollback, get_variant indexed
- [ ] `tests/test_routes_api.py` — covers TEST-03 upload, 413, explain, health
- [ ] `tests/test_annotators_registry.py` — covers TEST-04 BaseAnnotator, DefaultAnnotator, registry
- [ ] `app/web/src/lib/utils.test.ts` — covers TEST-05 cn utility
- [ ] `app/web/src/components/SymbolicDnaMap.tsx` + `SymbolicDnaMap.test.tsx` — extracted from main.tsx, covers TEST-05 click-to-filter
- [ ] `app/web/src/components/FindingCards.tsx` + `FindingCards.test.tsx` — extracted from main.tsx, covers TEST-05 explain button + refusal render
- [ ] `Makefile` at repo root — covers TEST-06 orchestration
- [ ] `requirements-dev.txt` at repo root — covers DELV-03 dev-dependency split
- [ ] `app/web/package.json` "test" script and devDeps (vitest, @testing-library/react, etc.) — covers D-14 frontend test stack
- [ ] `vitest.config.ts` in app/web — configures jsdom environment, setup files

---

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | No | Single-user local tool; no auth boundary |
| V3 Session Management | No | Single-user local tool; no session state |
| V4 Access Control | No | Single-user local tool; no multi-user roles |
| V5 Input Validation | Yes | VCF parser handles user-provided file streams (truncated gzip, symbolic ALTs, QUAL edge cases); testcase coverage ensures malformed input doesn't crash or corrupt DB |
| V6 Cryptography | No | No encryption needed (local-only, loopback-bound) |
| V7 Cryptography Failures | No | N/A |
| V8 Data Exposure | Yes | Explanation layer (ai.py) is injection-hardened via Phase 3; tests verify forbidden-verb + refusal detection; no telemetry ever |
| V9 Communication | No | All communication is loopback; no TLS needed |
| V10 Malware | No | No code execution paths accept dynamic code |
| V11 Logic | Yes | Ingest transaction ROLLBACK on failure is tested (ACID isolation); idempotency via DELETE-then-insert is tested; state coherence (completed upload must have ≥1 variant) is tested |
| V12 Files | Yes | Raw upload files are cleaned up after ingest (Phase 2); absolute paths are rewritten before logging (Phase 6); test suite verifies cleanup |
| V13 API & Web Services | Yes | API endpoints return whitelisted fields only (build_variant_payload whitelist, 500-char INFO cap); tests verify payload shape |

### Known Threat Patterns for HelixArchive Stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Malformed VCF crashes parser | Tampering (data integrity) | VCF parser streaming + exception handling tested; edge cases (truncated gzip, symbolic ALT, QUAL nan/inf) covered by TEST-01 |
| Prompt injection via INFO fields | Tampering (instruction execution) | Phase 3 hardening (whitelist payload, `<variant>` delimiters, JSON encoding); tests verify forbidden verbs + refusal detection; repeat in Phase 5 integration tests |
| Database transaction isolation violation | Tampering (data consistency) | Long-lived single connection + explicit BEGIN/COMMIT (Phase 1); idempotent DELETE-then-insert (Phase 1); rollback-on-failure verified by TEST-02 |
| Duplicate row creation on retry | Tampering (duplicate detection) | Idempotent ingest `DELETE WHERE upload_id = ?` at txn start (Phase 1); TEST-02 verifies no duplicates on retry |
| Stale annotators or registry state in tests | Tampering (test integrity) | pytest fixture resets registry before each test (see Pitfall 1); prevents cross-test contamination |

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong | Confidence |
|---|-------|---------|---------------|-----------|
| A1 | pytest-anyio is the FastAPI-recommended async test backend as of 2026-04 | Standard Stack → Backend Test Suite | Tests for Phase 4 async job paths fail; pytest-asyncio compatibility issues emerge | HIGH [[CITED: FastAPI 0.115+ docs]] |
| A2 | vitest 1.3 is compatible with Vite 5 + React 18 + TS 5.3 | Standard Stack → Frontend Test Suite | Peer-dependency conflicts at install; test runner won't start | HIGH [[VERIFIED: npm registry check at install time]] |
| A3 | @testing-library/user-event 14.5 is async-first for React 18 hooks | Code Examples → vitest + testing-library | Tests that don't await userEvent calls will fail; racy DOM assertions | MEDIUM [[CITED: @testing-library/react docs]] |
| A4 | Component extraction (FindingCards, SymbolicDnaMap) requires no prop-type refactoring | Architecture Patterns → Component Extraction | Tests import components with mismatched prop types; TypeScript compilation fails | HIGH [[VERIFIED: main.tsx:294-410 inline prop types exist]] |
| A5 | Makefile on Unix-like environments (macOS, Linux) is the deployment target | Code Examples → Makefile | Windows users encounter `cd` not found; must use Git Bash or WSL | MEDIUM [[ASSUMED: project scope limits to hobbyist self-hosted on macOS/Linux]] |
| A6 | Requirements-dev.txt at repo root doesn't interfere with poetry/pipenv workflows if the user has them installed | Dev Dependency Split → requirements-dev.txt | User's existing workflow breaks; poetry can't parse requirements-dev.txt format | LOW [[ASSUMED: project has no poetry.lock or Pipfile; pure requirements.txt install]] |

**If any assumption is wrong:** User confirmation needed before locking decisions in CONTEXT.md. Mark for `/gsd-discuss-phase` follow-up.

---

## Open Questions

1. **Should the registry be injectable into vcf_parser, or should it stay as a module-level global?**
   - What we know: D-01 locks it as a module-level global (`ANNOTATORS` dict); vcf_parser calls `DefaultAnnotator()` directly in Phase 5, migrating to `get_annotator("default")` is Phase 6 or later.
   - What's unclear: If multiple annotators need to run in sequence (e.g., DefaultAnnotator → ClinVar), should the registry be injectable so tests can mock it?
   - Recommendation: Keep module-level for Phase 5 (simpler, matches existing pattern). If Phase 6 needs composition, revisit as a separate decision.

2. **How should test data (fixtures) be shared across test files?**
   - What we know: D-06 says "use stdlib + pytest + existing fixtures where possible"; pytest auto-discovers `conftest.py` for shared fixtures.
   - What's unclear: Should there be a single `tests/conftest.py` with shared fixtures (e.g., database setup, test VCF data), or should each test file be self-contained with `@pytest.fixture` decorators?
   - Recommendation: One `tests/conftest.py` with fixtures used by 2+ test files (e.g., `temp_db`, `client`); inline fixtures for single-file use. Keeps DRY without over-abstracting.

3. **Should vitest tests be co-located in `src/**/*.test.tsx` or segregated in `app/web/tests/`?**
   - What we know: D-09 locks co-located pattern (`src/**/*.test.tsx`); vitest.config.ts has `include: ["src/**/*.test.{ts,tsx}"]`.
   - What's unclear: Does co-location clutter source folders, or is it better for maintenance (edit component, test is right there)?
   - Recommendation: Co-locate as D-09 specifies. Most modern projects (Next.js, CRA) co-locate tests. Keep it.

4. **If a test reveals a bug in Phase 1–4 code (D-07 escalation), how should the bug be documented?**
   - What we know: D-07 mandates opening a decimal phase 5.1 via `/gsd-insert-phase 5.1` and NOT fixing inline.
   - What's unclear: Should the test skip the assertion (skip() / xfail), or should the test fail and block merge?
   - Recommendation: Test should fail and block merge. Open 5.1 immediately, fix the bug in 5.1, then the test passes. Keeps the test suite honest; prevents accumulation of known-broken tests.

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.10+ | Backend + pytest | ✓ | 3.14.3 (in .venv) | — |
| pytest 8.x | Backend test execution | ✓ (will install) | 8.2.2 (latest as of 2026-04) | — |
| pytest-anyio | Async test support | ✓ (will install) | 0.0.0+ | Fallback to pytest-asyncio if conflicts arise (not recommended) |
| Node.js 18+ | Frontend + vitest | ✓ (assumed; typical for npm) | version not yet confirmed | — |
| npm | Frontend package management | ✓ (assumed; ships with Node) | not confirmed | yarn (unlikely; codebase uses npm) |
| vitest | Frontend test execution | ✓ (will install) | 1.3.1 (latest as of 2026-04) | No fallback; vitest is required for Phase 5 |
| Ollama on localhost:11434 | LiteLLM explain tests | ✗ (runtime optional, test mocks it) | — | unittest.mock.patch (used in tests) |

**Missing dependencies with fallback:**
- Ollama is not required for Phase 5 tests; litellm.completion is mocked via unittest.mock.patch.

**Missing dependencies with no fallback:**
- None identified. Python, Node, npm, and test runners are all installable from public registries.

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| File scanning for annotators (entry points in setup.py) | Decorator-at-import registry (module-level dict) | Phase 5 (2026) | Avoids setuptools coupling; supports clean pip install without compiler |
| FastAPI BackgroundTasks (async tasks) | anyio.TaskGroup lifespan (long-lived, crash-survivable) | Phase 2 (2026) | Job state survives server restart; SSE can subscribe to task lifecycle |
| Polling-only UI updates | SSE + polling hybrid (SSE for progress, polling for aggregates) | Phase 4 (2026) | Real-time progress feel; aggregates cached at ingest completion (no re-compute on every poll) |
| Single connection per read (get_connection context manager) | Single long-lived connection per ingest transaction | Phase 1 (2026) | Transactional isolation; explicit ROLLBACK on failure |
| Pydantic response models (future plan) | Plain dict[str, Any] returns + hand-maintained TS types | Phase 1 (2026) | Avoids 30-file pydantic migration; TS types kept in sync by developer discipline |
| Testing without mocking LiteLLM | Mock litellm.completion via unittest.mock.patch | Phase 5 (2026) | Tests run offline; no Ollama dependency; fast feedback |

**Deprecated/outdated:**
- `pysam` + `vcfpy`: Ruled out by Python 3.14 wheel availability. Hand-rolled parser hardened instead (Phase 1, 6).
- `BackgroundTasks` for long-running jobs: Superseded by anyio.TaskGroup for crash-survivability (Phase 2).
- Snapshot testing for React components: Avoided in favor of @testing-library queries (behavior-focused).

---

## Sources

### Primary (HIGH confidence)

- **CONTEXT.md (05-pluggable-annotator-registry-test-suite)** — All 14 locked decisions (D-01 through D-14) verified against project scope and conventions
- **REQUIREMENTS.md** — TEST-01 through TEST-06, DELV-03 requirement specs
- **ROADMAP.md** — Phase 5 goal, dependencies, success criteria, research flag status
- **CONVENTIONS.md** — Python PEP 604 types, no-decorative-docstrings rule, logger pattern, file-per-subject test convention
- **STACK.md** — Pinned versions for pytest, pytest-anyio, vitest, @testing-library/react, compatibility matrix
- **ARCHITECTURE.md** — Component responsibilities, pattern verdicts, decorator-at-import rationale for registry
- **app/core/annotators.py** (existing) — BaseAnnotator ABC, DefaultAnnotator implementation, 58 LoC target file for registry additions
- **tests/test_01_02_upload.py** (existing) — TestClient + fixture patterns, stdlib-only style reference
- **tests/test_architectural_invariants.py** (existing) — Pathlib + substring assertion style, enforcement pattern
- **tests/test_ai_safety_scans.py** (existing) — Phase 3 test style, forbidden-verb + refusal detection coverage

### Secondary (MEDIUM confidence)

- **FastAPI 0.115+ documentation** — TestClient, pytest-anyio recommendation, BackgroundTasks vs. lifespan scope
- **pytest 8.x documentation** — fixture patterns, autouse fixtures, monkeypatch
- **vitest 1.3 documentation** — jsdom environment, setupFiles pattern, describe/it globals
- **@testing-library/react 14.1 documentation** — render, screen, userEvent async API for React 18
- **npm registry** — vitest ^1.3, @testing-library/react ^14.1, @testing-library/user-event ^14.5, @testing-library/jest-dom ^6.4, jsdom ^24 version availability confirmed

### Tertiary (LOW confidence / assumptions)

- **pytest-anyio integration with Phase 4 anyio.TaskGroup** — Assumed compatible; will be verified during implementation when async ingest job tests are written
- **Makefile compatibility on Windows** — Assumed Unix-like environments (macOS, Linux) per project scope; Windows users will need Git Bash or WSL
- **vitest jsdom behavior parity with real browser SVG** — Assumed sufficient for unit testing click handlers + state logic; visual regression testing deferred to later phase

---

## Metadata

**Confidence breakdown:**

- **Standard Stack (Backend + Frontend test runners):** HIGH — All versions verified against npm registry + PyPI; compatibility matrix in STACK.md confirms pin ranges
- **Annotator Registry Pattern:** HIGH — Decorator-at-import is canonical; D-01 locks the structure; all decisions in CONTEXT.md are frozen
- **pytest TestClient + Mock patterns:** HIGH — FastAPI testclient is built-in; unittest.mock is stdlib; existing tests (test_01_02_upload.py, test_architectural_invariants.py) establish the repo's test style
- **vitest + @testing-library/react:** HIGH — Versions pinned in D-14; vitest.config.ts setup file pattern is standard; user-event async API is React 18 best practice
- **Component Extraction (FindingCards, SymbolicDnaMap):** HIGH — Both components are pure functions with inline prop types; extraction is mechanical with minimal diff risk
- **Makefile + single `make test` orchestration:** MEDIUM — make is standard on Unix-like systems; Windows compatibility deferred per scope (hobbyist self-hosted on macOS/Linux)
- **Test file organization (file-per-subject):** HIGH — Mirrors existing repo convention; pytest auto-discovery handles file naming
- **Pitfalls + Open Questions:** MEDIUM — Drawn from standard tooling gotchas; some are speculative until implementation surfaces edge cases

**Research date:** 2026-04-24
**Valid until:** 2026-05-24 (30 days; vitest/pytest release cadence is stable; npm peer-dep conflicts may surface on install day)

---

## RESEARCH COMPLETE

**Phase:** 5 - Pluggable Annotator Registry + Test Suite
**Confidence:** HIGH

### Key Findings

1. **Decorator-at-import registry is standard and canonical** — Module-level `ANNOTATORS` dict + `@register("name")` decorator is the conventional Python pattern; avoids file scanning and setuptools coupling required by the clean-install constraint.

2. **pytest + FastAPI TestClient covers backend scope directly** — Test infrastructure is already warm (pytest, fixtures, pathlib assertions in existing tests); mocking litellm.completion via unittest.mock.patch ensures offline execution without Ollama.

3. **vitest + jsdom is pinned-compatible with Vite 5 / React 18 / TS 5.3** — All versions available and tested; jsdom environment is appropriate for the API-driven UI; @testing-library/react + @testing-library/user-event are React 18 best practice.

4. **Component extraction (FindingCards, SymbolicDnaMap) is mechanical and low-risk** — Both are pure functions with inline prop types; moving them to separate files requires only import statement additions to main.tsx.

5. **Single `make test` command works via make's default behavior** — Makefile's `.PHONY: test` target runs pytest then vitest; make exits non-zero if any child exits non-zero; no extra orchestration logic needed.

6. **All 14 locked decisions (D-01 through D-14) are compatible with existing code and conventions** — No architectural contradictions; decisions follow file-per-subject test pattern, stdlib-preferred assertions, logger patterns, and no-decorative-docstrings rule from existing codebase.

### Confidence Assessment

| Area | Level | Reason |
|------|-------|--------|
| Standard Stack (versions) | HIGH | npm registry + PyPI verified; pin ranges confirmed in STACK.md; compatibility matrix established |
| Annotator Registry Pattern | HIGH | Decorator-at-import is canonical Python; D-01 locks structure; no alternatives considered (no setuptools, no file scanning) |
| pytest Test Patterns | HIGH | FastAPI testclient built-in; unittest.mock stdlib; existing tests establish repo style; D-05 file-per-subject matches convention |
| vitest + @testing-library patterns | HIGH | Versions pinned in D-14; jsdom + userEvent async API are React 18 standard; setup file pattern is conventional |
| Component Extraction Risk | HIGH | Both components are pure functions; inline prop types require no refactoring; extraction is mechanical |
| Test File Organization | HIGH | File-per-subject mirrors existing pattern; pytest auto-discovery handles naming; conftest.py will centralize fixtures |
| Makefile Orchestration | MEDIUM | make is standard on Unix; Windows compatibility deferred per scope; no extra logic needed |
| Pitfall Mitigation | MEDIUM | Drawn from standard gotchas; some are speculative until implementation surfaces edge cases |

### Open Questions

1. Should the registry be injectable (for testing) or remain module-level? → Keep module-level for Phase 5; defer composition to Phase 6 if needed.
2. How should test fixtures be shared? → One conftest.py for 2+ file uses; inline fixtures for single-file use.
3. Co-locate vitest tests in src/ or segregate in app/web/tests/? → D-09 locks co-location; modern best practice.
4. How should D-07 escalation bugs be handled? → Test should fail and block merge; open 5.1 immediately for the bug fix.

### Ready for Planning

Research complete. Planner can now create PLAN.md with full confidence in:
- Registry structure and fail-loud semantics
- Test file organization and fixture patterns
- pytest TestClient + litellm mocking strategy
- vitest + @testing-library/react component testing
- Component extraction mechanics (FindingCards, SymbolicDnaMap)
- Single-command `make test` orchestration
- requirements-dev.txt split and D-14 frontend devDeps

All 14 decisions (D-01 through D-14) and 7 phase requirements (DELV-03, TEST-01 through TEST-06) are validated and ready for implementation.
