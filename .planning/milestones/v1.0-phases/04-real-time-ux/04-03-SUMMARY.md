---
phase: 04-real-time-ux
plan: "03"
subsystem: api
tags: [fastapi, starlette, middleware, cache-control, cors, sse, react, typescript, polling]

# Dependency graph
requires:
  - phase: 04-01
    provides: app/api/events.py with router export; anyio BlockingPortal in jobs.py
  - phase: 04-02
    provides: density_summary materialization; focusedChrom click-to-filter wiring
provides:
  - NoStoreApiMiddleware: Cache-Control no-store on all /api/* responses
  - SpaStaticFiles: per-path cache headers (assets immutable, index.html no-store, others no-cache)
  - events router registered with /api prefix — SSE endpoint now reachable at /api/uploads/{id}/events
  - CORS middleware removed entirely (PLAT-08)
  - refresh() rewritten with Promise.allSettled + AbortController per tick (UI-04)
affects: [05-annotator-registry, 06-scope-parity, frontend-cache-hygiene]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "NoStoreApiMiddleware ASGI pattern: intercepts http.response.start to inject Cache-Control header via MutableHeaders"
    - "SpaStaticFiles subclass overrides get_response to set per-path cache directives without touching route logic"
    - "Route ordering invariant: middleware → API routers → SSE router → SPA catch-all mount (any inversion would shadow /api/*)"
    - "Promise.allSettled polling: per-endpoint state updates; rejected entries silently keep prior state (no blank-UI flash)"
    - "AbortController per tick: previous tick's in-flight requests cancelled before next tick starts"

key-files:
  created: []
  modified:
    - main.py
    - app/web/src/main.tsx

key-decisions:
  - "CORS removal is total (no env-var guard, no DEBUG mode) — same-origin production + Vite proxy in dev make CORS redundant and its presence masks proxy misconfigurations (PLAT-08)"
  - "NoStoreApiMiddleware registered via add_middleware (outermost) rather than as a route dependency — covers 404s, error handlers, and SSE responses that bypass route-level dependencies"
  - "SpaStaticFiles uses response.status_code == 200 guard before setting headers — avoids touching 404 redirect responses from StaticFiles html=True fallback"
  - "AbortError from ctl.abort() is treated identically to a network failure — a rejected allSettled entry whose prior state persists; no console.error needed"

patterns-established:
  - "ASGI middleware cache injection via MutableHeaders(raw=message.setdefault('headers', [])) — mutates in-place before send()"
  - "StaticFiles subclass for per-path cache policy — avoids monkey-patching or middleware path-parsing for static files"

requirements-completed: [UI-01, UI-04, PLAT-08, PLAT-09]

# Metrics
duration: 2min
completed: 2026-04-24
---

# Phase 4 Plan 03: main.py Wiring + Polling Hardening Summary

**CORS removed, Cache-Control middleware and SPA-aware StaticFiles subclass added to main.py, SSE events router registered, and frontend polling rewritten with Promise.allSettled + AbortController per tick for transient-failure resilience**

## Performance

- **Duration:** ~2 min
- **Started:** 2026-04-24T13:54:02Z
- **Completed:** 2026-04-24T13:56:27Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- `main.py`: CORSMiddleware import and add_middleware call removed entirely (PLAT-08). `NoStoreApiMiddleware` ASGI class added — sets `Cache-Control: no-store` on all `/api/*` responses via `MutableHeaders` intercept. `SpaStaticFiles(StaticFiles)` subclass added — per-path cache directives: `assets/*` immutable, `index.html` and SPA catch-all `no-store must-revalidate`, everything else `no-cache`. `events_module.router` registered with `prefix="/api"` before the SPA mount — SSE endpoint is now reachable. Route ordering invariant preserved per D-16/D-20: middleware → `api_router` → `events_module.router` → `SpaStaticFiles` mount.
- `app/web/src/main.tsx`: `refresh()` rewritten with `Promise.allSettled` replacing `Promise.all`. Each of the four endpoints is independent — a transient failure on one leaves the other three's state intact. `AbortController` created per tick; `ctl.abort()` returned as cleanup function so the `useEffect` can cancel in-flight requests from the previous tick. State setters only called on `status === "fulfilled"` entries. `useEffect` uses `async run() + cleanup` pattern with `clearInterval` on unmount.

## Task Commits

1. **Task 1: main.py — CORS removal, NoStoreApiMiddleware, SpaStaticFiles, events router** — `355663d` (feat)
2. **Task 2: Frontend — refresh() rewritten with Promise.allSettled + AbortController** — `c655c8c` (feat)

**Plan metadata:** (committed below)

## Files Created/Modified

- `main.py` — CORSMiddleware removed; `NoStoreApiMiddleware` class; `SpaStaticFiles` class; `events_module.router` registered; `MutableHeaders` import from starlette
- `app/web/src/main.tsx` — `refresh()` rewritten: Promise.allSettled, AbortController per tick, per-endpoint fulfilled guard on state setters; `useEffect` async cleanup pattern

## Decisions Made

1. **CORS removal is total** — no `if DEBUG:` guard or env-var escape hatch. In production the SPA and API share the same origin (same `127.0.0.1:3003` process); in dev the Vite proxy rewrites all `/api/*` to the backend, so the browser never sends cross-origin requests. CORS middleware presence masks proxy misconfigurations and was removed per PLAT-08 as dead code.

2. **NoStoreApiMiddleware registered via `add_middleware`** — not as a route dependency or decorator. `add_middleware` makes it the outermost wrapper, ensuring it intercepts 404 responses, error handlers, and `EventSourceResponse` from the SSE route — all of which would bypass route-level dependencies.

3. **`AbortError` is treated as a silent rejection** — `ctl.abort()` causes all four `fetch` calls to reject with `AbortError`, which becomes a `rejected` entry in `allSettled`. Because state setters are only called on `fulfilled` entries, prior state persists across the abort — same behavior as a transient network error, which is the correct semantics for a cancelled poll tick.

## Deviations from Plan

None — plan executed exactly as written.

## Known Stubs

None — all data flows are wired end-to-end.

## Threat Flags

No new security-relevant surface introduced beyond what the plan's threat model covers (T-04-03-01 through T-04-03-05 are all mitigated by the implemented changes).

## Issues Encountered

None.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness

Phase 4 all three plans complete. Phase 5 (Annotator Registry + Tests) can now begin.

- SSE endpoint is live at `/api/uploads/{id}/events` — `useUploadProgress` hook will now connect successfully at runtime
- Cache hygiene complete: `/api/*` → `no-store`; `index.html` → `no-store must-revalidate`; `assets/*` → `immutable`
- CORS removed; no lingering dead code
- Polling resilience: transient endpoint failures no longer wipe UI state
- `npx tsc --noEmit` exits 0; `npx vite build` exits 0 (1585 modules, 185 KB JS gzipped to 58 KB)

---
*Phase: 04-real-time-ux*
*Completed: 2026-04-24*
