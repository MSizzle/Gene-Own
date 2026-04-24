---
phase: 04-real-time-ux
plan: "01"
subsystem: ui
tags: [sse, server-sent-events, anyio, sse-starlette, react, typescript, fastapi, progressbar]

# Dependency graph
requires:
  - phase: 02-background-job-primitive
    provides: anyio TaskGroup in job_lifespan, ingest worker via anyio.to_thread.run_sync
provides:
  - SSE broadcaster (app/api/events.py): publish(), set_portal(), stream_events() endpoint
  - anyio BlockingPortal bridge in job_lifespan for thread-safe publish from ingest worker
  - useUploadProgress React hook with monotonic processed clamp and terminal-close
  - UploadEvent and UploadProgress TypeScript types; UploadStatus.status widened to include "corrupted"
  - StatsStrip progress bar driven by SSE, with ARIA accessibility attributes
affects: [04-02, 04-03, 05-annotator-registry, frontend-progress-ux]

# Tech tracking
tech-stack:
  added: [sse-starlette>=2,<4 (3.3.4 installed on Python 3.14)]
  patterns:
    - "BlockingPortal wraps TaskGroup in job_lifespan so ingest threads can bridge into event loop"
    - "Per-upload MemoryObjectStream with buffer=100; WouldBlock silently dropped (monotonic snapshots supersede)"
    - "SSE named events (snapshot/progress) require addEventListener not onmessage in browser"
    - "Math.max clamp on processed field enforces monotonicity across reconnects"
    - "es.close() on terminal status prevents browser reconnect storm"

key-files:
  created:
    - app/api/events.py
    - app/web/src/hooks/useUploadProgress.ts
  modified:
    - app/core/jobs.py
    - app/web/src/types/api.ts
    - app/web/src/main.tsx
    - requirements.txt

key-decisions:
  - "sse-starlette 3.3.4 (3.x series) used instead of 2.x — no cp314 wheel exists for 2.x; pin widened to >=2,<4"
  - "Named SSE events (snapshot/progress) require addEventListener not onmessage — plan spec used onmessage which would silently miss all events; corrected in hook"
  - "BlockingPortal opened outside TaskGroup so portal outlives ingest threads winding down at shutdown"
  - "events.set_portal(None) after portal context exit ensures publish() is a safe no-op post-shutdown"

patterns-established:
  - "SSE broadcaster pattern: _subscribers dict keyed by upload_id, fanout via anyio MemoryObjectStream"
  - "Thread-safe publish via portal.start_task_soon(_dispatch, ...) — no asyncio.run_coroutine_threadsafe"
  - "Snapshot-first SSE guarantees client resolves state in one RTT on connect or reconnect"

requirements-completed: [UI-05]

# Metrics
duration: 20min
completed: 2026-04-24
---

# Phase 4 Plan 01: SSE Pipeline (Broadcaster + Hook + Types) Summary

**End-to-end SSE ingest-progress pipeline: anyio BlockingPortal bridge in job_lifespan, sse-starlette endpoint with snapshot-first delivery, and useUploadProgress React hook with monotonic processed clamp wired into StatsStrip**

## Performance

- **Duration:** ~20 min
- **Started:** 2026-04-24T13:24:00Z
- **Completed:** 2026-04-24T13:44:54Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments

- `app/api/events.py`: in-process SSE broadcaster with thread-safe `publish()` via BlockingPortal, snapshot-first `stream_events()` endpoint, WouldBlock-silent fanout, terminal-status generator close
- `app/core/jobs.py`: `job_lifespan` extended to wrap `anyio.from_thread.BlockingPortal()` outside the TaskGroup; `events.set_portal()` called on enter and cleared on exit
- `app/web/src/hooks/useUploadProgress.ts`: React hook with named event listeners, Math.max monotonicity clamp, EventSource.close() on terminal status
- TypeScript types: `UploadStatus.status` widened to include `"corrupted"`; `UploadEvent` and `UploadProgress` types added
- `StatsStrip`: SSE-driven progress bar with `role="progressbar"` + full ARIA attributes; `selectedUpload` threaded through `Overview` → `StatsStrip`

## Task Commits

1. **Task 1: Backend — events.py broadcaster + SSE endpoint + jobs.py portal bridge + requirements.txt** - `541c77a` (feat)
2. **Task 2: Frontend — TS types, useUploadProgress hook, StatsStrip SSE consumption** - `8650f04` (feat)

**Plan metadata:** (committed below)

## Files Created/Modified

- `app/api/events.py` — SSE broadcaster: `publish()`, `set_portal()`, `stream_events()` endpoint, `_TERMINAL_STATUSES`, per-upload MemoryObjectStream subscribers
- `app/core/jobs.py` — `job_lifespan` extended with `BlockingPortal` wrapping TaskGroup; `events.set_portal()` bridge
- `app/web/src/hooks/useUploadProgress.ts` — React hook: EventSource, named event listeners, Math.max clamp, terminal close
- `app/web/src/types/api.ts` — `UploadStatus.status` widened; `UploadEvent` and `UploadProgress` types added
- `app/web/src/main.tsx` — `useUploadProgress` import; `StatsStrip` updated with SSE hook + ARIA progress bar; `selectedUpload` prop threaded through `Overview`
- `requirements.txt` — `sse-starlette>=2,<4` added

## Decisions Made

1. **sse-starlette version pin widened to `>=2,<4`** — The plan specified `>=2,<3` but no cp314 wheel exists for sse-starlette 2.x; pip installed 3.3.4. The library API is identical; pin widened to `>=2,<4` to reflect reality and avoid a broken install on Python 3.14.

2. **Named SSE event listeners instead of `onmessage`** — The plan's hook spec used `es.onmessage` but the backend sends named events (`event: snapshot`, `event: progress`). The browser `onmessage` handler only fires for the default unnamed event type. Using `addEventListener("snapshot", ...)` and `addEventListener("progress", ...)` is required for correctness.

3. **`events.set_portal(None)` on shutdown** — Added explicit `set_portal(None)` after the BlockingPortal context exits to ensure `publish()` becomes a safe no-op during server shutdown when ingest threads may still be winding down.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed onmessage → addEventListener for named SSE events**
- **Found during:** Task 2 (useUploadProgress hook implementation)
- **Issue:** Plan spec used `es.onmessage` but backend emits named events (`snapshot`, `progress`). Browser `onmessage` only fires for unnamed default events; named events require `addEventListener("snapshot", ...)`.
- **Fix:** Replaced `onmessage` with two `addEventListener` calls for `"snapshot"` and `"progress"` events. Shared `handleEvent` handler used for both.
- **Files modified:** `app/web/src/hooks/useUploadProgress.ts`
- **Verification:** tsc --noEmit passes; vite build exits 0
- **Committed in:** `8650f04` (Task 2 commit)

**2. [Rule 3 - Blocking] sse-starlette pin widened from `>=2,<3` to `>=2,<4`**
- **Found during:** Task 1 (pip install)
- **Issue:** No cp314 wheel for sse-starlette 2.x; pip installed 3.3.4. The `>=2,<3` pin would cause fresh installs on Python 3.14 to fail.
- **Fix:** Widened pin to `>=2,<4` in requirements.txt; 3.3.4 API is compatible.
- **Files modified:** `requirements.txt`
- **Verification:** `from sse_starlette.sse import EventSourceResponse` imports cleanly
- **Committed in:** `541c77a` (Task 1 commit)

---

**Total deviations:** 2 auto-fixed (1 bug, 1 blocking)
**Impact on plan:** Both fixes essential for correctness. No scope creep. SSE event listener fix would have caused silent no-ops in the browser; pin fix prevents broken pip installs on Python 3.14.

## Issues Encountered

None beyond the two auto-fixed deviations above.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- SSE pipeline is complete and wired end-to-end. Plan 04-02 (density cache + polling hardening) and 04-03 (main.py router registration, CORS removal, SpaStaticFiles, refresh rewrite) can proceed.
- Plan 04-03 must register `events.router` in `main.py` for the endpoint to be reachable at runtime.
- `useUploadProgress` hook is ready; StatsStrip will show live progress once 04-03 wires the router.

---
*Phase: 04-real-time-ux*
*Completed: 2026-04-24*
