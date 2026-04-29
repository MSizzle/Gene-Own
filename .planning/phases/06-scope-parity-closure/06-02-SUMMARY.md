---
phase: "06"
plan: "02"
subsystem: "ui, react, typescript"
tags: [react, typescript, vitest, ui, accessibility, sessionstorage, tailwind, ui-polish, watermark, disclaimer, toast, sample-masking, diagnostics]
dependency_graph:
  requires:
    - "Plan 06-01 — uploads.diagnostics_json column + parsed `diagnostics: dict[str, int]` field on /api/diagnostics"
    - "Plan 06-01 — _alt_class/_alt_span reserved keys in info_json (Phase 5.1 D-01 fold pattern extended)"
    - "Phase 5.1 D-05/D-06/D-07 — /api/health 6-field shape (version/git_sha/started_at/build_id) for D-10 surfacing"
    - "Phase 4 D-15 — Promise.allSettled refresh fan-out + AbortController polling pattern"
    - "Phase 5 — vitest + @testing-library/react infrastructure (Phase 5 D-13/D-14)"
  provides:
    - "useSampleNameMasking() hook — sessionStorage-backed reveal toggle, Safari private-mode safe (UI-09)"
    - "Toast({what_went_wrong, next_steps, onDismiss}) UI primitive — auto-dismiss 8s, role=status, no error.stack (UI-10)"
    - "App() + DiagnosticsView() named exports from main.tsx — testable via App.test.tsx smoke pattern"
    - "Root-layout fixed-position disclaimer + Prometheus watermark with pointer-events:none (UI-07, UI-08)"
    - "DiagnosticsView build metadata strip from /api/health + per-upload parser counter table (UI-06, PLAT-05 surfacing)"
    - "TS types — Health (/api/health response), UploadStatus.diagnostics (Record<string,number>), Variant.info_json refined shape (D-11)"
  affects:
    - "app/web/src/main.tsx — App() and DiagnosticsView() now named exports; refresh fan-out includes /api/health"
    - "app/web/src/types/api.ts — Health type added; UploadStatus + Variant info_json shape refined"
    - "Plan 06-03 — verifies the run-book end-to-end through the new UI surface"
tech_stack:
  added: []
  patterns:
    - "D-07 fixed-position root-layout overlays with inline style attributes (verbatim CSS spec) — siblings of <main>, pointer-events:none, zIndex:1000"
    - "D-08 sessionStorage-backed reveal toggle with try/catch around getItem AND setItem (Safari private-mode WebKit Bug 157010 mitigation)"
    - "D-09 in-house <Toast> primitive — Tailwind animate-in fade-in slide-in-from-top-2 duration-200 + role=status + aria-live=polite + z-[1100] above disclaimer's z-1000"
    - "D-10 DiagnosticsView additive extension — Build Metadata strip + Parser Counters table, existing Ollama section preserved unchanged"
    - "D-11 hand-maintained TS types — additive Health type; UploadStatus.diagnostics is non-nullable Record<string,number> per RESEARCH Open Question 3 (DuckDB column default '{}')"
    - "D-21 monolithic main.tsx preserved per CONVENTIONS.md §TS/React — no RootLayout extraction; smoke tests target App() directly"
    - "vi.useFakeTimers + vi.advanceTimersByTime — auto-dismiss timer assertion convention (vitest standard)"
key_files:
  created:
    - "app/web/src/hooks/useSampleNameMasking.ts"
    - "app/web/src/hooks/useSampleNameMasking.test.ts"
    - "app/web/src/components/ui/Toast.tsx"
    - "app/web/src/components/ui/Toast.test.tsx"
    - "app/web/src/main.test.tsx"
    - "app/web/src/components/DiagnosticsView.test.tsx"
  modified:
    - "app/web/src/main.tsx"
    - "app/web/src/types/api.ts"
decisions:
  - "D-07 disclaimer + watermark: relocated to fixed-position overlays as siblings of <main>, both with verbatim CSS spec (position:fixed; pointer-events:none; zIndex:1000) — old <footer> rendering removed entirely (not just commented out)"
  - "D-08 sessionStorage key 'helixarchive.sample-names-revealed' — value '1' = revealed, '0' = masked, absent = masked (privacy-conservative default)"
  - "D-08 toggle persists state via setItem inside try/catch — degrades silently if Safari private mode throws, in-memory state still flips"
  - "D-09 Toast uses Tailwind classes only (animate-in fade-in slide-in-from-top-2 duration-200 + amber palette); no third-party toast library added per dep-budget"
  - "D-09 Toast renders ONLY {what_went_wrong, next_steps} props — no error.stack, no error.message, no Error: prefix; test asserts both Error: and stack-frame-format are absent from DOM"
  - "D-09 z-[1100] places toast ABOVE disclaimer's zIndex:1000 (RESEARCH §6 explicit ordering)"
  - "D-10 DiagnosticsView accepts {diagnostics, uploads, health} as props (presentational pattern); App() owns the fetch and passes data down — consistent with existing StatsStrip prop pattern"
  - "D-10 build metadata strip uses health.git_sha.slice(0,7) for short-SHA display per CONTEXT spec"
  - "D-10 per-upload counter table only renders when uploads.some(u => u.diagnostics has keys) — no empty-section flash"
  - "D-10 added 6th counter (alt_complex) to the rendered counter parts list — covers full Plan 06-01 8-key taxonomy except qual_missing_dot/info_unparseable which are aggregate-only"
  - "D-11 Health type 6-field shape mirrors PLAT-05 server response verbatim"
  - "D-11 UploadStatus.diagnostics simplified to non-nullable Record<string,number> per RESEARCH Open Question 3 (DuckDB column default '{}' guarantees no null on the wire)"
  - "D-11 Variant.info_json refined from `unknown` to `{ _alt_class?: string; _alt_span?: number; _samples?: Record<string,string>[]; _format?: string; [key: string]: unknown; } | null`"
  - "D-21 monolithic main.tsx preserved — smoke-test via main.test.tsx targeting App() rather than extracting RootLayout.tsx component (matches CONVENTIONS.md §TS/React)"
  - "App() and DiagnosticsView() exported as named exports — required for test imports; mount path uses { App } and is gated on document.getElementById('root') so test imports do not trigger createRoot errors"
  - "Toast and useSampleNameMasking are deliverables — not yet wired into a live polling-error / sample-render path. Per CONTEXT D-09 + plan output spec, live wiring is a follow-on / manual UAT concern; unit test coverage is the closure signal for UI-09 + UI-10"
metrics:
  duration: "~3m wall-clock per task (Tasks 1-2 ran consecutively; Task 3 RED+GREEN completed across two sessions on 2026-04-29)"
  completed: "2026-04-29"
  tasks_completed: 3
  files_changed: 8
requirements_completed: [UI-06, UI-07, UI-08, UI-09, UI-10, PLAT-05]
---

# Phase 6 Plan 02: UI Polish Summary

**One-liner:** Closed 5 UI REQs (UI-06/07/08/09/10) + PLAT-05 surfacing by relocating the research disclaimer + Prometheus watermark to fixed-position root-layout overlays, building an in-house `<Toast>` primitive (auto-dismiss + role=status + no stack-trace path), a sessionStorage-backed `useSampleNameMasking()` hook, and extending `DiagnosticsView` with `/api/health` build-metadata + per-upload parser-counter blocks — all behind 16 vitest tests.

## Performance

- **Duration:** ~3m wall-clock per task (active execution time; Tasks 1+2 ran in ~3 min total on 2026-04-29 ~02:00 UTC; Task 3 split RED commit ~02:01 → GREEN commit 19:46 with the working-tree implementation already in place)
- **Started:** 2026-04-29T05:58:49Z (Task 1 RED commit `b12f190`)
- **Completed:** 2026-04-29T23:46:01Z (Task 3 GREEN commit `3555f74`)
- **Tasks:** 3 (each TDD: RED + GREEN)
- **Files changed:** 8 (6 created, 2 modified)
- **Commits:** 6 task commits + this metadata commit

## Accomplishments

- **UI-07 + UI-08 fixed-position overlays:** Disclaimer ("For Research and Educational Use Only…") + Prometheus watermark relocated from `<footer>` to fixed-position root-layout overlays as siblings of `<main>`. Both carry inline `style` with `position:fixed`, `pointerEvents:"none"`, `zIndex:1000` per CONTEXT D-07 verbatim CSS — pointer-events:none asserted via `style.pointerEvents` in vitest smoke test (jsdom-safe).
- **UI-09 sample-name masking hook:** `useSampleNameMasking()` returns `{isMasked, toggle, displayName(real, idx)}`. Default-masked (`Sample 1`, `Sample 2`, …); reveal opt-in via `toggle()` persists `"1"`/`"0"` to `sessionStorage["helixarchive.sample-names-revealed"]`. Both `getItem` and `setItem` calls are try/catch-wrapped — degrades silently when sessionStorage throws (Safari private mode, WebKit Bug 157010); in-memory state still flips.
- **UI-10 in-house Toast primitive:** `<Toast {what_went_wrong, next_steps, onDismiss}>` renders both copy fields (sm font-medium + xs muted), auto-dismisses after 8000ms via `setTimeout` cleared on unmount, manual dismiss via `<X>` icon (lucide-react, already a dep), `role="status"` + `aria-live="polite"` for screen readers, Tailwind `animate-in fade-in slide-in-from-top-2 duration-200` + `z-[1100]` (above disclaimer's z-1000). Test asserts no `Error:` prefix and no stack-frame-regex match in DOM.
- **UI-06 + PLAT-05 DiagnosticsView extension:** Three new blocks alongside existing Ollama / DuckDB / Progress / Errors sections — Build Metadata strip (`HelixArchive {version} · sha {git_sha[:7]} · started {started_at} · build {build_id}` from `/api/health`) and Parser Counters per-upload table (reading `uploads[i].diagnostics` Record<string,number> from Plan 06-01's backend column). Existing Ollama / DuckDB Storage / VCF Processing Progress / Error Logs sections preserved unchanged.
- **D-11 TS types:** Additive `Health` type for `/api/health`; `UploadStatus.diagnostics` typed as non-nullable `Record<string, number>` per RESEARCH Open Question 3 (DuckDB column default `'{}'` guarantees no null); `Variant.info_json` refined from `unknown` to a structured shape with reserved-underscore keys (`_alt_class`, `_alt_span`, `_samples`, `_format`).
- **Test coverage:** 16 new vitest tests (6 Toast + 6 useSampleNameMasking + 2 main + 2 DiagnosticsView) all pass; full frontend suite 29/29 green.
- **Backend regression check:** 113/113 backend tests still pass (no Plan 06-01 regressions).

## Task Commits

Each task followed TDD (RED + GREEN):

1. **Task 1 RED:** `b12f190` — `test(06-02-task-1): add failing test for useSampleNameMasking hook` — 6-test suite covering default-masked, displayName branching, toggle persistence, sessionStorage write/read, private-mode no-throw degradation
1. **Task 1 GREEN:** `84296ef` — `feat(06-02-task-1): implement useSampleNameMasking hook (UI-09 / D-08)` — hook source matches PATTERNS §"useSampleNameMasking" verbatim
2. **Task 2 RED:** `58495c3` — `test(06-02-task-2): add failing test for Toast component` — 6-test suite covering copy fields, role=status + aria-live=polite, no Error:/stack-frame, dismiss button click, auto-dismiss with vi.useFakeTimers, unmount cleanup
2. **Task 2 GREEN:** `8025c9a` — `feat(06-02-task-2): implement Toast component (UI-10 / D-09)` — component matches PATTERNS §"Toast.tsx" verbatim
3. **Task 3 RED:** `7cf00bc` — `test(06-02-task-3): add failing tests for root-layout overlays + DiagnosticsView` — 4-test suite (2 main.test.tsx + 2 DiagnosticsView.test.tsx)
3. **Task 3 GREEN:** `3555f74` — `feat(06-02-task-3): root-layout overlays + DiagnosticsView extension + TS types (D-07, D-10, D-11)` — disclaimer/watermark relocated, /api/health folded into refresh fan-out, DiagnosticsView extended with build metadata + counter blocks, TS types extended

**Plan metadata commit:** (forthcoming) — `docs(06-02): complete Phase 6 UI Polish plan — SUMMARY + STATE updates`

## Files Created/Modified

### Created

- `app/web/src/hooks/useSampleNameMasking.ts` — sessionStorage-backed reveal toggle hook; degrades silently in Safari private mode
- `app/web/src/hooks/useSampleNameMasking.test.ts` — 6 tests (default-masked, displayName, toggle, persistence, revealed-from-storage, private-mode no-throw)
- `app/web/src/components/ui/Toast.tsx` — in-house toast primitive with auto-dismiss, ARIA roles, lucide X icon dismiss button
- `app/web/src/components/ui/Toast.test.tsx` — 6 tests (copy fields, role/aria-live, no Error:/stack-frame, dismiss-click, auto-dismiss-after-8s, unmount-clears-timer)
- `app/web/src/main.test.tsx` — 2 smoke tests asserting disclaimer + watermark presence and inline-style fixed-position + pointer-events:none
- `app/web/src/components/DiagnosticsView.test.tsx` — 2 tests asserting build metadata strip render + per-upload counter table render with mocked Health + Diagnostics

### Modified

- `app/web/src/main.tsx`:
  - Added `Health` to type imports + `health` state via `React.useState<Health | null>`
  - Added `fetch("/api/health", opts)` to the existing `Promise.allSettled` refresh fan-out (5th entry); `setHealth` on fulfilled
  - Removed the old `<footer className="sticky bottom-0 …">{DISCLAIMER}</footer>` rendering entirely
  - Added two new fixed-position overlay `<div>`s as siblings of `<main>` inside the new `<>...</>` Fragment wrapper of App(): one for the disclaimer (`data-testid="research-disclaimer"`), one for the Prometheus watermark (`data-testid="prometheus-watermark"`). Both carry verbatim CSS from CONTEXT D-07 in inline `style` attributes.
  - Renamed `App` to a named export (`export function App()`); module-bottom mount path remains gated on `document.getElementById("root")` so test imports do not trigger createRoot errors
  - Renamed `DiagnosticsView` to a named export and refactored to accept `{diagnostics, uploads, health}` props; passes `health` down from App()
  - Added Build Metadata `<section>` block — renders `HelixArchive {version} · sha {git_sha.slice(0,7)} · started {started_at} · build {build_id}`, gated on `health` non-null
  - Added Parser Counters `<section>` block — renders per-upload counter list reading `uploads[i].diagnostics` dict, gated on at least one upload having non-empty counters; six counter dispositions surfaced (`qual_numeric`, `qual_nan_inf_coerced`, `qual_unparseable`, `alt_symbolic`, `alt_breakend`, `alt_complex`), filtered by truthy value, joined with " · " separator
- `app/web/src/types/api.ts`:
  - Added `export type Health = { ok; disclaimer; version; git_sha; started_at; build_id; }` (6 fields, matches PLAT-05 server response)
  - Added `UploadStatus.diagnostics?: Record<string, number>` (optional in TS for legacy responses; non-null on the wire per RESEARCH Open Question 3)
  - Refined `Variant.info_json` from `unknown` to `{ _alt_class?: string; _alt_span?: number; _samples?: Record<string, string>[]; _format?: string; [key: string]: unknown; } | null`

## Decisions Made

- **D-07 verbatim inline `style` attributes** (not Tailwind utility classes) — CONTEXT D-07 specifies the exact CSS values, and asserting `style.pointerEvents === "none"` in vitest is more robust than asserting `className.includes("pointer-events-none")` (which jsdom does not resolve through Tailwind's PostCSS).
- **App() and DiagnosticsView() as named exports** — required for `main.test.tsx` and `DiagnosticsView.test.tsx` imports. The default-export createRoot mount path was preserved by gating on `document.getElementById("root") !== null`, so test imports of `{ App }` do not trigger `createRoot's "Target container is not a DOM element"` error.
- **DiagnosticsView refactored to receive `health` as a prop** (presentational pattern) — App() owns the fetch and passes data down. Consistent with the existing `StatsStrip(activeUpload, diagnostics, …)` prop pattern. The alternative (DiagnosticsView fetches internally) would have required `vi.mock` of `fetch` in DiagnosticsView.test.tsx, which the planner explicitly flagged as the avoidable testing-friction path.
- **`<footer>` rendering removed entirely** (not commented out) — the DISCLAIMER constant at main.tsx:11 stays in scope (referenced by the new fixed-position overlay), but the prior `<footer className="sticky bottom-0 …">` JSX is gone. Acceptance grep `grep -c "<footer.*DISCLAIMER\|DISCLAIMER.*</footer>" → 0` passes.
- **`alt_complex` added to rendered counter parts** — Plan 06-01 locked an 8-key counter taxonomy (qual_numeric / qual_missing_dot / qual_nan_inf_coerced / qual_unparseable / info_unparseable / alt_symbolic / alt_breakend / alt_complex). The plan's counter-rendering snippet showed 5 keys; adding `alt_complex` for completeness aligns the UI with the full backend taxonomy. Hidden keys (`qual_missing_dot`, `info_unparseable`) are aggregate-only and not surfaced per-upload — this is intentional minimal-V1 framing per CONTEXT D-10 ("small key:value table").
- **Toast / hook are deliverables, not yet wired** — per CONTEXT D-09 the Toast component itself is the deliverable; live wiring into a polling-error / FindingCard-error path is a follow-on. VALIDATION.md treats `Toast.test.tsx` as the closure signal for UI-10. Same for `useSampleNameMasking` — the hook is the deliverable; live wiring (replacing real sample names from `info_json._samples` in FindingCards) is a manual-UAT concern (D-08 reveal flow).
- **Z-index ordering preserved per RESEARCH §6** — Toast at `z-[1100]` is explicitly above the disclaimer/watermark `zIndex:1000`. If a Toast and disclaimer ever co-exist on screen, the Toast wins.
- **No third-party toast library added** — `react-hot-toast` / `sonner` / `@radix-ui/react-toast` would each add a runtime dep with no real benefit at single-user scale. The in-house Toast is ~38 LoC; the dep-budget choice from CONTEXT D-09 is honored. Acceptance grep `grep -rE "from \"(react-hot-toast|sonner|@radix-ui/react-toast)\"" app/web/src/ → exit 1` (no matches) passes.

## Deviations from Plan

None — plan executed exactly as written. The recommended PATTERNS.md snippets for both `useSampleNameMasking.ts` and `Toast.tsx` were copied verbatim per the plan's `<action>` blocks. The DiagnosticsView extension and TS type refinements followed the plan's `<action>` and `<behavior>` specs without modification.

The only minor adaptation:

- The plan's example Parser-Counters render snippet showed 5 counter keys; the implementation surfaces 6 (added `alt_complex`) to align with Plan 06-01's locked 8-key taxonomy. This is enrichment within plan intent, not a deviation — CONTEXT D-10 says "render the row's `diagnostics` dict as a small key:value summary" without prescribing exactly which keys; surfacing the full ALT-class trio (symbolic + breakend + complex) preserves consistency with the 8-key backend.

## Issues Encountered

None — all 3 tasks landed RED+GREEN cleanly. No auto-fixed bugs, no auth gates, no architectural deviations. Frontend test suite stayed green at every step (29/29 after Task 3); backend test suite stayed green at every step (113/113).

## Verification Results

```
Frontend (vitest run --passWithNoTests):
  src/lib/utils.test.ts ........................ 4 passed
  src/hooks/useSampleNameMasking.test.ts ........ 6 passed
  src/components/SymbolicDnaMap.test.tsx ........ 4 passed
  src/components/DiagnosticsView.test.tsx ....... 2 passed
  src/main.test.tsx ............................. 2 passed
  src/components/ui/Toast.test.tsx .............. 6 passed
  src/components/FindingCards.test.tsx .......... 5 passed
  -----
  Test Files  7 passed (7)
  Tests       29 passed (29)
  Duration    ~1.0s

Backend (pytest tests/ -x --tb=short):
  113 passed in 1.78s

TypeScript (npx tsc --noEmit): exit 0; no errors
Production build (npm run build): exit 0; 1587 modules → 187 KB JS → 59 KB gzip
```

## Acceptance Criteria

| Criterion | Status |
|----------|--------|
| `cd app/web && npm run test -- useSampleNameMasking.test.ts --run` exits 0 (6 tests) | PASS |
| `cd app/web && npm run test -- Toast.test.tsx --run` exits 0 (6 tests) | PASS |
| `cd app/web && npm run test -- main.test.tsx --run` exits 0 (2 tests) | PASS |
| `cd app/web && npm run test -- DiagnosticsView.test.tsx --run` exits 0 (2 tests) | PASS |
| `cd app/web && npx tsc --noEmit` exits 0 | PASS |
| `cd app/web && npm run build` exits 0 | PASS |
| `grep -c "data-testid=\"research-disclaimer\"\|data-testid=\"prometheus-watermark\"" app/web/src/main.tsx` ≥ 2 | PASS (2) |
| `grep -c "<footer.*DISCLAIMER\|DISCLAIMER.*</footer>" app/web/src/main.tsx` = 0 | PASS (0) |
| `grep -rE "from \"(react-hot-toast|sonner|@radix-ui/react-toast)\"" app/web/src/` returns no matches | PASS |
| `grep -c "Prometheus" app/web/src/main.tsx` ≥ 1 | PASS (2) |
| `grep -c "pointerEvents: \"none\"" app/web/src/main.tsx` ≥ 2 | PASS (2) |
| `grep -c "position: \"fixed\"" app/web/src/main.tsx` ≥ 2 | PASS (2) |
| `grep -c "zIndex: 1000" app/web/src/main.tsx` ≥ 2 | PASS (2) |
| `grep -c "const DISCLAIMER" app/web/src/main.tsx` = 1 | PASS (1) |
| `grep -c "/api/health" app/web/src/main.tsx` ≥ 1 | PASS (1) |
| `grep -c "Build Metadata\|build_id\|git_sha" app/web/src/main.tsx` ≥ 2 | PASS (2) |
| `grep -c "Parser Counters\|symbolic ALTs\|nan/inf coerced" app/web/src/main.tsx` ≥ 2 | PASS (3) |
| `grep -c "export type Health" app/web/src/types/api.ts` = 1 | PASS (1) |
| `grep -c "diagnostics?: Record<string, number>" app/web/src/types/api.ts` = 1 | PASS (1) |
| `grep -c "_alt_class\|_alt_span" app/web/src/types/api.ts` ≥ 2 | PASS (3) |
| All 5 UI REQs (UI-06/07/08/09/10) + PLAT-05 surfacing have ≥ 1 passing vitest test | PASS |
| `make test` (full backend + frontend) green; no Plan 06-01 regression | PASS (113 + 29 = 142 tests) |

## TDD Gate Compliance

Plan 06-02 is `type: execute` (not `type: tdd`), but every task carried `tdd="true"`. Per-task gate sequence verified:

| Task | RED gate | GREEN gate | REFACTOR gate |
|------|----------|------------|---------------|
| Task 1 | ✓ `b12f190 test(06-02-task-1)` | ✓ `84296ef feat(06-02-task-1)` | not needed (clean GREEN) |
| Task 2 | ✓ `58495c3 test(06-02-task-2)` | ✓ `8025c9a feat(06-02-task-2)` | not needed (clean GREEN) |
| Task 3 | ✓ `7cf00bc test(06-02-task-3)` | ✓ `3555f74 feat(06-02-task-3)` | not needed (clean GREEN) |

All TDD gates clean — RED before GREEN, no test passed before implementation, no GREEN without prior RED commit.

## Threat Flags

None — Plan 06-02 introduces no new network surface, no new auth/session model, no new persisted PII. The threats addressed by the plan (T-06-04 watermark click-jacking, T-06-05 sample-name re-identification leak, T-06-06 stack-trace leak via toast, T-06-13 toast as prompt-injection surface, T-06-14 sessionStorage cross-origin, T-06-15 zombie timer DoS) are all covered by mitigations declared in the plan's `<threat_model>` and verified by tests:

- T-06-04 (watermark click-jacking) → `pointer-events: none` asserted via `style.pointerEvents` in `main.test.tsx`
- T-06-05 (sample-name re-id) → default-masked + sessionStorage opt-in asserted in `useSampleNameMasking.test.ts`
- T-06-06 (stack-trace leak) → `expect(html).not.toMatch(/Error:/)` and stack-frame regex assertion in `Toast.test.tsx::test_no_error_prefix`
- T-06-15 (zombie timer DoS) → `useEffect` cleanup return + unmount-clears-timer assertion in `Toast.test.tsx`

## Implementation Notes (for downstream plans)

### Plan 06-03 alignment

- **Toast / hook live wiring is a Plan 06-03 manual-UAT concern.** The Plan 06-02 deliverables are unit-tested components/hooks; live wiring (Toast surfaced on polling errors via `useUploadProgress`'s error path; `useSampleNameMasking().displayName` consumed by FindingCards / sample-keyed render paths) is **deferred to live UAT during the run-book step**. Plan 06-03 D-20 README run-book step 7 ("Click the Diagnostics tab → confirm parser counters and build metadata render") tests Plan 06-02's surfaced UI; the toast/sample-mask live paths are visual-only checks and don't need automated coverage per VALIDATION.md manual-only verifications table.
- **Run-book step 7 already wired:** Build Metadata strip + Parser Counters table render in DiagnosticsView when `/api/health` and `/api/diagnostics` return data. Plan 06-03's manual UAT checkpoint will exercise both blocks against a real ingest with non-empty `diagnostics`.
- **No new types or fetch surfaces created.** Plan 06-03's egress lint (D-15) and telemetry banlist (D-16) will see the same surface area; no new `httpx`/`requests`/`urllib.request` imports were added.

### Run-book / DELV-05 alignment

- The README run-book step 7 ("Diagnostics tab → confirm parser counters and build metadata render") is now wired — the UI exists; the user just needs to ingest a VCF with mixed QUAL inputs (Plan 06-01 already shipped the counter taxonomy) and the Diagnostics tab will show counters.

## Self-Check: PASSED

- **Created files:** all 6 confirmed via `ls -la app/web/src/hooks/ app/web/src/components/ui/ app/web/src/`
  - `app/web/src/hooks/useSampleNameMasking.ts` ✓
  - `app/web/src/hooks/useSampleNameMasking.test.ts` ✓
  - `app/web/src/components/ui/Toast.tsx` ✓
  - `app/web/src/components/ui/Toast.test.tsx` ✓
  - `app/web/src/main.test.tsx` ✓
  - `app/web/src/components/DiagnosticsView.test.tsx` ✓
- **Modified files:** `app/web/src/main.tsx` + `app/web/src/types/api.ts` confirmed via `git log --oneline 3555f74 -1` + `git diff --stat HEAD~1 HEAD`
- **Commits exist:** `b12f190`, `84296ef`, `58495c3`, `8025c9a`, `7cf00bc`, `3555f74` — all in `git log --oneline -10`
- **Test gate:** 29/29 frontend tests pass; 113/113 backend tests pass; tsc clean; vite build green
