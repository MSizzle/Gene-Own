---
phase: 05-pluggable-annotator-registry-test-suite
reviewed: 2026-04-24T00:00:00Z
depth: standard
files_reviewed: 17
files_reviewed_list:
  - Makefile
  - requirements-dev.txt
  - app/core/annotators.py
  - app/web/package.json
  - app/web/vite.config.ts
  - app/web/src/test-setup.ts
  - app/web/src/main.tsx
  - app/web/src/components/SymbolicDnaMap.tsx
  - app/web/src/components/FindingCards.tsx
  - app/web/src/components/SymbolicDnaMap.test.tsx
  - app/web/src/components/FindingCards.test.tsx
  - app/web/src/lib/utils.test.ts
  - tests/conftest.py
  - tests/test_annotators_registry.py
  - tests/test_parser_edge_cases.py
  - tests/test_dal.py
  - tests/test_routes_api.py
findings:
  critical: 0
  warning: 2
  info: 9
  total: 11
status: issues_found
---

# Phase 5: Code Review Report

**Reviewed:** 2026-04-24
**Depth:** standard
**Files Reviewed:** 17
**Status:** issues_found

## Summary

Phase 5 delivers the pluggable annotator registry (`app/core/annotators.py`), the Python test suite (annotators registry, parser edge cases, DAL, API routes), the Vitest front-end tests (SymbolicDnaMap, FindingCards, utils), plus the build plumbing (Makefile, requirements-dev.txt, package.json, vite.config.ts, test-setup.ts). Component extraction into `SymbolicDnaMap.tsx` and `FindingCards.tsx` is also in scope.

Overall the phase is clean with respect to the project's hard constraints: no network egress is introduced in the Truth Layer, no telemetry, no pydantic models, no `async def` in `app/core/*`, and all tests are designed to run offline with LiteLLM mocked. Phase 1–4 bugs surfaced by the test suite are correctly escalated via `pytest.xfail("ESCALATE-5.1: ...")` and are explicitly out of scope for this review per project convention.

Two warning-level issues exist: a mock-target bug in `test_routes_api.py` that contradicts the file's own documented "patch where it is used" guidance, and a non-trivial dependency misclassification in `package.json` that affects production installs. The remaining findings are unused imports, accessibility gaps on interactive SVG elements, and minor convention drift.

## Warnings

### WR-01: Mock target for `submit_ingest_job` patches the source module, not the binding site in routes

**File:** `tests/test_routes_api.py:41`, `tests/test_routes_api.py:104`
**Issue:** The fixture at line 41 uses `patch("app.core.jobs.submit_ingest_job")` and the same target is used inside `test_upload_happy_path` at line 104. However, `app/api/routes.py:19` does `from app.core.jobs import submit_ingest_job`, which binds the name into the `app.api.routes` namespace. Per the standard Python mock "patch where it is used" rule — which this file's own docstring (lines 14–17) correctly cites for `copy_with_size_cap` and `get_variant` — the mock must target `app.api.routes.submit_ingest_job`. As written, the real `submit_ingest_job` is still called from `routes.create_upload`, which schedules a background ingest on the lifespan-owned anyio TaskGroup and writes to DuckDB. The assertion that the mock intercepted the call is never made, so this silently fails open: the tests pass even though the intended isolation is not in effect. This is an inconsistency with the file's own documented convention and should be fixed so upload tests do not trigger real background ingest side-effects during `make test`.
**Fix:**
```python
# tests/test_routes_api.py
@pytest.fixture(scope="module")
def client():
    import main as main_module
    with patch("app.api.routes.submit_ingest_job"):  # was: "app.core.jobs.submit_ingest_job"
        with TestClient(main_module.app) as c:
            yield c

# test_upload_happy_path
with patch("app.api.routes.submit_ingest_job"):
    with patch("app.api.routes.copy_with_size_cap", return_value=len(_MINIMAL_VCF)):
        ...
```

### WR-02: Build-time dependencies declared in `dependencies` instead of `devDependencies`

**File:** `app/web/package.json:12-22`
**Issue:** `@vitejs/plugin-react` and `vite` are listed under `dependencies` rather than `devDependencies`. Both are strictly build-time tools — the built `dist/` bundle that FastAPI mounts at `/` does not need them at runtime. Shipping them under `dependencies` means any consumer doing `npm install --production` pulls them anyway, and more importantly muddies the signal of what actually ships with the SPA. This is out of step with the other tooling (`typescript`, `tailwindcss`, `postcss`, `autoprefixer`, `vitest`) which are correctly in `devDependencies`. CONVENTIONS.md does not explicitly cover this but the existing codebase pattern clearly separates runtime React deps from tooling.
**Fix:**
```json
{
  "dependencies": {
    "class-variance-authority": "^0.7.0",
    "clsx": "^2.1.0",
    "lucide-react": "^0.468.0",
    "tailwind-merge": "^2.2.0",
    "tailwindcss-animate": "^1.0.7",
    "react": "^18.2.0",
    "react-dom": "^18.2.0"
  },
  "devDependencies": {
    "@vitejs/plugin-react": "^4.2.1",
    "vite": "^5.0.12",
    ...existing devDependencies...
  }
}
```

## Info

### IN-01: Unused imports in test modules

**File:** `tests/test_annotators_registry.py:11`, `tests/test_parser_edge_cases.py:8`, `tests/test_dal.py:10`, `tests/test_routes_api.py:20-21`
**Issue:** Several test files carry imports that are never referenced:
- `test_annotators_registry.py:11` — `import inspect` (not used anywhere; only the `Path`-based source inspection is used)
- `test_parser_edge_cases.py:8` — `import io` (only `gzip`, `Path`, `pytest`, and conditionally-imported `math` / `zlib` are used)
- `test_dal.py:10` — `import pytest` (no `pytest.raises`, `pytest.fixture`, or `pytest.xfail` in this file)
- `test_routes_api.py:20` — `from pathlib import Path` (unused)
- `test_routes_api.py:21` — `MagicMock` from the `unittest.mock` import (only `patch` is used)

These will be flagged by `ruff` (listed in `requirements-dev.txt`) under rule `F401` as soon as it is run against `tests/`.
**Fix:** Delete the unused import lines.

### IN-02: Interactive SVG elements lack accessible names

**File:** `app/web/src/components/SymbolicDnaMap.tsx:36-45`, `app/web/src/components/SymbolicDnaMap.tsx:51-61`
**Issue:** The `<line>` and `<circle>` elements are keyboard-focusable (`tabIndex={0}`) and have click/key handlers, which makes them de-facto buttons, but they carry no `role="button"` and no `aria-label`. A screen-reader user tabbing through the map hears an unlabeled focusable element. The parent SVG has `role="img"` + `aria-label` (good), and CONVENTIONS.md explicitly calls out the non-decorative SVG pattern, so the intent is clearly present — the per-lane and per-bin interactives just missed the same treatment.
**Fix:**
```tsx
<line
  ...
  role="button"
  aria-label={`Focus chromosome ${chrom}`}
  onClick={() => onFocusedChromChange(chrom)}
  onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") onFocusedChromChange(chrom); }}
/>
<circle
  ...
  role="button"
  aria-label={`Focus chromosome ${chrom} at ${bin.megabase_bin}Mb (${bin.count} variants)`}
  onClick={() => onFocusedChromChange(chrom)}
  onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") onFocusedChromChange(chrom); }}
/>
```

### IN-03: Decorative function-level docstrings in `app/core/annotators.py`

**File:** `app/core/annotators.py:8-12`, `app/core/annotators.py:21-25`
**Issue:** CONVENTIONS.md line 18: "No per-function docstrings except the class docstrings in `annotators.py`. Don't add decorative docstrings; match the existing minimalism." `register()` and `get_annotator()` both carry prose docstrings. The class docstrings on `BaseAnnotator` and `DefaultAnnotator` are explicitly allowed — the function-level docstrings are not. The content is also redundant with what the code clearly expresses.
**Fix:** Delete the function docstrings (keep the class docstrings). The `raise ValueError(...)` / `raise KeyError(...)` lines with their f-string messages already document the fail-loud contract unambiguously.

### IN-04: Redundant `ANNOTATORS.clear()` before `importlib.reload()`

**File:** `tests/conftest.py:14-15`
**Issue:** `_ann_module.ANNOTATORS.clear()` at line 14 is a no-op: the immediate `importlib.reload(_ann_module)` on line 15 re-executes `ANNOTATORS: dict[str, type[...]] = {}` and binds a fresh dict into the module namespace, making the prior clear irrelevant. The post-`yield` clear at line 17 is also redundant — the next test's fixture invocation re-reloads. The fixture works correctly; the extra clears just obscure intent and invite future confusion about whether clearing vs. reloading is the mechanism.
**Fix:**
```python
@pytest.fixture(autouse=True)
def reset_annotator_registry():
    import app.core.annotators as _ann_module
    importlib.reload(_ann_module)
    yield
```

### IN-05: `Math.max(...spread, 1)` pattern on potentially large arrays

**File:** `app/web/src/components/SymbolicDnaMap.tsx:13`
**Issue:** `Math.max(...density.map((item) => item.count), 1)` spreads the density array into `Math.max` arguments. For the project's density cadence this is well under any engine limit, but for a defensive upper-bound it is worth noting that some JS engines start refusing spreads above roughly 10k–100k elements. Also, `Math.max()` on an empty array returns `-Infinity`, so the `, 1` guard is load-bearing — a passing reader would not know that. The density endpoint has no documented maximum, so in principle this could grow.
**Fix:** Use a reduce to make the intent explicit and cap-free:
```tsx
const maxCount = density.reduce((acc, item) => Math.max(acc, item.count), 1);
```

### IN-06: Cleanup-function closure races with interval refresh

**File:** `app/web/src/main.tsx:62-76`
**Issue:** The effect assigns `cleanup = (await refresh()) ?? (() => {})` inside an async `run()`. The `setInterval` callback also calls `cleanup()` before invoking `run()` again. If the interval fires before the previous `run()` resolves, `cleanup` is still pointing at the *previous* abort function — which is fine — but there is a window in which a new `AbortController` has been created inside the newer `refresh()` and the pending cleanup will not abort the newest in-flight requests. In practice this is benign (stale fetches just write into already-superseded state with the `Promise.allSettled` guard at lines 53–56), but the comment at line 51 claims "only update state if the fetch succeeded" — it does not address the cleanup ordering. The behavior is correct enough for a local tool, just worth a note when touching this code.
**Fix:** No change required. If the pattern is later extracted, prefer a `useRef<AbortController | null>` and abort the ref before kicking off a new fetch, rather than relying on closure capture of `cleanup`.

### IN-07: IIFE-in-JSX for explanation rendering is hard to skim

**File:** `app/web/src/components/FindingCards.tsx:44-84`
**Issue:** The four-branch explanation rendering (no entry / string / refusal+fallback / warnings / plain) is implemented as an immediately-invoked arrow function inside JSX. It works correctly and is well tested, but at 40+ lines it reads as a code smell: a reader cannot distinguish it from the surrounding JSX at a glance. Given CONVENTIONS.md prefers plain `function` declarations at module scope, extracting this into a small `ExplanationBlock({ entry })` component below `FindingCards` would match the project style and reduce the parent's cognitive load.
**Fix:** Extract to a sibling component in the same file:
```tsx
function ExplanationBlock({ entry }: { entry: ExplainResponse | string | undefined }) {
  if (!entry) return null;
  if (typeof entry === "string") return <p className="...">{entry}</p>;
  if (entry.refusal && entry.fallback) return <RefusalFallback entry={entry} />;
  if (entry.warnings.length > 0) return <AdvisoryExplanation entry={entry} />;
  return <p className="...">{entry.explanation}</p>;
}
```

### IN-08: `requirements-dev.txt` diverges from CLAUDE.md stack list

**File:** `requirements-dev.txt:1-3`
**Issue:** CLAUDE.md lines 22–23 list dev tooling as `pytest>=8,<9`, `pytest-anyio`, `vitest`, `@testing-library/react`, `jsdom`. The Python side of `requirements-dev.txt` has `pytest>=8,<9` and `ruff>=0.5` but no `pytest-anyio`. Phase 5 does not exercise async test patterns, so this is not a current blocker — but Phase 4 already introduced anyio-based job management and Phase 5.1 will likely want async lifespan / SSE tests. Adding it now keeps the stack in sync with the documented intent.
**Fix:** Either (a) add `pytest-anyio` to `requirements-dev.txt` proactively, or (b) amend CLAUDE.md to note `pytest-anyio` is deferred. Consistency matters more than which option is chosen.

### IN-09: `test-setup.ts` is a single-line file

**File:** `app/web/src/test-setup.ts:1`
**Issue:** `import "@testing-library/jest-dom";` is the only line. This is functionally correct and idiomatic for Vitest+Testing-Library. Pointing it out only because it is easy to forget the file exists when debugging test failures — if future setup is needed (e.g. `afterEach(cleanup)`, fake timers, global fetch mock for SSE tests) this is the right home for it.
**Fix:** No change required.

---

_Reviewed: 2026-04-24_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
