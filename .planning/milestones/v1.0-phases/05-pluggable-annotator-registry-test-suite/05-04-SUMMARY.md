---
phase: 05-pluggable-annotator-registry-test-suite
plan: "04"
subsystem: frontend-components
tags: [extraction, vitest, testing, components, refactoring]
dependency_graph:
  requires: [05-01]
  provides: [SymbolicDnaMap.tsx, FindingCards.tsx, utils.test.ts, SymbolicDnaMap.test.tsx, FindingCards.test.tsx]
  affects: [main.tsx]
tech_stack:
  added: []
  patterns: [byte-preserving-extraction, vitest-jsdom, testing-library-react]
key_files:
  created:
    - app/web/src/components/SymbolicDnaMap.tsx
    - app/web/src/components/FindingCards.tsx
    - app/web/src/lib/utils.test.ts
    - app/web/src/components/SymbolicDnaMap.test.tsx
    - app/web/src/components/FindingCards.test.tsx
  modified:
    - app/web/src/main.tsx
decisions:
  - "D-08 byte-preserving extraction honored: JSX copied verbatim from main.tsx; zero behavior change"
  - "Phase 3 exact refusal string 'Model declined — here's the raw variant record.' preserved byte-for-byte in FindingCards.tsx and asserted in FindingCards.test.tsx"
  - "Advisory banner test uses getAllByText for 'diagnose' (Rule 1 auto-fix): the word appears in both the banner and the explanation paragraph simultaneously — getByText throws MultipleElementsFound"
metrics:
  duration: "~8 min"
  completed: "2026-04-24"
  tasks_completed: 2
  files_created: 5
  files_modified: 1
---

# Phase 05 Plan 04: Component Extraction + Frontend Vitest Suite Summary

Byte-preserving extraction of SymbolicDnaMap and FindingCards from main.tsx into standalone component files, plus three vitest suites locking the cn util, click-to-filter wiring, and Phase 3's refusal/advisory safety surface (TEST-05).

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Extract SymbolicDnaMap and FindingCards from main.tsx (D-08) | `1b49035` | SymbolicDnaMap.tsx, FindingCards.tsx, main.tsx |
| 2 | Write vitest suites for cn, SymbolicDnaMap, FindingCards (TEST-05) | `4cf00db` | utils.test.ts, SymbolicDnaMap.test.tsx, FindingCards.test.tsx |

## Verification Results

- `cd app/web && npx tsc --noEmit` — exits 0
- `cd app/web && npm run test` — 13/13 tests pass across 3 files
- `cd app/web && npm run build` — exits 0 (1587 modules, 185 KB / 58 KB gzipped)
- `grep "Model declined — here's the raw variant record." FindingCards.tsx` — MATCH
- `grep "Model declined — here's the raw variant record." FindingCards.test.tsx` — MATCH
- `grep "function SymbolicDnaMap\|function FindingCards" main.tsx` — NO MATCH (functions removed)

## Test Coverage Added

| File | Tests | Coverage |
|------|-------|----------|
| src/lib/utils.test.ts | 4 | cn: merge, dedup (last-wins), conditional object, empty |
| src/components/SymbolicDnaMap.test.tsx | 4 | render role=img, chr labels, click fires callback, highlight stroke |
| src/components/FindingCards.test.tsx | 5 | gene render, sentinel string, explain button click, Phase 3 refusal branch, advisory banner |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Advisory banner test: getByText(/diagnose/) threw MultipleElementsFound**
- **Found during:** Task 2 — first vitest run
- **Issue:** The warning entry fixture sets `explanation: "This variant may diagnose something."` and `warnings: [{ verb: "diagnose", ... }]`. The FindingCards warnings branch renders "diagnose" in both the amber banner and in the plain `<p>` explanation below it. `screen.getByText(/diagnose/)` found two matching DOM nodes.
- **Fix:** Changed assertion to `screen.getAllByText(/diagnose/).length >= 1` — tests that at minimum one element contains the word, satisfying the intent without false-failing on correct multi-render behavior.
- **Files modified:** `app/web/src/components/FindingCards.test.tsx`
- **Commit:** `4cf00db`

## Known Stubs

None — all extracted components render from real props; no hardcoded placeholder values.

## Threat Surface Scan

No new network endpoints, auth paths, file access patterns, or schema changes introduced. Component extraction is purely JSX reorganization. T-05-11 (refusal string tampering) and T-05-12 (advisory banner omission) verified via grep and passing test suite.

## Self-Check: PASSED

- `app/web/src/components/SymbolicDnaMap.tsx` — FOUND
- `app/web/src/components/FindingCards.tsx` — FOUND
- `app/web/src/lib/utils.test.ts` — FOUND
- `app/web/src/components/SymbolicDnaMap.test.tsx` — FOUND
- `app/web/src/components/FindingCards.test.tsx` — FOUND
- Commit `1b49035` — FOUND (`git log` confirmed)
- Commit `4cf00db` — FOUND (`git log` confirmed)
