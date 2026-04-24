---
phase: 02-background-job-primitive
plan: 01
subsystem: Job Manager
tags: [ingest, anyio, lifespan, background-jobs, ttl-sweep]
dependency_graph:
  requires:
    - "Phase 1: process_vcf_file with long-lived duckdb.connect + update_upload_status out-of-txn (D-06)"
    - "Phase 1: copy_with_size_cap memory-safe streaming (INGEST-01)"
    - "Phase 1: DatabaseVersionError refuse-to-start lifespan (D-02)"
  provides:
    - "app/core/jobs.py::job_lifespan (async context manager, lifespan-owned TaskGroup)"
    - "app/core/jobs.py::submit_ingest_job(upload_id, path) -> None"
    - "app/core/jobs.py::sweep_stale_upload_files(ttl_hours=None) -> int"
    - "app/core/jobs.py::_task_group (module-level anyio.abc.TaskGroup | None)"
    - "app/core/config.py::UPLOAD_RETENTION_HOURS + _env_float helper"
  affects:
    - "app/api/routes.py::upload_vcf (now async def, uses submit_ingest_job)"
    - "main.py::lifespan (now calls sweep + enters job_lifespan around yield)"
tech_stack:
  added:
    - "anyio.create_task_group / anyio.to_thread.run_sync (already a transitive dep, now a direct import in jobs.py and routes.py)"
  patterns:
    - "Lifespan-owned private module singleton for the TaskGroup (D-01)"
    - "Sync submit function scheduling async work via tg.start_soon (D-10)"
    - "Async endpoint offloading blocking I/O via anyio.to_thread.run_sync"
    - "Startup-only TTL sweep with count-only summary log"
key_files:
  created:
    - "app/core/jobs.py (80 lines)"
    - ".planning/phases/02-background-job-primitive/02-01-SUMMARY.md (this file)"
  modified:
    - "app/core/config.py (+23 lines: _env_float + UPLOAD_RETENTION_HOURS)"
    - "main.py (+3 lines: job_lifespan import + sweep call + async with)"
    - "app/api/routes.py (+/-: anyio import, upload_vcf async, copy_with_size_cap via run_sync, swap BackgroundTasks for submit_ingest_job)"
decisions:
  - "D-07 raw-file delete on completed — implemented in _run_ingest success branch with missing_ok=True."
  - "D-08 TTL sweep of failed leftovers — implemented as startup-only sweep_stale_upload_files(); invalid HELIXARCHIVE_UPLOAD_RETENTION_HOURS falls back to 24.0 with a warning log (not a RuntimeError like _env_int, per CONTEXT.md D-08)."
  - "Pitfall 10 _safe_relative duplicated verbatim into jobs.py rather than imported from vcf_parser (Truth Layer must not depend on Job Manager). Phase 6 PLAT-10 will unify."
  - "RULE 1 AUTO-FIX: upload_vcf converted from sync def to async def to put submit_ingest_job on the event loop (anyio's start_soon raises RuntimeError in a worker thread — research gap, see Deviations)."
metrics:
  duration_seconds: 387
  duration_readable: "6m 27s"
  tasks_completed: 3
  auto_fixes: 1
  files_touched: 4
  completed_at: "2026-04-24T03:53:08Z"
---

# Phase 02 Plan 01: Job Manager Skeleton + Route Swap Summary

**One-liner:** Introduced a lifespan-owned `anyio.create_task_group()` Job Manager (`app/core/jobs.py`) that replaces FastAPI `BackgroundTasks`, offloads DuckDB ingest to a worker thread via `anyio.to_thread.run_sync`, deletes the raw upload on `completed`, and runs a startup TTL sweep for `failed` leftovers.

## What Shipped

### `app/core/jobs.py` (new, 80 LoC)

- **`_task_group: anyio.abc.TaskGroup | None`** — private module singleton holding the lifespan-captured task group.
- **`job_lifespan(app)`** — async context manager that enters `anyio.create_task_group()`, assigns `_task_group`, yields, and resets `_task_group = None` in a `finally` (important for hot-reload and multi-cycle test scenarios).
- **`submit_ingest_job(upload_id, path) -> None`** — sync `def` that calls `_task_group.start_soon(_run_ingest, upload_id, path)` and logs a single info line. Asserts the task group is set up.
- **`_run_ingest(upload_id, path)`** — async helper spawned by `start_soon`. `await`s `anyio.to_thread.run_sync(process_vcf_file, upload_id, path)`, catches `BaseException` (not `Exception` — per RESEARCH §Scenario 3a, to prevent anyio cancellation propagation inconsistency), logs via `logger.exception`, and on success unlinks the raw file (with `missing_ok=True` + `OSError` guard — a failed unlink logs but does not crash because DuckDB is authoritative).
- **`sweep_stale_upload_files(ttl_hours=None) -> int`** — startup-only TTL purge. Iterates `UPLOAD_DIR.glob("*")`, filters with `path.is_file()` (to avoid eating directories), compares `st_mtime` against `time.time() - ttl_hours*3600`, and `unlink`s with `missing_ok=True`. Returns the delete count for Phase 5 test introspection; emits a count-only summary log when `deleted > 0`.
- **`_safe_relative(p)`** — verbatim duplicate of `vcf_parser.py:48-52` (Pitfall 10: importing across the Truth / Job Manager boundary would create backward coupling; Phase 6 PLAT-10 will unify into a shared `paths.py`).

### `app/core/config.py`

- **`_env_float(name, default) -> float`** — sibling to `_env_int` but **falls back to the default on `ValueError`** instead of raising. Deliberate: an invalid `HELIXARCHIVE_UPLOAD_RETENTION_HOURS` must not block server startup (D-08). Emits `logger.warning` on the fallback path. Uses a lazy `import logging` inside the `except` block (pattern borrowed from `app/core/ai.py:29-31`) so the happy path carries no extra imports.
- **`UPLOAD_RETENTION_HOURS: float = _env_float("HELIXARCHIVE_UPLOAD_RETENTION_HOURS", 24.0)`** — module-level constant, placed after `MAX_UPLOAD_BYTES` and before `RESEARCH_DISCLAIMER` per plan layout.

### `main.py`

- New import: `from app.core.jobs import job_lifespan, sweep_stale_upload_files`.
- Lifespan extended in strict order per D-04: `initialize_database()` → `sweep_stale_upload_files()` → `async with job_lifespan(app): yield`.
- The existing `DatabaseVersionError` `print(str(exc), file=sys.stderr)` branch (Phase 1 D-02, the single documented exception to the no-print rule) is preserved byte-for-byte.
- No `try/except` wrap around the new sweep call — exceptions propagate and uvicorn refuses to start (D-04).
- `reconcile_orphaned_uploads()` and `verify_completed_uploads()` intentionally NOT inserted — those are Plan 02-02's slot, between `initialize_database()` and `sweep_stale_upload_files()`.

### `app/api/routes.py`

- `from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile` → `from fastapi import APIRouter, File, HTTPException, UploadFile` (BackgroundTasks dropped).
- `from app.core.vcf_parser import process_vcf_file` removed (parser is no longer called directly from routes — it runs indirectly inside the Job Manager's worker thread).
- Added `from app.core.jobs import submit_ingest_job` and `import anyio` (for the new `to_thread.run_sync` call on the upload copy).
- `upload_vcf`:
  - Dropped `background_tasks: BackgroundTasks` parameter.
  - Converted to **`async def`** (rather than sync `def`) per the Rule 1 auto-fix documented below.
  - `copy_with_size_cap(...)` now called through `await anyio.to_thread.run_sync(copy_with_size_cap, file.file, destination, MAX_UPLOAD_BYTES)` so the blocking disk write doesn't stall the event loop during multi-GB uploads.
  - Replaces `background_tasks.add_task(process_vcf_file, upload_id, destination)` with `submit_ingest_job(upload_id, destination)`.
  - Size cap checks, UUID + `safe_name` computation, `UPLOAD_DIR / f"{upload_id}_{safe_name}"` destination convention (D-09 invariant), `create_upload`, and the queued-status return dict are all unchanged.
- All other handlers (`health`, `uploads`, `upload_status`, `variants`, `density`, `explain`, `diagnostics`) are byte-identical.

## What Did NOT Ship (Plan 02-02 Scope)

- `reconcile_orphaned_uploads()` — marks stale `queued` / `processing` rows as `failed` on startup. Plan 02-02 closes PLAT-03.
- `verify_completed_uploads()` — detects zero-variant `completed` rows (process crashed post-COMMIT but pre-status-update) and demotes them. Plan 02-02 closes PLAT-04.
- Wiring those two into the `main.py` lifespan between `initialize_database()` and `sweep_stale_upload_files()`.
- Importing `get_connection` from `app.core.database` into `jobs.py` — deliberately omitted; will be added when the reconcile / verify functions land.
- SSE progress broadcaster (deferred to Phase 4 per D-11).
- Formal pytest coverage (deferred to Phase 5).

## Deviations from Plan

### Rule 1 Auto-Fix — Bug

**`upload_vcf` converted from sync `def` to `async def` to make `submit_ingest_job` safe to call from a request handler.**

- **Found during:** End-to-end smoke test after Task 3 commit.
- **Root cause:** FastAPI runs sync `def` endpoints via `run_in_threadpool` → `anyio.to_thread.run_sync`, which executes the handler on a **worker thread**, not the event loop thread. `anyio`'s asyncio backend implementation of `TaskGroup.start_soon` (`_backends/_asyncio.py:891`) calls `asyncio.get_running_loop()`, which raises `RuntimeError: no running event loop` from any thread that is not running an event loop. Result: first POST to `/api/uploads` returned `500 Internal Server Error` with the RuntimeError traceback (captured in full in the reproducer stderr before the fix).
- **Research gap documented:** `02-RESEARCH.md` §Library API Confirmation (line 156) asserted `submit_ingest_job` was "callable from a sync FastAPI route handler", but the empirical test backing that claim (lines 160, 327) was a standalone anyio script — it did NOT exercise the FastAPI threadpool path. The claim is correct for a purely sync script; it is wrong for FastAPI's default sync-handler execution model. Future phases (and future `anyio` research) should double-check any "callable from sync handler" claim with an actual `run_in_threadpool` trip.
- **Fix:**
  - `upload_vcf` is now `async def` (puts the function body on the event loop thread where `start_soon` is valid).
  - The blocking `copy_with_size_cap(file.file, destination, MAX_UPLOAD_BYTES)` is wrapped in `await anyio.to_thread.run_sync(copy_with_size_cap, file.file, destination, MAX_UPLOAD_BYTES)` so the event loop is not blocked during the upload write.
  - `import anyio` added at the top of `routes.py`.
  - INGEST-01's memory-safe streaming is preserved — same `copy_with_size_cap` implementation, same bounded buffer, just invoked from a worker thread via `run_sync` rather than from a sync handler that was already in a worker thread.
- **Files modified:** `app/api/routes.py` (changes already listed in What Shipped).
- **Commit:** `6a6ba56` (`fix(02-01): make upload_vcf async so submit_ingest_job runs on event loop`).
- **Verification:** re-ran the full end-to-end smoke test — upload succeeded, status transitioned to `completed` within 1 s, raw file deleted per D-07, `/api/variants` returned the 3 parsed variants from `examples/sample.vcf`.

### Minor Plan Text Discrepancy (Not a Deviation)

- The plan's `<verification>` grep invariant "submit_ingest_job in jobs.py (should be 1)" actually finds 2 matches in the shipped file: one at the `def` line, one inside the assertion message `"submit_ingest_job called outside lifespan"`. The `<action>` block (source of truth) mandates exactly that assert string, so the grep expected value in the verification section was a minor miscount. Shipped file matches the `<action>` spec exactly; the assert message is an intentional developer self-reference for debugging.

## Verification Results

### Import smoke test

```text
$ .venv/bin/python3 -c "from main import app; print('main imports OK')"
main imports OK

$ .venv/bin/python3 -c "from app.core.jobs import job_lifespan, submit_ingest_job, _run_ingest, sweep_stale_upload_files, _task_group, _safe_relative; assert _task_group is None; print('jobs.py imports OK')"
jobs.py imports OK

$ .venv/bin/python3 -c "from app.core.config import UPLOAD_RETENTION_HOURS; assert UPLOAD_RETENTION_HOURS == 24.0; print('config OK')"
config OK
```

### Grep invariants

```text
grep -c "BackgroundTasks" app/api/routes.py       -> 0    (fully purged, Pitfall 12 discharged)
grep -c "background_tasks" app/api/routes.py      -> 0    (no leftover parameter references)
grep -c "process_vcf_file" app/api/routes.py      -> 0    (parser is indirect via jobs.py)
grep -c "submit_ingest_job" app/api/routes.py     -> 2    (import + call, as planned)
grep -c "submit_ingest_job" app/core/jobs.py      -> 2    (def + assert message — see Minor Plan Text Discrepancy above)
grep -c "start_soon" app/core/jobs.py             -> 1    (single call site in submit_ingest_job)
grep -c "to_thread.run_sync" app/core/jobs.py     -> 1    (single call site in _run_ingest)
grep -q "except BaseException" app/core/jobs.py   -> match (Scenario 3a)
grep -q "missing_ok=True" app/core/jobs.py        -> match (D-07 and D-08 unlinks)
grep -q "await.*start_soon" app/core/jobs.py      -> no match (Pitfall 1 discharged)
grep -q "from app.core.ai" app/core/jobs.py       -> no match (Truth/Explanation boundary preserved)
grep -q "from app.core.database" app/core/jobs.py -> no match (Plan 02-02 will add it)
grep -q "^import httpx\|^import requests\|^import urllib" app/core/jobs.py -> no match (no-egress rule)
grep -c "def _safe_relative" app/core/jobs.py     -> 1    (duplicated, not imported — Pitfall 10)
```

### End-to-end smoke test

```text
$ .venv/bin/python3 main.py &
INFO:     Started server process
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:3003

$ curl -F "file=@examples/sample.vcf" http://127.0.0.1:3003/api/uploads
{"upload_id":"d9466a2b-d705-4ac6-ab94-88d0b2693c74","filename":"sample.vcf","status":"queued"}

# Status polled every 1s:
t=1s  status=completed

$ ls app/data/uploads/d9466a2b-*
# (no match — raw file deleted per D-07)

$ curl "http://127.0.0.1:3003/api/variants?upload_id=d9466a2b-...&limit=3"
# Returned 3 variants: BRCA1 (HIGH), CFTR (HIGH), GENOWN_TEST (LOW)
```

### _env_float helper

```text
$ .venv/bin/python3 -c "from app.core.config import _env_float; assert _env_float('NONEXISTENT', 7.5) == 7.5; import os; os.environ['BAD'] = 'xyz'; assert _env_float('BAD', 3.0) == 3.0; os.environ['GOOD'] = '0.5'; assert _env_float('GOOD', 99.0) == 0.5; print('OK')"
Environment variable BAD='xyz' is not a valid float; using default 3.0   # warning log on fallback
OK
```

### Sweep on ttl_hours=0

```text
$ .venv/bin/python3 -c "from app.core.jobs import sweep_stale_upload_files; n = sweep_stale_upload_files(0); print(type(n).__name__, n)"
int 1   # (during first run, deleted one stale test-artifact from UPLOAD_DIR)
```

## Known Remaining Gaps (Expected, Deferred to Plan 02-02)

- If the server is `kill -9`'d mid-ingest, the corresponding `uploads` row stays at `processing` forever. Plan 02-02's `reconcile_orphaned_uploads()` (startup hook, runs between `initialize_database` and `sweep_stale_upload_files`) will mark such rows as `failed` with a human-readable `next_steps`. For Plan 02-01 alone, this is the documented residual risk of T-02-04.
- If a process crashes between `con.execute("COMMIT")` (Phase 1 vcf_parser.py:109) and `update_upload_status(upload_id, "completed", ...)` (line 112), a `processing` row could persist alongside already-committed variant rows. Plan 02-02's `verify_completed_uploads()` handles the inverse case (zero-variant `completed` rows); the row-stuck-at-processing-but-variants-present case is resolved by the same reconcile pass.
- Raw files belonging to `failed` uploads persist on disk until either (a) the next startup's TTL sweep fires after the mtime is older than 24 h (`HELIXARCHIVE_UPLOAD_RETENTION_HOURS`), or (b) the operator restarts within the window and the file is older than TTL already. The PATH to a zero-retention sweep is available now by setting the env var to `0` (which deletes everything immediately on next startup).

## Commits (4)

| Task | Type | Hash | Message |
|------|------|------|---------|
| 1 | feat | `c1e1879` | add _env_float helper and UPLOAD_RETENTION_HOURS constant |
| 2 | feat | `c1b9b6a` | add Job Manager skeleton in app/core/jobs.py |
| 3 | feat | `48e4fbc` | wire Job Manager into lifespan and swap BackgroundTasks |
| 3-fix | fix  | `6a6ba56` | make upload_vcf async so submit_ingest_job runs on event loop |

## Self-Check: PASSED

- `app/core/jobs.py` — FOUND (80 LoC)
- `app/core/config.py` has `UPLOAD_RETENTION_HOURS` and `_env_float` — FOUND (lines 32, 49)
- `main.py` has `sweep_stale_upload_files()` and `async with job_lifespan(app)` — FOUND (lines 29, 30)
- `app/api/routes.py` has `submit_ingest_job(upload_id, destination)` and no `BackgroundTasks` — FOUND
- Commit `c1e1879` — FOUND in `git log`
- Commit `c1b9b6a` — FOUND in `git log`
- Commit `48e4fbc` — FOUND in `git log`
- Commit `6a6ba56` — FOUND in `git log`
- Import smoke test (`from main import app`) — PASSED
- End-to-end upload → completed → variants queryable — PASSED
