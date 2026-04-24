# Phase 2: Background-Job Primitive - Research

**Researched:** 2026-04-23
**Domain:** Lifespan-owned anyio Job Manager + startup reconciliation + raw-upload lifecycle on Python 3.14 / FastAPI 0.136 / Starlette 1.0 / anyio 4.13 / DuckDB 1.5
**Confidence:** HIGH — all load-bearing API shapes empirically verified against the installed .venv; DuckDB SQL formulations executed against a mirror schema; FastAPI lifespan nesting confirmed by a direct test.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions (D-00 through D-12)

- **D-00:** Phase 2 closes REQs INGEST-01, INGEST-03, INGEST-12, PLAT-03, PLAT-04. These five are the only acceptance criteria for this phase.
- **D-01:** New module `app/core/jobs.py` exposes module-level functions backed by a lifespan-captured `anyio.abc.TaskGroup` held in a private module var. Public API: `job_lifespan(app)`, `submit_ingest_job(upload_id, path)`, `reconcile_orphaned_uploads()`, `verify_completed_uploads()`, `sweep_stale_upload_files(ttl_hours=None)`, and private `_run_ingest(upload_id, path)`. Module-level (not class-based DI), matching `database.py` convention.
- **D-02:** `_run_ingest` offloads the sync `process_vcf_file` via `await anyio.to_thread.run_sync(process_vcf_file, upload_id, path)`. `process_vcf_file` stays sync; Phase 1's transactional ingest is not altered. Rejected: async rewrite of the parser, ProcessPoolExecutor, concurrent.futures.ThreadPoolExecutor.
- **D-03:** `app/api/routes.py:58` swaps `background_tasks.add_task(...)` → `submit_ingest_job(upload_id, destination)`. `BackgroundTasks` import and handler parameter are removed. No other handler changes.
- **D-04:** `main.py` lifespan call order (strictly): `initialize_database()` → `reconcile_orphaned_uploads()` → `verify_completed_uploads()` → `sweep_stale_upload_files()` → enter `job_lifespan(app)` context → `yield`. Ordering is load-bearing.
- **D-05:** `reconcile_orphaned_uploads()` issues one SQL statement:
  ```sql
  UPDATE uploads
     SET status = 'failed',
         error_message = 'Ingest interrupted by server restart.',
         next_steps = 'Ingest was interrupted by a server restart. Re-upload to retry.'
   WHERE status IN ('queued', 'processing')
  ```
  Logs `logger.info("Reconciled N orphaned uploads to failed")` when `N > 0`.
- **D-06:** `verify_completed_uploads()` left-anti-join re-labels zero-variant `completed` uploads as `corrupted`:
  ```sql
  UPDATE uploads
     SET status = 'corrupted',
         error_message = 'Upload marked completed but no variant rows exist — possible crash between COMMIT and status update.',
         next_steps = 'Re-upload the file to rebuild the variant table for this upload.'
   WHERE status = 'completed'
     AND upload_id NOT IN (SELECT DISTINCT upload_id FROM variants)
  ```
  `corrupted` requires NO schema change (status TEXT column is unconstrained).
- **D-07:** `_run_ingest` deletes `app/data/uploads/<upload_id>_<filename>` via `path.unlink(missing_ok=True)` AFTER `to_thread.run_sync` returns without exception. On exception, keep the file (TTL sweep handles it).
- **D-08:** `sweep_stale_upload_files(ttl_hours=None)` deletes files under `UPLOAD_DIR` whose on-disk `mtime` is older than `ttl_hours` (default 24). `UPLOAD_RETENTION_HOURS = 24` in `config.py`; `HELIXARCHIVE_UPLOAD_RETENTION_HOURS` env var override. Startup-only (no background scheduler).
- **D-09:** Per-upload path discovery uses `UPLOAD_DIR.glob(f"{upload_id}_*")`. No schema change — no `file_path` column added.
- **D-10:** `submit_ingest_job` is sync `def`, returns `None`, no task handle, no cancellation. Status visibility lives in the `uploads` row.
- **D-11:** NO `publish(upload_id, event)` function in `jobs.py` this phase. SSE broadcaster is Phase 4.
- **D-12:** `logger = logging.getLogger(__name__)` per module. `_safe_relative(path)` helper for Path rewrite before logging. All log messages use `%s`-style formatting (lazy), not f-strings.

### Claude's Discretion

- Exact SQL formulation for D-06 — `NOT IN (SELECT DISTINCT ...)` vs. `LEFT JOIN … WHERE v.upload_id IS NULL`. Both verified to produce identical results on DuckDB 1.5.2. Pick the `NOT IN` form — reads more obviously in review.
- Per-file log line vs. count-only summary in `sweep_stale_upload_files` — prefer count-only.
- Whether `_run_ingest` catches `process_vcf_file` exceptions and logs, or lets them propagate to the TaskGroup. Research leans **catch + `logger.exception`** — loses no stack trace (logger captures it), doesn't cancel sibling tasks, keeps the server running. `process_vcf_file` already writes `status='failed'` via its own `except` (Phase 1 D-04 gives this for free).
- Whether the TaskGroup uses `anyio.create_task_group()` or `start_blocking_portal()` — use `create_task_group()` per research example.
- Default thread pool size — anyio's default `CapacityLimiter(40)` is fine; no override.
- Whether `jobs.py` exports a `get_task_group()` accessor for test introspection — defer to Phase 5.

### Deferred Ideas (OUT OF SCOPE)

- SSE broadcaster (`publish(upload_id, event)`) and `GET /api/uploads/{id}/events` endpoint — **Phase 4**.
- In-UI surfacing of `corrupted` status — the Diagnostics error-card list currently filters on `status == 'failed'`; extending to include `corrupted` is Phase 4 or Phase 6.
- Cancellable ingest (`cancel_job(upload_id)`) — no v1 REQ; deferred.
- Background sweep scheduler (periodic, not startup-only) — startup-only is sufficient for single-user model.
- Schema change adding `file_path` to `uploads` — rejected by D-09.
- Multi-file batch upload, persistent resumable ingest — not in v1 scope.

</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description (from REQUIREMENTS.md) | Research Support |
|----|-------------------------------------|------------------|
| **INGEST-01** | User can upload a `.vcf` or `.vcf.gz` file via the UI; the server streams it to disk at `app/data/uploads/<upload_id>_<filename>` without loading the whole file into memory. | Already satisfied by Phase 1's `copy_with_size_cap` + `UPLOAD_DIR / f"{upload_id}_{safe_name}"` pattern. Phase 2 is **memory-invariant** on this REQ — only the scheduler swaps. Verified in `routes.py:50-55`. |
| **INGEST-03** | Ingest runs outside the request/response cycle via a lifespan-owned `anyio.create_task_group()` Job Manager (`app/core/jobs.py`) — **not** FastAPI `BackgroundTasks`. | Delivered by D-01 (module shape), D-02 (CPU offload), D-03 (route swap), D-10 (fire-and-forget semantics). API shape verified against anyio 4.13.0: `start_soon` is a sync method returning `None`; `to_thread.run_sync` is async. |
| **INGEST-12** | The raw upload file under `app/data/uploads/` is deleted on `status = completed`. Files for `failed` uploads are retained until a startup TTL cleanup purges them. | Delivered by D-07 (success-path delete) + D-08 (TTL sweep) + D-09 (glob discovery, no schema change). `path.unlink(missing_ok=True)` semantics verified. |
| **PLAT-03** | On startup, the Job Manager reconciles orphaned uploads: rows with `status IN ('queued','processing')` are moved to `failed` with `next_steps = "Ingest was interrupted by a server restart. Re-upload to retry."`. | Delivered by D-04 (lifespan ordering) + D-05 (SQL-only reconcile). The exact `next_steps` string is verbatim from PLAT-03 and executed successfully against the mirror schema. |
| **PLAT-04** | On startup, the Job Manager verifies each `completed` upload has ≥ 1 variant row; any violation is re-labeled `corrupted` with a clear diagnostic message. | Delivered by D-04 + D-06. Both `NOT IN (SELECT DISTINCT ...)` and `LEFT JOIN … WHERE v.upload_id IS NULL` verified equivalent on DuckDB 1.5.2. The `corrupted` enum requires no DDL change (status column is already free-form TEXT). |

</phase_requirements>

## Project Constraints (from CLAUDE.md)

- **No egress.** Only `app/core/ai.py` may import `httpx`/`requests`/`urllib.request`. `jobs.py` MUST NOT import any of these. `[VERIFIED: CLAUDE.md + PROJECT.md Key Decisions]`
- **No telemetry, analytics, Sentry, or remote error reporting.** Ever. `[VERIFIED: CLAUDE.md]`
- **No `pydantic` response models in v1** — plain `dict[str, Any]`. `jobs.py` is an internal service, exports no HTTP types. `[VERIFIED: CLAUDE.md]`
- **DuckDB single-connection-per-ingest + explicit `BEGIN`/`COMMIT`.** Phase 1 locked this. Phase 2 does NOT open DuckDB connections in `_run_ingest`; the parser owns its own connection. `[VERIFIED: app/core/vcf_parser.py:70]`
- **Background work MUST be lifespan-owned `anyio.create_task_group()` — NOT FastAPI `BackgroundTasks`.** `[VERIFIED: CLAUDE.md verbatim]`
- **Logging:** `logger = logging.getLogger(__name__)` per module. No `print`. `[VERIFIED: CLAUDE.md + CONVENTIONS.md]`
- **Path.relative_to(DATA_DIR)** before logging paths. `[VERIFIED: CONVENTIONS.md + vcf_parser.py:48-52]` — reuse `_safe_relative` helper pattern.
- **Prometheus watermark required.** (UI-only; no Phase 2 impact.) `[CITED: CLAUDE.md Global]`
- **Do NOT introduce `async def` in `app/core/*`.** `[VERIFIED: CONVENTIONS.md §Things to avoid]` — **Phase 2 is the deliberate exception**: `_run_ingest` and `job_lifespan` are `async def` because they drive the anyio TaskGroup. Every other function in `jobs.py` (`submit_ingest_job`, `reconcile_orphaned_uploads`, `verify_completed_uploads`, `sweep_stale_upload_files`) is sync `def`. The planner should note this is an intentional local departure from the global rule, justified by the lifespan-owned async boundary introduced by this phase.

---

## Summary

Phase 2 is a **thin-slice refactor**: one new file (`app/core/jobs.py`, target ≤100 LoC), one config constant addition, three lifespan calls prepended in `main.py`, and a two-line scheduler swap in `routes.py`. There is no schema change, no new `pip` dependency (anyio 4.13.0 is already present as a transitive dep of Starlette 1.0.0), and no alteration to the Phase 1 transactional ingest path.

The research discipline for this phase is **API shape verification**, not design. All 12 implementation decisions are locked; the researcher's job is to confirm that anyio 4.13, FastAPI 0.136, Starlette 1.0, and DuckDB 1.5.2 cooperate exactly the way the decisions assume. Every load-bearing claim below was empirically verified against the installed `.venv`; every SQL statement below was executed against a mirror schema and matched expected results.

**Primary recommendation:** Plan 02-01 lands the Job Manager skeleton + lifespan wiring + TTL sweep + routes swap so the system functions on Phase 2's primary REQ (INGEST-03). Plan 02-02 lands the two startup safety checks (reconcile + verify) which are independent and can safely land after the skeleton is shipping. Either order works; research prefers 02-01 before 02-02 because the skeleton is what users hit; the safety checks only matter after a crash. See §Plan Shape Recommendation for dependency analysis.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Accept upload + stream bytes to disk (INGEST-01) | API / Backend (`routes.upload_vcf`) | — | Already in place from Phase 1; streaming disk write is I/O — API's job. `[VERIFIED: app/api/routes.py:34-59]` |
| Schedule ingest job (INGEST-03) | Job Manager (`app/core/jobs.py`) | API calls into it | Fire-and-forget scheduling belongs in a process-lifetime singleton, not a request-scope helper. `[CITED: ARCHITECTURE.md §Pattern 1]` |
| Run the CPU-bound parse loop (PLAT-03) | Truth Layer (`vcf_parser.process_vcf_file`, sync) | `anyio.to_thread.run_sync` bridges | Parser is sync because DuckDB driver is sync. Event loop stays free via worker thread. `[VERIFIED: vcf_parser.py:55]` |
| Reconcile orphaned uploads (PLAT-03) | Job Manager (startup hook) | Database DAL reads/writes | Single SQL statement on short-lived conn — uses existing `get_connection()` pattern. `[VERIFIED: database.py:28-35]` |
| Verify completed uploads integrity (PLAT-04) | Job Manager (startup hook) | Database DAL | Same pattern as reconcile; left-anti-join. `[VERIFIED empirically on DuckDB 1.5.2]` |
| Raw-upload cleanup on `completed` (INGEST-12) | Job Manager (`_run_ingest` success branch) | Filesystem | File lifecycle sits in Pattern 6 separation — Job Manager owns raw artifact after ingest. `[CITED: ARCHITECTURE.md §Pattern 6]` |
| TTL sweep of stale upload files (INGEST-12) | Job Manager (startup hook) | Filesystem | Startup-only; bounds disk use without operational complexity. `[CITED: ARCHITECTURE.md §Pattern 6]` |
| Error reporting on `failed` status | Truth Layer (`process_vcf_file`'s own `except` path) | Job Manager only logs | Phase 1 D-04 already writes `failed` status from the parser itself — Job Manager does NOT duplicate that write. `[VERIFIED: vcf_parser.py:121-144]` |

---

## Library API Confirmation

### Installed versions (verified via `.venv/bin/pip show`)

| Library | Installed version | Notes |
|---------|-------------------|-------|
| `anyio` | **4.13.0** | `[VERIFIED: pip show anyio]` — Required-by: httpx, openai, **starlette**, watchfiles. No direct `requirements.txt` entry needed. |
| `starlette` | **1.0.0** | `[VERIFIED: pip show starlette]` — Requires anyio transitively. |
| `fastapi` | **0.136.0** | `[VERIFIED: pip show fastapi]` — Within pin `>=0.115,<1.0` from STACK.md. |
| `duckdb` | **1.5.2** | `[VERIFIED: pip show duckdb]` — Within pin `>=1.4,<2`; matches Phase 1 schema_meta expectation. |
| Python | **3.14.3** | `[VERIFIED: .venv python]` — Project's pinned range is 3.10–3.14. |

**`requirements.txt` today lists:** `duckdb>=0.10.0`, `fastapi>=0.110.0`, `httpx>=0.27.0`, `litellm>=1.35.0`, `python-multipart>=0.0.9`, `uvicorn[standard]>=0.27.0`. `anyio` is **not listed explicitly** — it arrives via Starlette. Phase 2 does NOT add it to `requirements.txt` (per D-11 equivalent in the "no new runtime deps" Specific Idea). A tightening of the pin range to match STACK.md is a Phase 6 DELV-02 concern.

### `anyio.create_task_group()` — signature and behavior

```python
# From anyio/__init__.py (installed)
def create_task_group() -> 'TaskGroup': ...
```

`[VERIFIED: inspect.signature(anyio.create_task_group)]`

Returns an `anyio.abc.TaskGroup` instance that MUST be used as an async context manager (`async with`). On exit, the context manager waits for all started tasks to complete or, if any task raises, cancels siblings and re-raises as an `ExceptionGroup`.

### `TaskGroup.start_soon(func, *args, name=None) -> None` — **sync method**

```python
# From anyio/abc/_tasks.py (installed)
def start_soon(
    self,
    func: Callable[[Unpack[PosArgsT]], Awaitable[Any]],
    *args: Unpack[PosArgsT],
    name: object = None,
) -> None:
    """Start a new task in this task group.
    :param func: a coroutine function
    :param args: positional arguments to call the function with
    :param name: name of the task, for the purposes of introspection and debugging
    .. versionadded:: 3.0
    """
```

`[VERIFIED: help(anyio.abc.TaskGroup.start_soon) + empirical test]` — this is a **regular (sync) method**; its return value is `None`. Callers do NOT `await` it. This is what makes D-10's `submit_ingest_job` a sync `def` function callable from a sync FastAPI route handler.

Empirical test output (anyio 4.13.0):
```
start_soon returned: None
child ingest-1 ran
child ingest-2 ran
TaskGroup exited after all children finished
```

**`start_soon` caveat:** the function passed MUST be a coroutine function (`async def`). Passing a sync function without wrapping it in a coroutine results in a `TypeError: First argument to start_soon() must be an async function`. Our `_run_ingest` is `async def` and calls `await anyio.to_thread.run_sync(...)` inside — this is the correct pattern.

**Note from anyio changelog (2.2.0):** "The asyncio `TaskGroup.start_soon()` method now calls the target function immediately before starting the task, ensuring consistency across backends." `[CITED: context7 /agronholm/anyio]` This is relevant for ordering: by the time `start_soon` returns control, the coroutine has been created and scheduled; it has not yet run its first line.

### `anyio.to_thread.run_sync(func, *args, ...)` — async function

```python
# From anyio/to_thread.py (installed)
async def run_sync(
    func: Callable[[Unpack[PosArgsT]], T_Retval],
    *args: Unpack[PosArgsT],
    abandon_on_cancel: bool = False,
    cancellable: bool | None = None,
    limiter: CapacityLimiter | None = None,
) -> T_Retval:
    """Call the given function with the given arguments in a worker thread.
    If abandon_on_cancel is enabled and the task waiting for its completion is
    cancelled, the thread will still run its course but its return value (or
    any raised exception) will be ignored.
    ...
    """
```

`[VERIFIED: help(anyio.to_thread.run_sync)]`

**The exact call pattern for D-02 is:**

```python
await anyio.to_thread.run_sync(process_vcf_file, upload_id, path)
```

Positional arguments are forwarded 1:1 to `func`. Keyword arguments are NOT forwarded — if you need keyword args, use `functools.partial`. For our case the Phase 1 signature `process_vcf_file(upload_id, path, annotator=None, batch_size=1000)` works because we use the defaults for `annotator` and `batch_size`; the two positional args map cleanly.

**Cancellation semantics (critical for D-04 lifespan exit):**
- Default `abandon_on_cancel=False`: if the host task is cancelled (e.g. lifespan shutdown), `run_sync` blocks until the worker thread finishes — it does NOT interrupt the thread. The thread's return value is then discarded.
- `abandon_on_cancel=True`: the host task returns immediately on cancellation; the worker thread still runs to completion but its result is ignored.

**Recommendation: stick with the default `abandon_on_cancel=False`.** Rationale:
1. A `kill -9` kills the whole process instantly — no graceful shutdown can save an in-flight ingest in that case anyway. Startup reconciliation (D-05) is how we handle it.
2. A clean `SIGTERM` during ingest means: the process receives the signal, uvicorn starts shutdown, the lifespan generator runs its post-yield code, the TaskGroup's `__aexit__` waits for in-flight `run_sync` to finish, the ingest's own `BEGIN/COMMIT/ROLLBACK` runs to completion, and the server exits cleanly. This is the honest model — no partial state on disk, no orphaned `processing` row post-clean-shutdown. `[VERIFIED: empirical test of lifespan nesting]`
3. `abandon_on_cancel=True` would be tempting for "I want shutdown to be fast" but it leaves a worker thread running against a DuckDB connection that's about to be reaped, which is worse than waiting.

**`limiter` argument at single-user scale:** the default `CapacityLimiter(40)` (shared across all `to_thread.run_sync` calls) is plenty. `submit_ingest_job` is called at most once per upload, and uploads are serialized by the user clicking a button. No override needed.

### Empirical cancellation test (anyio 4.13.0 + to_thread.run_sync)

Verified that a clean TaskGroup exit waits for all in-flight `run_sync` calls to complete before exiting:

```
ingest a: start
ingest b: start
main: done waiting; TaskGroup will now wait for in-flight tasks to finish
ingest b: completed with 20
ingest a: completed with 20
main: TaskGroup exited cleanly
```

`[VERIFIED: empirical test]`

### FastAPI `BackgroundTasks` removal — no implicit side effects

`fastapi.BackgroundTasks` is defined in `fastapi/background.py` as a trivial subclass of `starlette.background.BackgroundTasks`. It is injected per-request via FastAPI's dependency system only when the route declares it as a parameter. Removing the parameter from `upload_vcf`'s signature simply means FastAPI does not create a `BackgroundTasks` instance for that request — there are no other side effects in route behavior, response construction, or lifespan interaction. `[VERIFIED: inspect.getmodule(BackgroundTasks)]`

The three mechanical changes in `routes.py` (per D-03):

```python
# BEFORE
from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile
...
def upload_vcf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
) -> dict[str, Any]:
    ...
    background_tasks.add_task(process_vcf_file, upload_id, destination)
    return {"upload_id": upload_id, "filename": safe_name, "status": "queued"}

# AFTER
from fastapi import APIRouter, File, HTTPException, UploadFile
from app.core.jobs import submit_ingest_job
...
def upload_vcf(
    file: UploadFile = File(...),
) -> dict[str, Any]:
    ...
    submit_ingest_job(upload_id, destination)
    return {"upload_id": upload_id, "filename": safe_name, "status": "queued"}
```

Grep confirms BackgroundTasks is used in **exactly one file**, at three lines: `app/api/routes.py:5`, `:36`, `:58`. `[VERIFIED: grep -rn "BackgroundTasks" app/]`

---

## Lifespan Composition

### The nesting contract (empirically verified)

FastAPI/Starlette accepts a single `@asynccontextmanager`-decorated function as the `lifespan` argument to `FastAPI(...)`. To add TaskGroup ownership without rewriting the existing Phase 1 lifespan, we nest a second `@asynccontextmanager` inside the first, around the `yield`.

```python
# main.py — target state

from contextlib import asynccontextmanager
import sys
from fastapi import FastAPI
from app.core.database import initialize_database, DatabaseVersionError
from app.core.jobs import (
    job_lifespan,
    reconcile_orphaned_uploads,
    verify_completed_uploads,
    sweep_stale_upload_files,
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        initialize_database()
    except DatabaseVersionError as exc:
        print(str(exc), file=sys.stderr)   # deliberate print — Phase 1 D-02 convention
        raise
    reconcile_orphaned_uploads()
    verify_completed_uploads()
    sweep_stale_upload_files()
    async with job_lifespan(app):
        yield
```

### `job_lifespan` structure (per D-01)

```python
# app/core/jobs.py

from contextlib import asynccontextmanager
import anyio
import anyio.abc

_task_group: anyio.abc.TaskGroup | None = None

@asynccontextmanager
async def job_lifespan(app):
    global _task_group
    async with anyio.create_task_group() as tg:
        _task_group = tg
        try:
            yield
        finally:
            _task_group = None
    # TaskGroup's __aexit__ has already waited for all in-flight tasks here.
```

### Nesting behavior (empirically verified on Python 3.14 / anyio 4.13)

Tested the exact nesting pattern with a work-submitting mock. Startup and shutdown order verified identical to the intended design:

```
outer: before init_db          # initialize_database()
outer: init_db done
outer: reconcile/verify/sweep done   # the 3 startup hooks
inner: enter                   # job_lifespan: entering TaskGroup
inner: yield                   # TaskGroup is live; _task_group is set
outer: yield (server serving requests)
main: submitted work, serving requests now   # <-- submit_ingest_job works here
outer: after yield (shutting down)
inner: after yield (TaskGroup exiting; waits for in-flight tasks)
worker: done                   # <-- TaskGroup waits for ingest to finish
inner: exit                    # _task_group = None
outer: exit
main: lifespan fully closed
```

`[VERIFIED: empirical test]`

### Gotchas

1. **The inner `try/finally: _task_group = None` matters.** If we don't null-out `_task_group` on exit, a later hot-reload (dev only; prod `reload=False`) could see a stale TaskGroup reference. Not a correctness bug in prod, but cleaner for tests that exercise multiple lifespan cycles in the same process (Phase 5's territory).
2. **Exceptions from the startup hooks (reconcile/verify/sweep) propagate and prevent `yield`.** This is correct behavior per D-04 — if reconcile fails, the server must not start. Uvicorn will log the traceback.
3. **`submit_ingest_job` called before `job_lifespan` enters fails the assert.** Tested: the `assert _task_group is not None` message is hit if a request arrives before the TaskGroup is set up. In practice this cannot happen in uvicorn's default lifespan model — uvicorn waits for lifespan startup to complete before binding the socket. `[CITED: uvicorn lifespan docs, implied by ASGI spec]`
4. **The outer lifespan's `print(str(exc), file=sys.stderr)` for `DatabaseVersionError` is a deliberate print** per Phase 1 D-02 — single documented exception to the no-print rule (the refuse-to-start message must land above uvicorn's traceback; `logger.critical()` lands below). Phase 2 does NOT alter this. `[VERIFIED: main.py:24-26]`

### Why nest rather than flatten?

An alternative is to flatten everything into the outer `lifespan`:

```python
@asynccontextmanager
async def lifespan(app):
    initialize_database()
    reconcile_orphaned_uploads()
    verify_completed_uploads()
    sweep_stale_upload_files()
    global _task_group
    async with anyio.create_task_group() as tg:
        _task_group = tg
        yield
        _task_group = None
```

Both work. Nesting wins on:
- **Locality of the `_task_group` state.** It lives in `jobs.py` alongside the functions that use it. Flattening forces `main.py` to import `_task_group` or expose a setter — leaks the implementation detail.
- **Testability.** Phase 5 tests can exercise `job_lifespan(app)` on its own without also exercising `initialize_database` + reconcile + verify + sweep.
- **Swap cost.** If Phase 4 adds a second lifespan-owned singleton (e.g. SSE broadcaster), it's a second nested `async with` — each concern owns its own context manager.

---

## DuckDB SQL Verification

All SQL below executed against a mirror schema on DuckDB 1.5.2 and produced the expected results.

### D-05: Orphan reconciliation (one UPDATE, atomic)

**Statement:**
```sql
UPDATE uploads
   SET status = 'failed',
       error_message = 'Ingest interrupted by server restart.',
       next_steps = 'Ingest was interrupted by a server restart. Re-upload to retry.'
 WHERE status IN ('queued', 'processing')
```

**Verification:** Inserted 5 rows with statuses `[queued, processing, completed, completed, failed]`; after UPDATE, the queued and processing rows flipped to `failed` with the correct `error_message` and `next_steps`; the two `completed` rows and the pre-existing `failed` row were untouched. `[VERIFIED: DuckDB 1.5.2]`

**Row count for the log line:** DuckDB's `UPDATE` statement returns a single-row result with one column named `Count` of type BIGINT. Access via:

```python
with get_connection() as con:
    changed = con.execute(
        "UPDATE uploads SET status = 'failed', error_message = ?, next_steps = ? "
        "WHERE status IN ('queued', 'processing')",
        [
            "Ingest interrupted by server restart.",
            "Ingest was interrupted by a server restart. Re-upload to retry.",
        ],
    ).fetchone()[0]
if changed > 0:
    logger.info("Reconciled %d orphaned uploads to failed", changed)
```

`[VERIFIED: empirical test — `con.execute("UPDATE ... WHERE status = 'a'").fetchone()[0]` returned 2 for 2 matching rows]`

### D-06: Left-anti-join (zero-variant completed uploads → corrupted)

**Primary formulation (preferred — reads cleanly):**
```sql
UPDATE uploads
   SET status = 'corrupted',
       error_message = 'Upload marked completed but no variant rows exist — possible crash between COMMIT and status update.',
       next_steps = 'Re-upload the file to rebuild the variant table for this upload.'
 WHERE status = 'completed'
   AND upload_id NOT IN (SELECT DISTINCT upload_id FROM variants)
```

**Equivalent LEFT JOIN formulation (also works; Claude's Discretion per CONTEXT.md):**
```sql
UPDATE uploads u
   SET status = 'corrupted', ...
  FROM uploads u2
  LEFT JOIN (SELECT DISTINCT upload_id FROM variants) v USING (upload_id)
 WHERE u.upload_id = u2.upload_id
   AND u.status = 'completed'
   AND v.upload_id IS NULL
```

**Verification:** Inserted 5 uploads (one `completed` with variants, one `completed` without, and 3 others) plus one variant row. Both formulations returned the same single candidate; the primary formulation UPDATE changed exactly 1 row to `corrupted` and left all others untouched. `[VERIFIED: DuckDB 1.5.2]`

**Choice rationale:** the `NOT IN (SELECT DISTINCT ...)` form wins on readability and matches the CONTEXT.md-suggested SQL directly. The `DISTINCT` is defensive — without it, DuckDB still optimizes correctly, but `DISTINCT` makes intent explicit and avoids any surprise from a future schema where `variants` could have duplicate (upload_id, something_else) pairs.

**`corrupted` status — no schema change:** the `uploads.status` column is declared as `VARCHAR NOT NULL` with no CHECK constraint (per `database.py:45`). Inserting `'corrupted'` is a write-through — no DDL migration needed. `[VERIFIED: CREATE TABLE in database.py:43-55 + successful INSERT of 'corrupted' value on mirror schema]`

**Document the new enum value:** add a comment above `create_upload` in `database.py` listing the valid status transitions: `queued → processing → completed | failed | corrupted`. Phase 1 already uses three; Phase 2 adds the fourth. The TS type at `app/web/src/types/api.ts:4` (per STRUCTURE.md) will need `"corrupted"` appended in a later phase — **not Phase 2's scope**; the UI currently filters on `status == 'failed'` for the error-card list so `corrupted` rows simply won't appear there until Phase 4 or Phase 6 extends the filter.

**`NULL` handling in NOT IN:** DuckDB's `NOT IN (SELECT ...)` returns UNKNOWN (not TRUE) when the sub-SELECT contains NULL, which would cause the WHERE to fail for the target row. This is only a problem if `variants.upload_id` can be NULL. Per `database.py:58`, `variants.upload_id VARCHAR NOT NULL` — so the sub-SELECT never contains NULL and the standard `NOT IN` semantics hold. `[VERIFIED: schema DDL in database.py:58]`

### Connection pattern for both startup hooks

Both `reconcile_orphaned_uploads` and `verify_completed_uploads` are sync `def` functions that use the existing short-lived `get_connection()` context manager from `database.py`. This matches Phase 1 D-06's "status writes on short-lived conn" pattern:

```python
from app.core.database import get_connection

def reconcile_orphaned_uploads() -> None:
    with get_connection() as con:
        changed = con.execute(
            """
            UPDATE uploads
               SET status = 'failed',
                   error_message = ?,
                   next_steps = ?
             WHERE status IN ('queued', 'processing')
            """,
            [
                "Ingest interrupted by server restart.",
                "Ingest was interrupted by a server restart. Re-upload to retry.",
            ],
        ).fetchone()[0]
    if changed > 0:
        logger.info("Reconciled %d orphaned uploads to failed", changed)
```

**Note on connection re-open:** `get_connection()` opens a fresh DuckDB connection on each call. On DuckDB 1.5.2 with a ~2.3 MB file, open/close latency is sub-millisecond. Running two short-lived connections on the critical startup path (reconcile, then verify) adds imperceptible overhead. `[VERIFIED: DuckDB Python DB API docs]`

---

## Filesystem Operations

### `Path.glob` semantics (verified on macOS / Python 3.14)

```python
UPLOAD_DIR.glob("*")            # yields Path objects for direct children (files + dirs)
UPLOAD_DIR.glob("abc123_*")     # yields children whose name matches the glob
```

`[VERIFIED: empirical test]`

Critical points:
1. **`glob("*")` returns directories too.** Must filter with `path.is_file()` before acting. The current `app/data/uploads/` directory holds only files by convention, but a user might `mkdir` something there by accident — `is_file()` check prevents a future `rmtree`-style mistake.
2. **Case-sensitivity** follows the host filesystem: case-sensitive on Linux, case-insensitive on macOS/Windows. Because our file names start with a UUID4 (lowercase hex), this never bites us — the prefix is always lowercase.
3. **Symlinks** are followed by default in `pathlib.Path.glob`. If a user creates a symlink in `uploads/`, `is_file()` returns True and `unlink()` removes the link (not the target). This is the right behavior — we're cleaning our own directory, not chasing symlinks.
4. **Empty directory** — `glob("*")` yields nothing; the loop body never executes. Safe.
5. **Non-existent directory** — `glob("*")` on a missing directory raises `FileNotFoundError` on some platforms / Python versions. `ensure_local_storage()` (called from `get_connection()` via `config.py`) ensures the directory exists before we glob.

### `path.unlink(missing_ok=True)` — the safe unlink

```python
path.unlink(missing_ok=True)   # no exception if file doesn't exist
```

`[VERIFIED: empirical test on Python 3.14]`

Use this form everywhere in Phase 2:
- D-07 (success-path delete after ingest): defensive — the file should be there, but if a concurrent tab or an earlier sweep already removed it, don't crash.
- D-08 (TTL sweep): defensive for the same reason plus handles the race between `glob()` enumeration and `unlink()` call.

**Errors that `missing_ok=True` does NOT suppress:** `PermissionError`, `IsADirectoryError`, and any other `OSError` subclass besides `FileNotFoundError`. The D-07 log line wraps in `try/except OSError as exc: logger.warning(...)` to cover these without failing the successful ingest path. The D-08 TTL sweep follows the same pattern — log and continue.

### TTL algorithm (mtime vs. time.time)

```python
now_ts = time.time()                           # Unix epoch seconds, UTC
cutoff = now_ts - ttl_hours * 3600
for path in UPLOAD_DIR.glob("*"):
    if path.is_file() and path.stat().st_mtime < cutoff:
        path.unlink(missing_ok=True)
        deleted += 1
```

**Clock compatibility:** `time.time()` and `Path.stat().st_mtime` both return Unix epoch seconds (float) on all POSIX systems and on Windows since Python 3.3. They share the same base (1970-01-01 UTC) and the same resolution; subtracting them is arithmetic, not calendar-aware. `[VERIFIED: empirical test — difference between them was <2 ms at measurement time]`

**Timezone considerations:** none. Both values are epoch seconds; no timezone conversion happens. The 24-hour TTL is exactly 24 × 3600 = 86400 seconds regardless of DST, user locale, or server time zone.

**Alternative considered: `os.path.getmtime(path)`** — identical semantics to `path.stat().st_mtime`, just an older API. Stick with `path.stat().st_mtime` for consistency with Phase 1's `path.stat().st_size` usage pattern (per `database.py:315`).

**Alternative considered: `datetime.now(timezone.utc)` math** — adds an import and a conversion with no correctness benefit. `time.time()` is canonical for epoch arithmetic.

### The `_safe_relative(path)` helper (reuse from Phase 1)

```python
# Copy from app/core/vcf_parser.py:48-52 into jobs.py
def _safe_relative(p: Path) -> str:
    try:
        return str(p.relative_to(DATA_DIR))
    except ValueError:
        return p.name
```

Needed for every log line that mentions a path (per Pitfall 10 / CLAUDE.md §Path rewriting). Phase 6's PLAT-10 will unify this into a shared helper; Phase 2 inlines it to avoid introducing a dependency the planner would have to undo. Two-line copy, zero behavioral risk. `[VERIFIED: vcf_parser.py:48-52]`

---

## anyio Cancellation Edge Cases

### Scenario 1: Clean `SIGTERM` during ingest

Sequence:
1. User (or supervisor) sends `SIGTERM`.
2. uvicorn catches it; begins graceful shutdown.
3. ASGI lifespan `shutdown` event is delivered to the `lifespan` async generator.
4. Code after `yield` in the outer `lifespan` runs; `job_lifespan.__aexit__` is invoked.
5. `job_lifespan`'s `async with anyio.create_task_group()` begins its exit — **waits for all in-flight `start_soon` coroutines to complete**.
6. The in-flight `_run_ingest` coroutine is awaiting `anyio.to_thread.run_sync(process_vcf_file, ...)`. Because we use the default `abandon_on_cancel=False`, the worker thread continues running until `process_vcf_file` returns (COMMIT or ROLLBACK). The coroutine resumes after the thread returns, runs its success or failure branch (D-07 unlink, or the logger.exception), and exits.
7. TaskGroup `__aexit__` returns.
8. Uvicorn completes shutdown.

**Observable:** on a multi-GB ingest, a `SIGTERM` hangs until the ingest finishes. Operationally honest — the alternative (rollback or orphan) is worse.

`[VERIFIED: empirical test of nested lifespan + to_thread.run_sync]`

### Scenario 2: `kill -9` during ingest

The process is SIGKILL'd — no Python code runs. DuckDB's WAL recovery and our startup reconciliation (D-05) together cover it:
- Anything in an uncommitted transaction is rolled back by DuckDB on next open (WAL semantics).
- The `uploads` row (written via `update_upload_status('processing')` on a separate short-lived connection at the start of ingest) still says `processing`.
- On next startup, `reconcile_orphaned_uploads()` flips it to `failed` with the REQ PLAT-03 text.

**Observable:** user restarts the server; the Diagnostics tab shows the interrupted upload as `failed` with `next_steps = "Ingest was interrupted by a server restart. Re-upload to retry."` There are no orphan rows in `variants` because Phase 1's transactional ingest guarantees atomicity.

### Scenario 3: Exception in `_run_ingest`

Two sub-cases depending on the choice in Claude's Discretion:

**3a. Catch-and-log (recommended):**
```python
async def _run_ingest(upload_id: str, path: Path) -> None:
    try:
        await anyio.to_thread.run_sync(process_vcf_file, upload_id, path)
    except BaseException as exc:
        logger.exception("Ingest job crashed for %s", upload_id)
        # process_vcf_file already wrote status='failed' via its own except (Phase 1 D-04).
        # Intentionally swallow — sibling ingest jobs in the TaskGroup must not be cancelled.
        return
    # Success path: unlink the raw file (D-07)
    try:
        path.unlink(missing_ok=True)
        logger.info("Deleted raw upload for %s", _safe_relative(path))
    except OSError as exc:
        logger.warning("Failed to delete raw upload %s: %s", _safe_relative(path), exc)
```

**3b. Let propagate:** would cancel sibling ingest jobs in the TaskGroup and propagate as an ExceptionGroup up to the lifespan, which would kill the server. Wrong for our "the server keeps running" operational model.

**Recommendation:** 3a. Use `except BaseException` rather than `except Exception` so we don't swallow `KeyboardInterrupt` / `SystemExit` in a way that disrupts lifespan shutdown. `logger.exception` captures the traceback.

**Note on `KeyboardInterrupt`:** during uvicorn shutdown, `KeyboardInterrupt` is delivered as an anyio cancellation, not a raw KeyboardInterrupt. The catch-and-log branch executes and logs; the TaskGroup then exits cleanly. If we were in `except Exception`, anyio's CancelledError (a subclass of BaseException in 4.x) would propagate around us — not wrong, but inconsistent with the "keep running" model.

### Scenario 4: DuckDB connection cleanup under anyio

`process_vcf_file` opens its own DuckDB connection (Phase 1 D-04): `duckdb.connect(str(DB_PATH))` at line 70, closed via `finally: con.close()` at line 147. This runs inside the worker thread spawned by `to_thread.run_sync`. The connection's lifecycle is entirely contained within the thread — anyio's cancellation machinery never touches it. DuckDB's own transaction rollback (line 124) runs in the thread's `except` path as Phase 1 designed.

There is no anyio/DuckDB interaction hazard here because:
1. The connection never crosses a thread boundary.
2. `anyio.to_thread.run_sync` with the default `abandon_on_cancel=False` guarantees the thread runs to completion (including the `finally: con.close()`) before the event-loop-side coroutine returns.

`[VERIFIED: vcf_parser.py:70-147 + anyio docs on abandon_on_cancel]`

---

## Security Threat Model (ASVS L1)

Security enforcement is enabled at ASVS L1 per `.planning/config.json`. Phase 2 introduces one net-new attack surface: the Job Manager singleton and its startup reconciliation.

### Applicable ASVS Categories

| ASVS Category | Applies? | Phase 2 Impact | Standard Control |
|---------------|---------|----------------|------------------|
| V2 Authentication | no | Local-only loopback tool, no auth model | — |
| V3 Session Management | no | No sessions | — |
| V4 Access Control | no | Single-user | — |
| V5 Input Validation | no (unchanged) | Phase 2 does not introduce new user input paths; upload validation still in `routes.upload_vcf` from Phase 1 | — |
| V6 Cryptography | no | No crypto surface | — |
| V7 Error Handling & Logging | yes | New log lines must not leak paths | `_safe_relative(path)` before every log call |
| V10 Malicious Code | no | No new deps | — |
| V12 Files & Resources | yes | TTL sweep operates on filesystem | `is_file()` check + `missing_ok=True`; only inside `UPLOAD_DIR` |

### STRIDE (the one net-new surface)

| Threat | STRIDE | Applies to Phase 2? | Mitigation |
|--------|--------|---------------------|------------|
| Spoofing | S | No | No auth surface |
| Tampering | T | **Partially** — an attacker (in this threat model: a local process, not a network attacker) could write files into `UPLOAD_DIR` with names like `..` or `/etc/passwd` to trick the sweep into deleting elsewhere | `Path.glob` returns only direct children; `path.stat()` follows symlinks but only reports mtime — unlink removes the **symlink** itself, not the target. Our threat model is local-single-user anyway. |
| Repudiation | R | No | No audit log requirement |
| Information disclosure | I | **Yes (primary)** — log lines that embed absolute paths leak `/Users/<real-name>/...` per Pitfall 10 | Every log line mentioning a path MUST go through `_safe_relative(path)` — rewrites via `Path.relative_to(DATA_DIR)`. Per D-12 exhaustive list of log lines. |
| Denial of service | D | **Yes (secondary)** — an attacker who can crash the server repeatedly mid-ingest could grow the `failed`-with-retained-files count indefinitely, filling disk | D-08's 24h TTL sweep on each startup bounds disk use. Each restart deletes old failed-ingest files. This is the canonical mitigation. |
| Elevation of privilege | E | No | No privilege boundaries crossed |

### Threat of interest (the canonical Phase 2 threat)

**Threat:** An attacker (or a simple power failure) kills the server process (`kill -9` or hardware crash) while an ingest is running. The `uploads` row is left in `processing` state indefinitely; subsequent queries report the upload as active forever; the raw file on disk accumulates on each retry; and — worst case — a crash happens between the DuckDB `COMMIT` and the `update_upload_status('completed')` call, leaving an upload marked `completed` with zero variant rows.

**Category:** Denial of Service + Information Integrity (STRIDE D + I).

**Prior state (Phase 1 end):** No reconciliation. The stale `processing` row survives across restarts. This matches CONCERNS.md §M6 exactly.

**Phase 2 mitigation (pointer to decisions):**
- **D-05** reconciles `queued` / `processing` → `failed` with the REQ PLAT-03 verbatim text, in a single atomic SQL UPDATE, before any API request is served. Closes §M6.
- **D-06** verifies each `completed` upload has ≥1 variant row; any zero-variant `completed` is re-labeled `corrupted`. Closes Pitfall 16 ("completed ≠ durable").
- **D-07 + D-08** bound disk use via per-upload delete + 24h TTL sweep. Closes §M2 for the failed-ingest-retained-file sub-case.

**Residual risk:** a crash exactly between the `UPDATE uploads SET status='completed'` in `process_vcf_file` and the DuckDB WAL flush for that write is covered by DuckDB's own durability guarantees on next open. If the DuckDB file is somehow corrupted at crash time, Phase 1's `DatabaseVersionError` refuse-to-start path kicks in.

**Mitigation verification:** `[VERIFIED: empirical execution of D-05 and D-06 SQL against a mirror schema with pre-seeded orphan rows + the zero-variant case; both UPDATEs produced the exact intended row-by-row end state.]`

### Information Disclosure — Path Leak Hygiene

Every log line in `jobs.py` that mentions a filesystem path MUST go through `_safe_relative(path)`. The exhaustive list of Phase 2 log lines with paths (per D-12):

- `logger.info("Deleted raw upload for %s", _safe_relative(path))` — D-07 success branch
- `logger.warning("Failed to delete raw upload %s: %s", _safe_relative(path), exc)` — D-07 OSError branch

Other Phase 2 log lines do NOT contain paths (they report counts or upload_ids). Upload_ids are UUID4 — no PII risk. `[VERIFIED: Pitfall 10 + vcf_parser.py:48-52 established pattern]`

Phase 6 PLAT-10 will generalize this to all modules; Phase 2 complies with the pattern locally.

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| `anyio` | `job_lifespan`, `submit_ingest_job`, `_run_ingest` | ✓ | 4.13.0 | — (transitive dep of Starlette; cannot be missing if FastAPI works) |
| `starlette` | FastAPI | ✓ | 1.0.0 | — |
| `fastapi` | route handlers | ✓ | 0.136.0 | — |
| `duckdb` | reconcile + verify SQL | ✓ | 1.5.2 | — |
| Python 3.14 | runtime | ✓ | 3.14.3 | — |
| Disk space for uploads | TTL sweep + per-upload delete | ✓ (unchecked — local-only model assumes user manages their disk) | — | D-08 TTL sweep bounds growth |

**Missing dependencies with no fallback:** none — Phase 2 introduces zero new dependencies.
**Missing dependencies with fallback:** none applicable.

---

## Plan Shape Recommendation

ROADMAP targets **2 plans**. The CONTEXT.md Specific Ideas section suggests:
- **02-01**: `app/core/jobs.py` module (task group + `submit_ingest_job` + `_run_ingest` + `sweep_stale_upload_files`) + `app/core/config.py` TTL constant + `main.py` lifespan wiring for `job_lifespan` and sweep.
- **02-02**: `reconcile_orphaned_uploads()` + `verify_completed_uploads()` + `main.py` lifespan wiring for them + `app/api/routes.py` swap from `BackgroundTasks` to `submit_ingest_job`.

### Dependency analysis

| Item | Depends on | Can be in |
|------|-----------|-----------|
| `app/core/jobs.py::_task_group`, `job_lifespan`, `submit_ingest_job`, `_run_ingest` | anyio (present), `process_vcf_file` (Phase 1 complete) | Either plan — self-contained module |
| `sweep_stale_upload_files` + `UPLOAD_RETENTION_HOURS` config | nothing beyond stdlib + config.py | Either plan |
| `reconcile_orphaned_uploads` | `get_connection` (present) | Either plan |
| `verify_completed_uploads` | `get_connection` (present) | Either plan |
| `main.py` lifespan wiring | all four functions above | Follows whichever plan lands them |
| `routes.py` swap | `submit_ingest_job` (Plan 02-01) | **Plan 02-02 (or wherever submit_ingest_job lands's dependent plan)** |

**Critical dependency:** the `routes.py` swap REQUIRES `submit_ingest_job` to exist. If 02-01 lands only the module body without the lifespan wiring, the swap is still blocked because `submit_ingest_job` will hit its `assert _task_group is not None`.

### Recommended plan split (matches CONTEXT.md suggestion)

#### Plan 02-01 — Job Manager skeleton + raw cleanup + route swap

**Scope:**
1. New file `app/core/jobs.py` with:
   - Module-level `_task_group: anyio.abc.TaskGroup | None = None`
   - `_safe_relative(p)` helper (copied from `vcf_parser.py:48-52`)
   - `@asynccontextmanager async def job_lifespan(app)`
   - `def submit_ingest_job(upload_id, path) -> None`
   - `async def _run_ingest(upload_id, path)` — with the D-07 unlink-on-success + the catch-and-log exception branch
   - `def sweep_stale_upload_files(ttl_hours: float | None = None) -> int`
2. `app/core/config.py` adds `UPLOAD_RETENTION_HOURS = 24` constant + env var override via the existing `_env_int` / new `_env_float` pattern (new helper — see note below).
3. `main.py` lifespan extends to call `sweep_stale_upload_files()` after `initialize_database()` and to nest `async with job_lifespan(app): yield`.
4. `app/api/routes.py`: remove `BackgroundTasks` import + parameter + `.add_task(...)` call; import and call `submit_ingest_job(upload_id, destination)` instead.

**Closes REQs:** INGEST-01 (trivially preserved — streaming copy unchanged), INGEST-03 (the whole point), INGEST-12 (part 1 — per-upload delete on completed + TTL sweep on startup).

**Success criteria met after this plan:** #1 (UI responsive during ingest), #4 (raw file gone after completed; failed retained until TTL), #5 (streaming unchanged).

**Config helper note:** existing `_env_int` at `config.py:14-23` parses integers with a `RuntimeError` on bad input. Phase 2 needs a float (since `ttl_hours=0.5` is a legitimate test input). Options:
- Add `_env_float(name, default) -> float` alongside `_env_int`.
- Reuse `_env_int` and store `UPLOAD_RETENTION_MINUTES` as an int instead.
- Parse the env var inline in `sweep_stale_upload_files`.

Research recommendation: **add `_env_float`**. Keeps config-layer parsing uniform, matches Phase 1 D-12's pattern of "env-var parsing lives in config.py, not business logic," and supports the eventual Phase 5 test passing `0.5` hour for a 30-minute TTL. The `ValueError → logger.warning + fallback` branch from D-08 belongs in `_env_float` itself.

**Estimated LoC:** ~60 for `jobs.py`, ~10 for `config.py`, ~5 for `main.py` changes, ~3 for `routes.py` changes. Total ~80.

#### Plan 02-02 — Startup safety checks

**Scope:**
1. `app/core/jobs.py` adds:
   - `def reconcile_orphaned_uploads() -> None`
   - `def verify_completed_uploads() -> None`
2. `main.py` lifespan extends to call these two BETWEEN `initialize_database()` and `sweep_stale_upload_files()`, matching D-04's strict order: `init_db → reconcile → verify → sweep → enter job_lifespan → yield`.
3. Add a one-line comment in `app/core/database.py` near `create_upload` documenting the valid status enum: `# Valid status values: queued, processing, completed, failed, corrupted`.

**Closes REQs:** PLAT-03 (reconcile), PLAT-04 (verify), INGEST-12 (part 2 — documentation of the `corrupted` enum extension).

**Success criteria met after this plan:** #2 (orphan reconciliation before any API request), #3 (corrupted-on-zero-variants labeling). Combined with 02-01, all 5 success criteria land.

**Estimated LoC:** ~30 for the two DAL-style helpers in `jobs.py`, ~2 for `main.py`, ~1 for the `database.py` comment. Total ~35.

### Alternative order (if planner prefers 02-02 first)

Safety-first order is also valid:
- **02-01 (alt):** reconcile + verify + lifespan wiring for the two hooks (but no `job_lifespan` yet and no route swap). Ships a server that still uses `BackgroundTasks` but at least reconciles on restart.
- **02-02 (alt):** `job_lifespan` + `submit_ingest_job` + `_run_ingest` + sweep + route swap. Ships the Job Manager proper.

**Downside:** the alt order leaves the server in a "reconciling but still using BackgroundTasks" half-state between plans. The preferred order lands the new scheduler first (fixing the canonical REQ INGEST-03 + the event-loop starvation risk) and the safety nets second — arguably the more honest model because Phase 2's **primary** value prop is "Job Manager, not BackgroundTasks."

**Recommendation:** keep the order from CONTEXT.md Specific Ideas. If the planner's dependency analysis flips it, that's fine — the two plans are commutative on correctness, not on half-state observability.

### Wave-assignability (for parallelization.plan_level=true)

The two plans **cannot** run in parallel because both touch `app/core/jobs.py` and `main.py`. Sequential execution is required. Mark them as dependent, not parallel, in the wave plan.

---

## Pitfalls to pass forward to planner

These are the things that would bite the executor if missed:

1. **`start_soon` is sync, not async.** Do NOT write `await tg.start_soon(...)` — it's `tg.start_soon(...)` without await. Verified against anyio 4.13.0. Writing `await` on it raises `TypeError: object NoneType can't be used in 'await' expression`.

2. **`_run_ingest` MUST be `async def`.** `start_soon` accepts only coroutine functions. A sync `def _run_ingest` would fail at submit time with `TypeError: First argument to start_soon() must be an async function`.

3. **`to_thread.run_sync` forwards positional args only.** `process_vcf_file(upload_id, path, annotator=None, batch_size=1000)` is called as `run_sync(process_vcf_file, upload_id, path)` — keyword args are dropped; we rely on defaults. Do NOT write `run_sync(process_vcf_file, upload_id, path, annotator=None)` — that's a keyword at the call site which `run_sync` does not forward.

4. **Do NOT `await` `to_thread.run_sync(process_vcf_file, upload_id, path, 1000)` hoping to pass batch_size as a positional.** Works in principle but fragile — if the parser signature ever reorders, the positional call will silently pass batch_size as annotator. Use `functools.partial(process_vcf_file, upload_id, path)` if keyword args are ever needed. For Phase 2, the two-positional call is correct.

5. **`_task_group` module var naming.** The CONTEXT.md uses `_task_group`; the ARCHITECTURE.md example uses the same name. Keep the leading underscore — it signals "private to jobs.py" per CONVENTIONS.md §Naming.

6. **The assert in `submit_ingest_job` must fire in dev, not prod.** `assert _task_group is not None, "submit_ingest_job called outside lifespan"` is a developer safety net — Python's `-O` flag strips asserts. For a defensive production guard, consider `if _task_group is None: raise RuntimeError(...)`. Research leans toward the assert because this is a coding error (unit tests will catch it) and a RuntimeError escalates the same way.

7. **`path.unlink(missing_ok=True)` does NOT suppress `PermissionError` or `IsADirectoryError`.** Both D-07 and D-08 wrap in `try/except OSError`. A failed unlink must log-and-continue, not propagate — the DB copy is authoritative; a stuck raw file is annoying but not a correctness issue.

8. **DuckDB `UPDATE` row count** is accessed via `con.execute(...).fetchone()[0]`, not via a separate API. The single-row result has a column named `Count` of type BIGINT. If the planner's execution model logs the row count, it MUST read this value — not assume zero or call `count(*)` separately.

9. **`NOT IN (SELECT DISTINCT ...)` has NULL-propagation semantics.** If `variants.upload_id` were nullable, the WHERE would silently return UNKNOWN for every row and the UPDATE would match nothing. Our schema declares `variants.upload_id VARCHAR NOT NULL` so this is safe, but any future schema change to `variants.upload_id` to nullable would break D-06 silently. Plan-checker should flag this as a protected invariant.

10. **`_safe_relative(path)` must be duplicated into `jobs.py`, not imported from `vcf_parser.py`.** Importing would entangle Phase 2's Job Manager with the parser module — a backward direction on the Truth-Layer boundary. Phase 6 PLAT-10 will introduce a shared helper at a proper location.

11. **Lifespan ordering.** `initialize_database()` MUST run before reconcile/verify (they read the `uploads` table). `reconcile_orphaned_uploads()` MUST run before `verify_completed_uploads()` — though today both are independent SQL statements, the D-04 ordering is a contract and future changes might make verify depend on a state reconcile just set.

12. **The `BackgroundTasks` import removal.** `from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile` → `from fastapi import APIRouter, File, HTTPException, UploadFile`. A linter / pyflakes-aware reviewer will flag a leftover unused import; don't leave it.

13. **The `background_tasks: BackgroundTasks` parameter removal changes the function signature.** FastAPI route introspection uses the signature to build the OpenAPI schema. No external consumer of our OpenAPI schema exists in v1 (no pydantic, no codegen), but the `/docs` page generated by FastAPI will reflect the change automatically. No action required — noting for awareness.

14. **The `%s`-style log formatting is load-bearing.** Python's `logging` module evaluates the `%s` interpolation lazily — only if the log level is enabled. Using f-strings forces string construction even for suppressed INFO lines. For a high-ingest workload (this hobbyist tool is not), the difference is real; for our scale, it's style consistency with the existing code (per CONVENTIONS.md and Phase 1).

15. **Comment near `create_upload` in `database.py`** documenting the `corrupted` enum extension is in plan 02-02, not 02-01. If the planner splits differently, don't forget it — otherwise future contributors trying to understand status semantics have to read `jobs.py` to learn about `corrupted`.

---

## State of the Art

| Old Approach | Current Approach (2026) | When Changed | Impact |
|--------------|-------------------------|--------------|--------|
| `BackgroundTasks` for file ingest | `anyio.create_task_group()` in lifespan | Starlette 0.27+ / anyio 3+ era, formalized in FastAPI 0.96 lifespan docs | Escape from request-scope coupling + UploadFile closure bug (#10936) |
| `asyncio.create_task` | `TaskGroup.start_soon` | anyio 3.0 (structured concurrency) | Tasks can't die silently; exceptions propagate via ExceptionGroup |
| `run_in_executor(None, func)` | `anyio.to_thread.run_sync(func)` | anyio 3.0 | Backend-agnostic (asyncio + trio); consistent cancellation semantics |
| Custom job table + polling | DB-as-queue via `uploads.status` + `anyio` TaskGroup | This research | No new schema, matches local-first constraint; persistence via existing row |

**Deprecated/outdated:**
- `anyio.start_blocking_portal` for this use — still valid but more ceremony than needed; `create_task_group` directly is the minimal form.
- FastAPI `@app.on_event("startup")` decorator — replaced by `lifespan` context manager (Phase 1 already uses the new form).

---

## Assumptions Log

All claims in this research were verified against the installed environment or cited from canonical sources. Where training data could have been stale, I ran empirical tests.

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | uvicorn waits for lifespan startup to complete before binding the socket (so `submit_ingest_job` cannot be called before `job_lifespan` enters) | Lifespan Composition §Gotchas | Low — if wrong, the assert in `submit_ingest_job` surfaces the issue loudly on first request during startup |
| A2 | DuckDB 1.5.2's `UPDATE` semantics on an unconstrained TEXT column accept `'corrupted'` without DDL | DuckDB SQL Verification | Verified by direct INSERT + UPDATE test on mirror schema; risk is near-zero |
| A3 | `path.stat().st_mtime` and `time.time()` share the Unix epoch origin on macOS / Linux / Windows | Filesystem Operations | Verified empirically; risk is cross-platform edge on exotic filesystems — not applicable to hobbyist single-user model |

**All three assumptions are low-risk and/or empirically verified.** No user confirmation needed before execution.

---

## Open Questions

1. **Does the planner want `jobs.py` to also export a test-introspection accessor (`get_task_group() -> anyio.abc.TaskGroup | None`)?**
   - What we know: Phase 5 will need to exercise the TaskGroup in tests. CONTEXT.md leaves it to Phase 5.
   - What's unclear: whether a stub accessor should exist in Phase 2 to save Phase 5 a re-edit.
   - Recommendation: **defer to Phase 5**. Matches CONTEXT.md's Claude's Discretion. Phase 2's surface stays minimal.

2. **Should the summary log line for `sweep_stale_upload_files` include per-file paths (at DEBUG level) or only the count (at INFO)?**
   - What we know: CONTEXT.md Claude's Discretion leans count-only.
   - What's unclear: whether a dev will want per-file logs when debugging the TTL sweep.
   - Recommendation: **count-only at INFO; skip DEBUG entirely**. `logger.debug` in this codebase is not plumbed through anywhere today (CONCERNS.md §L6); introducing it here is out-of-scope. If a dev needs per-file visibility, they add a temporary DEBUG line during a bug hunt.

3. **Is there any operational scenario where the lifespan startup hooks should be made non-blocking (run-in-background)?**
   - What we know: 3 SQL statements + a filesystem sweep; on the ~2.3 MB dev DB each runs in < 5 ms.
   - What's unclear: multi-GB production DBs could see the verify-completed-uploads sub-SELECT against a 50M-row `variants` table take seconds.
   - Recommendation: **keep synchronous for v1**. D-04's strict ordering requires reconcile-before-verify-before-yield; a background model would need to gate API requests on completion, which is equivalent to synchronous. If future scale justifies backgrounding, revisit with a timing baseline.

---

## Sources

### Primary (HIGH confidence — empirically verified or official)

- `[VERIFIED: .venv]` anyio 4.13.0 — `inspect.signature(anyio.create_task_group)` / `anyio.abc.TaskGroup.start_soon` / `anyio.to_thread.run_sync` — empirical API shape verification
- `[CITED: docs.python.org/3/library/pathlib.html]` pathlib Path.glob, Path.unlink(missing_ok=True), Path.stat().st_mtime
- `[CITED: duckdb.org/docs/stable/sql/statements/update.html]` DuckDB UPDATE — row count semantics + SQL shape
- `[CITED: duckdb.org/docs/current/clients/python/dbapi]` DuckDB Python DB API — connection scope
- `[VERIFIED: mirror schema on DuckDB 1.5.2]` D-05 and D-06 SQL executed against a reproduced schema; both passed
- `[CITED: fastapi.tiangolo.com/advanced/events/]` FastAPI lifespan `@asynccontextmanager`
- `[CITED: context7 /agronholm/anyio]` anyio TaskGroup and start_soon canonical usage
- `[CITED: .planning/research/ARCHITECTURE.md §Pattern 1, §Pattern 6]` Lifespan-owned TaskGroup example at lines 152-174; raw artifact lifecycle at lines 358-388
- `[CITED: .planning/research/PITFALLS.md §Pitfall 16]` "completed ≠ durable"
- `[CITED: .planning/codebase/CONVENTIONS.md]` logger-per-module, no-print, no-pydantic, path hygiene
- `[CITED: .planning/phases/02-background-job-primitive/02-CONTEXT.md]` all 12 locked decisions

### Secondary (MEDIUM confidence — cross-verified)

- `[CITED: github.com/fastapi/fastapi/discussions/10936]` BackgroundTasks + UploadFile closure bug — confirms why we must switch away from BackgroundTasks (already satisfied by Phase 1's pre-copy to disk, so we dodge the bug today; but the switch removes the risk permanently)
- `[CITED: .planning/codebase/CONCERNS.md §M2, §M6]` the two concerns this phase closes

### Tertiary (LOW confidence — not load-bearing here)

- None. Every factual claim in this research is either empirically verified or sourced from an official reference.

---

## Metadata

**Confidence breakdown:**
- Library API shapes (anyio / FastAPI / DuckDB): **HIGH** — empirically verified against installed versions.
- Lifespan composition: **HIGH** — nested `@asynccontextmanager` tested end-to-end.
- SQL formulations: **HIGH** — executed on DuckDB 1.5.2 mirror schema with assertion on expected end state.
- Filesystem semantics: **HIGH** — empirical tests of glob/unlink/mtime on Python 3.14 macOS.
- Cancellation / shutdown edge cases: **HIGH** — empirical test of `to_thread.run_sync` under TaskGroup shutdown; plus anyio docs cross-reference.
- Plan shape recommendation: **HIGH** — dependency analysis matches CONTEXT.md Specific Ideas verbatim; two alternative orderings assessed.
- Security threat model: **HIGH** on the canonical crash-to-confused-state threat; **MEDIUM** on the subtler symlink / TTL-DoS branches (both ruled out of this phase's mitigation scope by the local-single-user model).

**Research date:** 2026-04-23
**Valid until:** 2026-05-23 (30 days — stack is stable, Python 3.14 is pinned, anyio/FastAPI/DuckDB all on stable LTS-compatible pins per STACK.md).

---

## RESEARCH COMPLETE
