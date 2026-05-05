---
phase: 05-pluggable-annotator-registry-test-suite
plan: "01"
subsystem: test-infrastructure
tags: [vitest, pytest, makefile, dev-deps, test-setup]
dependency_graph:
  requires: []
  provides:
    - requirements-dev.txt (pytest>=8,<9, pytest-anyio, ruff>=0.5)
    - Makefile test target (chains pytest + vitest)
    - app/web vitest config (jsdom + setupFiles + include glob)
    - app/web/src/test-setup.ts (jest-dom matcher registration)
  affects:
    - 05-02-PLAN.md (backend tests unblocked)
    - 05-03-PLAN.md (frontend vitest tests unblocked)
    - 05-04-PLAN.md (annotator registry tests unblocked)
tech_stack:
  added:
    - vitest ^1.6.1 (installed)
    - "@testing-library/react ^14.x"
    - "@testing-library/user-event ^14.x"
    - "@testing-library/jest-dom ^6.x"
    - jsdom ^24.x
    - "@vitest/coverage-v8 ^1.x"
    - pytest>=8,<9
    - pytest-anyio
    - ruff>=0.5
  patterns:
    - vitest config merged into vite.config.ts (Pitfall 6 single-file strategy)
    - --passWithNoTests flag on vitest run so make test exits 0 before tests exist
key_files:
  created:
    - requirements-dev.txt
    - Makefile
    - app/web/src/test-setup.ts
  modified:
    - app/web/package.json
    - app/web/vite.config.ts
    - app/web/package-lock.json
decisions:
  - "vitest config merged into vite.config.ts (imports from vitest/config) per Pitfall 6 — no config drift between vite and vitest path resolution"
  - "--passWithNoTests added to vitest run script: vitest v1.x exits 1 on empty suite; make test would fail before 05-02/05-03 land tests"
  - "requirements-dev.txt at repo root; requirements.txt untouched (DELV-02 is Phase 6)"
metrics:
  duration: "~3 min"
  completed: "2026-04-24"
  tasks_completed: 2
  files_created: 3
  files_modified: 3
requirements_satisfied:
  - DELV-03
  - TEST-06
---

# Phase 05 Plan 01: Test Infrastructure Foundation Summary

Single-sentence: Vitest + pytest infrastructure wired via repo-root Makefile with jsdom environment, jest-dom matchers, and `--passWithNoTests` guard so `make test` exits clean before downstream test-writing plans land.

## What Was Built

- **`requirements-dev.txt`** at repo root — three exact lines: `pytest>=8,<9`, `pytest-anyio`, `ruff>=0.5`. Runtime `requirements.txt` unchanged.
- **`Makefile`** at repo root with `.PHONY: test install build clean`. The `test` target chains `.venv/bin/python -m pytest tests/ -v` then `cd app/web && npm run test`. Tab-indented per POSIX make. `make test` exits non-zero if either suite fails.
- **`app/web/vite.config.ts`** extended: import changed from `"vite"` to `"vitest/config"` to type the `test` block; `test` block added with `globals: true`, `environment: "jsdom"`, `setupFiles: ["./src/test-setup.ts"]`, `include: ["src/**/*.test.{ts,tsx}"]`; `@` alias added; `server.proxy` retained.
- **`app/web/src/test-setup.ts`** created — one line: `import "@testing-library/jest-dom"` registers all DOM matchers globally.
- **`app/web/package.json`** — `"test": "vitest run --passWithNoTests"` added to scripts; six vitest devDependencies added.
- **`npm install`** ran successfully — 221 packages added, node_modules populated.

## Verification Results

All 6 plan-level verification gates passed:
1. `requirements-dev.txt` shows three lines: pytest, pytest-anyio, ruff
2. `grep -c "pytest" requirements.txt` → 0 (pytest NOT in runtime deps)
3. `grep "jsdom" app/web/vite.config.ts` → match
4. `grep "test-setup" app/web/vite.config.ts` → match
5. `grep '"test"' app/web/package.json` → `"test": "vitest run --passWithNoTests"`
6. `ls Makefile` → exists

`cd app/web && npm run test` exits 0 (no test files found, --passWithNoTests).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Added --passWithNoTests to vitest run script**
- **Found during:** Task 2 acceptance criteria verification
- **Issue:** `vitest run` (v1.x) exits code 1 when no test files are found. The plan acceptance criteria states "exits 0 with 'no test files found' or similar — not a failure" but the actual vitest v1.6.1 default is exit 1. Without the fix, `make test` would fail before plans 05-02/05-03 land any test files.
- **Fix:** Changed `"test": "vitest run"` to `"test": "vitest run --passWithNoTests"` in package.json scripts.
- **Files modified:** `app/web/package.json`
- **Commit:** 0cd6e59

## Self-Check: PASSED

| Item | Status |
|------|--------|
| requirements-dev.txt | FOUND |
| Makefile | FOUND |
| app/web/src/test-setup.ts | FOUND |
| commit 2be4702 (Task 1) | FOUND |
| commit 0cd6e59 (Task 2) | FOUND |
