# Phase 2: Background-Job Primitive - Pattern Map

**Mapped:** 2026-04-23
**Files analyzed:** 4 (1 new, 3 modified)
**Analogs found:** 4 / 4 (all existing project code)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `app/core/jobs.py` (NEW) | service / job-manager | event-driven (fire-and-forget) + batch (startup hooks) | `app/core/database.py` (module-level sync DAL) + `app/core/vcf_parser.py` (`_safe_relative`) | role-match (no prior async/TaskGroup module exists) |
| `app/api/routes.py` (MODIFY) | controller | request-response | self (`routes.upload_vcf` at lines 34-59) | exact (swap-in-place) |
| `app/core/config.py` (MODIFY) | config | static constants + env override | self (`_env_int` + `MAX_UPLOAD_BYTES` at lines 14-29) | exact (add `_env_float` sibling) |
| `main.py` (MODIFY) | bootstrap / lifespan | startup sequence | self (lines 18-28 existing `@asynccontextmanager lifespan`) | exact (extend in place) |

---

## Pattern Assignments

### `app/core/jobs.py` (service, event-driven + batch)

**Primary analog:** `app/core/database.py` — module-level sync `def` DAL functions, `logger = logging.getLogger(__name__)`, short-lived `get_connection()` context for SQL writes. This is the convention `jobs.py` MUST match for its sync surface (`submit_ingest_job`, `reconcile_orphaned_uploads`, `verify_completed_uploads`, `sweep_stale_upload_files`).

**Secondary analog:** `app/core/vcf_parser.py` — provides the `_safe_relative` helper (lines 48-52, duplicate verbatim per Pitfall 10 / research) and the sync-function-called-from-thread pattern that `_run_ingest` offloads via `anyio.to_thread.run_sync`.

**Imports pattern** (from `database.py:1-11`):
```python
import json
import logging
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

import duckdb

from app.core.config import DB_PATH, ensure_local_storage

logger = logging.getLogger(__name__)
```

For `jobs.py` the adapted import block should read:
```python
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

import anyio
import anyio.abc

from app.core.config import DATA_DIR, UPLOAD_DIR, UPLOAD_RETENTION_HOURS
from app.core.database import get_connection
from app.core.vcf_parser import process_vcf_file

logger = logging.getLogger(__name__)
```

**Short-lived connection pattern** (from `database.py:28-35`, reused by all Phase 1 DAL writes):
```python
@contextmanager
def get_connection() -> Iterator[duckdb.DuckDBPyConnection]:
    ensure_local_storage()
    con = duckdb.connect(str(DB_PATH))
    try:
        yield con
    finally:
        con.close()
```

**Call site pattern for SQL UPDATE with row count** (extend `database.py:123-131` `create_upload` pattern, adapted per research §D-05):
```python
# database.py:123-131 — existing short-lived UPDATE/INSERT pattern
def create_upload(upload_id: str, filename: str) -> None:
    with get_connection() as con:
        con.execute(
            """
            INSERT INTO uploads (upload_id, filename, status)
            VALUES (?, ?, 'queued')
            """,
            [upload_id, filename],
        )
```

For `reconcile_orphaned_uploads()` and `verify_completed_uploads()`, extend with `.fetchone()[0]` to capture DuckDB's `Count` column (per research Pitfall 8):
```python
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

**Long-lived connection NOT used here** (negative pattern): `jobs.py` MUST NOT open a `duckdb.connect(str(DB_PATH))` directly — that belongs to `process_vcf_file` (`vcf_parser.py:70`). Job Manager only calls `get_connection()` for the two reconciliation hooks. This preserves the Phase 1 D-04/D-06 "long-lived for ingest, short-lived for status" split.

**`_safe_relative` helper — COPY verbatim into `jobs.py`** (from `vcf_parser.py:48-52`; do NOT import per Pitfall 10 / research §Safe Relative Helper):
```python
def _safe_relative(p: Path) -> str:
    try:
        return str(p.relative_to(DATA_DIR))
    except ValueError:
        return p.name
```

**Sync `def` call-from-route pattern** (the D-10 shape — no await, no task handle):
```python
def submit_ingest_job(upload_id: str, path: Path) -> None:
    assert _task_group is not None, "submit_ingest_job called outside lifespan"
    _task_group.start_soon(_run_ingest, upload_id, path)
    logger.info("Submitted ingest job for %s", upload_id)
```

Note: `_task_group.start_soon(...)` is SYNC (returns `None`). Do NOT write `await tg.start_soon(...)` — research Pitfall 1 explicitly flags this as a `TypeError`-producing mistake.

**Error handling inside `_run_ingest`** (Claude's Discretion, but research leans catch-and-log — see research §Scenario 3a):
```python
async def _run_ingest(upload_id: str, path: Path) -> None:
    try:
        await anyio.to_thread.run_sync(process_vcf_file, upload_id, path)
    except BaseException:
        logger.exception("Ingest job crashed for %s", upload_id)
        # process_vcf_file already wrote status='failed' via its own except (Phase 1 D-04).
        # Swallow to prevent cancelling sibling ingest tasks in the TaskGroup.
        return
    # Success path: delete raw upload (D-07)
    try:
        path.unlink(missing_ok=True)
        logger.info("Deleted raw upload for %s", _safe_relative(path))
    except OSError as exc:
        logger.warning("Failed to delete raw upload %s: %s", _safe_relative(path), exc)
```

Note: `except BaseException` is intentional per research §Scenario 3a — `except Exception` would not catch `anyio.get_cancelled_exc_class()` (a `BaseException` subclass on anyio 4.x), altering cancellation semantics.

**Logger conventions** (from `vcf_parser.py:14` + `database.py:11` + `database.py:106-109`; reinforced by D-12):
- `logger = logging.getLogger(__name__)` at module top — verbatim.
- `%s`-style lazy formatting (`logger.info("... %s", path)`) not f-strings — see `vcf_parser.py:126-131` and `database.py:106-109`.
- No `print` statements (only `main.py:26`'s deliberate `DatabaseVersionError` print is exempt — Phase 1 D-02, unchanged in Phase 2).

**Absolute invariant:** `jobs.py` MUST NOT import from `app/core/ai.py` (Truth↔Explanation boundary per CLAUDE.md). Trivially held because `jobs.py` sits on the Truth side.

---

### `app/api/routes.py` (controller, request-response)

**Analog:** itself — lines 5, 34-59 in the CURRENT file. Phase 2 performs a surgical swap, not a rewrite.

**Current import pattern** (line 5):
```python
from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile
```

**Target import pattern:**
```python
from fastapi import APIRouter, File, HTTPException, UploadFile
```
Plus a new line added in the existing cluster (around line 19 next to `from app.core.vcf_parser import process_vcf_file`):
```python
from app.core.jobs import submit_ingest_job
```

**Current handler signature** (lines 34-38):
```python
@router.post("/uploads")
def upload_vcf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
) -> dict[str, Any]:
```

**Target handler signature:**
```python
@router.post("/uploads")
def upload_vcf(
    file: UploadFile = File(...),
) -> dict[str, Any]:
```

**Current scheduler call** (line 58):
```python
background_tasks.add_task(process_vcf_file, upload_id, destination)
```

**Target scheduler call:**
```python
submit_ingest_job(upload_id, destination)
```

**What NOT to change** (lines 39-57 + 59 stay byte-identical):
- `ensure_local_storage()` call at line 39 — unchanged.
- Filename validation at lines 40-43 — unchanged.
- Size cap check at lines 45-46 — unchanged.
- UUID + safe_name + destination computation at lines 48-50 — unchanged; the `f"{upload_id}_{safe_name}"` convention is exactly what D-09's glob relies on.
- `copy_with_size_cap` streaming copy at lines 52-55 — unchanged (INGEST-01 memory-safety is already satisfied).
- `create_upload(upload_id, safe_name)` at line 57 — unchanged.
- Return dict at line 59 — unchanged (still returns `{"upload_id": ..., "filename": ..., "status": "queued"}`).

**Integration with `process_vcf_file` import** (line 19): the existing `from app.core.vcf_parser import process_vcf_file` line is no longer needed in `routes.py` because the parser is now called indirectly through `submit_ingest_job`. Planner may remove it (clean) or leave it (no-op). Research recommendation: remove it to reflect the true call graph.

**Error handling pattern** (from `routes.py:99-110` — `explain` handler as a secondary analog for how the codebase lifts arbitrary exceptions into `HTTPException`):
```python
try:
    explanation = explain_variant(row)
except Exception as exc:
    raise HTTPException(status_code=503, detail=str(exc)) from exc
```
NOTE: `submit_ingest_job` itself is fire-and-forget and should NOT raise back into the handler — errors surface via the `uploads` row status. No `try/except` wrap needed around `submit_ingest_job(...)` in the route.

---

### `app/core/config.py` (config, static constants + env override)

**Analog:** itself — existing `_env_int` helper + `MAX_UPLOAD_BYTES` constant (lines 14-29). Phase 2 adds a sibling `_env_float` + `UPLOAD_RETENTION_HOURS`.

**Current env-parse pattern** (lines 14-23):
```python
def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(
            f"Environment variable {name}={raw!r} is not a valid integer."
        ) from exc
```

**Current constant pattern** (lines 26-29):
```python
MAX_UPLOAD_BYTES: int = _env_int(
    "HELIXARCHIVE_MAX_UPLOAD_BYTES",
    2 * 1024 * 1024 * 1024,   # 2 GiB
)
```

**Target additions** (follow the same shape — add next to the existing helper/constant):
```python
def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        # Deliberate fallback to default (not raise) per D-08 — the sweep must not
        # block server startup on a malformed env var; log and continue.
        import logging
        logging.getLogger(__name__).warning(
            "Environment variable %s=%r is not a valid float; using default %s",
            name, raw, default,
        )
        return default


UPLOAD_RETENTION_HOURS: float = _env_float(
    "HELIXARCHIVE_UPLOAD_RETENTION_HOURS",
    24.0,
)
```

**Note on divergence from `_env_int`:** `_env_int` RAISES on malformed input (it's called during startup for a security-critical size cap — failing loud is correct). `_env_float` for `UPLOAD_RETENTION_HOURS` FALLS BACK (sweep correctness is non-critical; an invalid TTL value should not block startup). This matches CONTEXT.md D-08's "falls back to the default; on fallback logs `logger.warning(...)`".

**No other config.py changes.** `DATA_DIR`, `UPLOAD_DIR`, `DB_PATH`, `ensure_local_storage()` — all unchanged.

---

### `main.py` (bootstrap, startup sequence)

**Analog:** itself — lines 18-28, the existing `@asynccontextmanager lifespan`. Phase 2 adds three pre-yield calls and nests `job_lifespan(app)`.

**Current lifespan** (lines 18-28):
```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        initialize_database()
    except DatabaseVersionError as exc:
        # Deliberate print to stderr: the refuse-to-start message must land ABOVE
        # uvicorn's auto-logged traceback. logger.critical() lands BELOW it.
        # This is the single documented exception to the no-print rule (CLAUDE.md §Conventions).
        print(str(exc), file=sys.stderr)
        raise
    yield
```

**Target lifespan** (per D-04 strict ordering `initialize_database → reconcile → verify → sweep → enter job_lifespan → yield`):
```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        initialize_database()
    except DatabaseVersionError as exc:
        print(str(exc), file=sys.stderr)
        raise
    reconcile_orphaned_uploads()
    verify_completed_uploads()
    sweep_stale_upload_files()
    async with job_lifespan(app):
        yield
```

**Import additions** (match the existing cluster at lines 10-11):
```python
from app.core.jobs import (
    job_lifespan,
    reconcile_orphaned_uploads,
    sweep_stale_upload_files,
    verify_completed_uploads,
)
```

**What MUST NOT change:**
- The `DatabaseVersionError` `print(..., file=sys.stderr)` branch at lines 23-27 — Phase 1 D-02's single exempt print. Unchanged in Phase 2.
- The `create_app()` factory at lines 31-52 — including the CORS middleware (removal is Phase 4 PLAT-08, NOT here).
- `/api/*` router registration BEFORE the SPA static mount (lines 47 then 49-50) — the "registered before static mount" invariant from CLAUDE.md §Key invariants. Phase 2 does not touch `create_app`.
- `uvicorn.run(...)` entrypoint at line 59 — unchanged.

**Exception propagation contract:** if `reconcile_orphaned_uploads()`, `verify_completed_uploads()`, or `sweep_stale_upload_files()` raises, the lifespan propagates the exception upward. No `try/except` wrap on the three new calls — research D-04 explicitly states these failures MUST abort startup so the operator sees the traceback. Uvicorn logs it and the server does not bind the socket.

---

## Shared Patterns

### Logger Convention
**Source:** `app/core/database.py:11` + `app/core/vcf_parser.py:14`
**Apply to:** `app/core/jobs.py`
```python
import logging
logger = logging.getLogger(__name__)
```
Plus all log calls use `%s`-style lazy formatting, NOT f-strings. Example from `vcf_parser.py:126-131`:
```python
logger.exception(
    "ROLLBACK failed for upload %s at %s: %s",
    upload_id,
    _safe_relative(file_path),
    rb_exc,
)
```

### Path Leak Hygiene (Pitfall 10)
**Source:** `app/core/vcf_parser.py:48-52`
**Apply to:** every log line in `jobs.py` that mentions a Path
```python
def _safe_relative(p: Path) -> str:
    try:
        return str(p.relative_to(DATA_DIR))
    except ValueError:
        return p.name
```
DUPLICATE into `jobs.py` (do not import — research Pitfall 10). Phase 6 PLAT-10 will unify.

### Short-Lived DuckDB Connection for Writes
**Source:** `app/core/database.py:28-35` (`get_connection` context manager)
**Apply to:** `reconcile_orphaned_uploads`, `verify_completed_uploads` in `jobs.py`
```python
with get_connection() as con:
    con.execute("...", [...])
```
Phase 1 D-06 convention: every status-write / reconciliation SQL opens a fresh connection. Sub-millisecond latency on DuckDB 1.5.2 per research.

### Env-Var Override with Default
**Source:** `app/core/config.py:14-29` (`_env_int` + `MAX_UPLOAD_BYTES`)
**Apply to:** new `_env_float` + `UPLOAD_RETENTION_HOURS` in `config.py`
Pattern: helper function `_env_<type>(name, default)` + module-level constant that calls it. Env var naming convention is `HELIXARCHIVE_<UPPER_SNAKE>`.

### UUID Filename Prefix Invariant
**Source:** `app/api/routes.py:48-50`
```python
upload_id = str(uuid.uuid4())
safe_name = Path(file.filename).name
destination = UPLOAD_DIR / f"{upload_id}_{safe_name}"
```
**Invariant exploited by:** D-09 in `jobs.py` (`UPLOAD_DIR.glob(f"{upload_id}_*")` matches exactly one file because UUID4 is globally unique). Phase 2 MUST NOT alter this line; `routes.py` swap leaves it untouched.

### No Egress
**Source:** CLAUDE.md §Conventions — only `app/core/ai.py` may import `httpx`/`requests`/`urllib.request`.
**Apply to:** `app/core/jobs.py` — MUST NOT import any of these. Trivially held; `jobs.py` uses anyio + stdlib + DuckDB only.

### No Pydantic Response Models (v1)
**Source:** CLAUDE.md §Conventions + `routes.py` throughout (every handler returns `dict[str, Any]`).
**Apply to:** `jobs.py` does NOT export HTTP types. Its Python-level types (`Path`, `str`, `int`, `None`) are sufficient; no Pydantic/BaseModel anywhere.

---

## No Analog Found

Files with no close match in the codebase (planner should use RESEARCH.md patterns instead):

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `app/core/jobs.py` — the **async `@asynccontextmanager job_lifespan`** + **`_task_group` module singleton** + **`start_soon` scheduling** | async lifespan / TaskGroup owner | event-driven | **No existing async module in `app/core/`**. Phase 2 is the deliberate first introduction of `async def` in the Truth Layer (per research §Project Constraints — CONVENTIONS.md §Things to avoid says "Do NOT introduce async def in `app/core/*`" and research explicitly notes Phase 2 is the sanctioned exception). Pattern comes from `.planning/research/ARCHITECTURE.md` §Pattern 1 example (lines ~152-174) and the empirically verified code block in `02-RESEARCH.md` §Lifespan Composition (lines 293-314). |
| `app/core/jobs.py` — the **`anyio.to_thread.run_sync(process_vcf_file, upload_id, path)`** bridge | async-to-sync thread offload | CPU offload | No existing `to_thread.run_sync` usage in the codebase. Pattern verified in `02-RESEARCH.md` §170-208 (empirical anyio 4.13.0 confirmation). |
| `app/core/jobs.py` — **TTL sweep** (`glob("*")` + `stat().st_mtime` comparison) | batch filesystem scan | file-I/O | No existing filesystem sweeper. Pattern specified in `02-RESEARCH.md` §500-517 and ARCHITECTURE.md §Pattern 6. Uses stdlib `time.time()` and `path.stat().st_mtime` — both covered by Python stdlib conventions; no project analog needed. |
| `app/core/database.py` comment addition (single-line, documenting `corrupted` in valid status enum) | doc-only | n/a | Trivial — one-line comment near `create_upload` at `database.py:123`. No analog needed; matches existing comment style at `database.py:84` and `database.py:96`. |

These three sub-patterns in `jobs.py` are the **novel architecture** of Phase 2; everything else mirrors existing code.

---

## Metadata

**Analog search scope:**
- `app/core/` (all 6 files read: `database.py`, `vcf_parser.py`, `config.py`, `annotators.py` header, `ai.py` not read per boundary)
- `app/api/routes.py` (full)
- `main.py` (full)
- `.planning/phases/02-background-job-primitive/02-CONTEXT.md` (full)
- `.planning/phases/02-background-job-primitive/02-RESEARCH.md` (§1-330 and §450-780)

**Files scanned:** 7 source files + 2 planning documents
**Pattern extraction date:** 2026-04-23
**Novel-pattern source when no analog found:** `02-RESEARCH.md` §Lifespan Composition, §Library API Confirmation, §Filesystem Operations — all empirically verified on the installed `.venv` (anyio 4.13.0 / FastAPI 0.136.0 / DuckDB 1.5.2 / Python 3.14.3).
