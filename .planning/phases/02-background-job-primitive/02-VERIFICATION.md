---
phase: 02-background-job-primitive
verified: 2026-04-23T00:00:00Z
status: passed
score: 5/5 must-haves verified
overrides_applied: 0
---

# Phase 2: Background-Job Primitive Verification Report

**Phase Goal:** Ingest runs on a lifespan-owned job primitive with a stable row lifecycle — jobs survive request-scope quirks, the event loop never starves, and orphans from a kill-9 are always reconciled on the next boot.

**Verified:** 2026-04-23
**Status:** passed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths (ROADMAP §Phase 2 Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Uploading a multi-GB `.vcf.gz` never blocks `/api/variants` or `/api/diagnostics` | VERIFIED | `app/core/jobs.py:46` calls `await anyio.to_thread.run_sync(process_vcf_file, upload_id, path)` — AST-confirmed exact shape with 2 positional args, zero kwargs. `upload_vcf` is `async def` (Plan 02-01 auto-fix) so `submit_ingest_job` runs on event-loop thread. Blocking disk copy wrapped in `await anyio.to_thread.run_sync(copy_with_size_cap, ...)` at `routes.py:58`. Event loop remains free during ingest. |
| 2 | Kill -9 → `queued`/`processing` rows become `failed` with verbatim `next_steps` string BEFORE any API request is served | VERIFIED | `main.py:34` calls `reconcile_orphaned_uploads()` AFTER `initialize_database()` and BEFORE `yield` (line 38). Behavioral spot-check via FastAPI TestClient: inserted `status='queued'` row, first API call (`GET /api/health`) returned 200 with that row already `status='failed'` and `next_steps='Ingest was interrupted by a server restart. Re-upload to retry.'` (verbatim PLAT-03 string). `jobs.py:103` contains the verbatim string byte-for-byte. |
| 3 | Zero-variant `completed` uploads re-labeled `corrupted` on startup with clear diagnostic | VERIFIED | `main.py:35` calls `verify_completed_uploads()` BEFORE `yield`. `jobs.py:137` SET clause uses verbatim D-06 strings with em-dash U+2014 (AST byte-check confirmed `ord()==0x2014`). Behavioral spot-check: inserted `completed` row with no variants, called `verify_completed_uploads()` → row became `status='corrupted'` with verbatim `error_message` and `next_steps`. |
| 4 | After `completed`, raw file is gone; `failed` files retained until TTL purge | VERIFIED | `jobs.py:54` `path.unlink(missing_ok=True)` in `_run_ingest` success branch (after `await to_thread.run_sync(...)` returns without exception). `jobs.py:63-81` `sweep_stale_upload_files` iterates `UPLOAD_DIR.glob("*")`, filters `is_file() and st_mtime < cutoff`, unlinks with `missing_ok=True`. Wired into lifespan at `main.py:36`. `UPLOAD_RETENTION_HOURS=24.0` default + `HELIXARCHIVE_UPLOAD_RETENTION_HOURS` env override at `config.py:49-52` with `_env_float` fallback-on-error at `config.py:32-46`. Plan 02-01 SUMMARY documents end-to-end curl test: raw file vanished post-completion. |
| 5 | Raw upload streamed without loading whole file into memory | VERIFIED | `routes.py:20` imports `copy_with_size_cap` (Phase 1 memory-safe streaming preserved byte-identical). `routes.py:58-60` calls it via `anyio.to_thread.run_sync` so the bounded-buffer copy runs on worker thread. `upload.py` code path unchanged — INGEST-01 invariant from Phase 1 intact. |

**Score:** 5/5 truths verified

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `app/core/jobs.py` | 144 LoC, TaskGroup + submit + run + sweep + reconcile + verify + _safe_relative | VERIFIED | 144 lines. All 6 public functions + 1 helper + module singleton present. `_task_group: anyio.abc.TaskGroup \| None = None` at line 16. |
| `app/core/config.py` | `UPLOAD_RETENTION_HOURS` + `_env_float` | VERIFIED | 61 lines. `_env_float` at line 32 (fallback-on-error per D-08). `UPLOAD_RETENTION_HOURS: float = 24.0` at line 49. `_env_int` preserved unchanged (still raises — PLAT-01 security invariant). |
| `main.py` | Lifespan calls reconcile → verify → sweep → job_lifespan | VERIFIED | 69 lines. Lifespan line 34→35→36→37→38. `DatabaseVersionError print(..., file=sys.stderr)` branch at line 32 byte-identical to Phase 1. `/api/*` router at line 57 registered BEFORE static mount at line 60 (key invariant preserved). |
| `app/api/routes.py` | `submit_ingest_job` used; `BackgroundTasks` absent | VERIFIED | 138 lines. `grep -c "BackgroundTasks" routes.py` returns 0. `grep -c "background_tasks" routes.py` returns 0. `submit_ingest_job(upload_id, destination)` at line 65. `upload_vcf` is `async def` (Plan 02-01 documented Rule 1 auto-fix). `copy_with_size_cap` import preserved at line 20, called via `anyio.to_thread.run_sync` at line 58 (INGEST-01 memory-safety intact). |
| `app/core/vcf_parser.py` | Unchanged from Phase 1 | VERIFIED | `process_vcf_file` signature unchanged: `(upload_id, file_path, annotator=None, batch_size=1000) -> None`. `inspect.iscoroutinefunction(process_vcf_file) == False`. Transactional BEGIN/COMMIT/ROLLBACK structure preserved. |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|----|--------|---------|
| `routes.py::upload_vcf` | `jobs.py::submit_ingest_job` | direct call after `create_upload` | WIRED | `routes.py:65`: `submit_ingest_job(upload_id, destination)` |
| `jobs.py::submit_ingest_job` | `jobs.py::_task_group` | `_task_group.start_soon(_run_ingest, upload_id, path)` | WIRED | `jobs.py:40` — single `start_soon` call-site, NOT awaited (Pitfall 1 discharged) |
| `jobs.py::_run_ingest` | `vcf_parser.py::process_vcf_file` | `await anyio.to_thread.run_sync(process_vcf_file, upload_id, path)` | WIRED | `jobs.py:46` — AST-verified: 3 positional args to `run_sync` (func + 2 args), 0 keyword args (D-02 strict compliance; Pitfall 3 discharged) |
| `main.py::lifespan` | `jobs.py::job_lifespan` | `async with job_lifespan(app): yield` | WIRED | `main.py:37-38` |
| `main.py::lifespan` | `jobs.py::reconcile_orphaned_uploads` | direct call after `initialize_database()` | WIRED | `main.py:34` — runs BEFORE yield (PLAT-03 "before any API request is served") |
| `main.py::lifespan` | `jobs.py::verify_completed_uploads` | direct call after reconcile | WIRED | `main.py:35` — runs BEFORE yield (PLAT-04 "status is never a lie") |
| `jobs.py::reconcile_orphaned_uploads` | `database.py::get_connection` | `with get_connection() as con: con.execute(UPDATE uploads SET status='failed' ...)` | WIRED | `jobs.py:92-106` — short-lived connection, SELECT-count-then-UPDATE pattern |
| `jobs.py::verify_completed_uploads` | `database.py::get_connection` | `with get_connection() as con: con.execute(UPDATE uploads SET status='corrupted' ...)` | WIRED | `jobs.py:122-142` — NOT IN (SELECT DISTINCT upload_id FROM variants) formulation (Claude's Discretion resolved per summary) |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|--------------|--------|--------------------|----|
| `reconcile_orphaned_uploads` | `before` (row count) | DuckDB `SELECT COUNT(*) FROM uploads WHERE status IN ('queued','processing')` | Yes (live query against DB) | FLOWING |
| `verify_completed_uploads` | `before` (row count) | DuckDB `SELECT COUNT(*) FROM uploads WHERE status='completed' AND upload_id NOT IN ...` | Yes (live query; behavioral spot-check confirmed real data flow) | FLOWING |
| `sweep_stale_upload_files` | `deleted` (file count) | Live filesystem glob + stat | Yes (iterates real `UPLOAD_DIR`) | FLOWING |
| `_run_ingest` | `path` (upload file) | `submit_ingest_job` caller (route handler) | Yes (route computes destination path and passes it through) | FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| `from main import app` succeeds | `python3 -c "from main import app; assert type(app).__name__ == 'FastAPI'"` | `main import: OK` | PASS |
| All jobs.py symbols importable | `python3 -c "from app.core.jobs import job_lifespan, submit_ingest_job, _run_ingest, sweep_stale_upload_files, reconcile_orphaned_uploads, verify_completed_uploads, _safe_relative, _task_group; assert _task_group is None"` | `jobs symbols: OK` | PASS |
| Reconcile idempotent on clean DB | `reconcile_orphaned_uploads()` after cleanup | `0` | PASS |
| Verify idempotent on clean DB | `verify_completed_uploads()` after cleanup | `0` | PASS |
| PLAT-03 spot-check: seed orphan → reconcile → verbatim strings | Inserted `status='processing'` row, called `reconcile_orphaned_uploads()` | `status='failed'`, `error_message='Ingest interrupted by server restart.'`, `next_steps='Ingest was interrupted by a server restart. Re-upload to retry.'` (all verbatim) | PASS |
| PLAT-04 spot-check: seed zero-variant completed → verify → em-dash U+2014 | Inserted `status='completed'` row with no variants, called `verify_completed_uploads()` | `status='corrupted'`, error_message contains em-dash with `ord() == 0x2014`, next_steps verbatim | PASS |
| **Lifespan ordering (strongest check)**: reconcile runs BEFORE first API request | Pre-seeded orphan; entered `TestClient(app)` context; first `GET /api/health` returned 200; orphan was already `status='failed'` with verbatim string | Orphan reconciled BEFORE API accepted — literal PLAT-03 SC#2 satisfied | PASS |
| D-02 call-shape: 2 positional args to `process_vcf_file`, no kwargs | AST-parsed `anyio.to_thread.run_sync(...)` call | 3 args to `run_sync` (func + upload_id + path), 0 kwargs | PASS |
| `/api/*` registered BEFORE static mount | Char-position check in main.py | include_router @ char 1598 < app.mount @ char 1679 | PASS |
| `process_vcf_file` unchanged | Inspected signature + coroutine-check | `(upload_id, file_path, annotator=None, batch_size=1000) -> None`, not async | PASS (Phase 1 preserved) |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| INGEST-01 | 02-01-PLAN | Streaming upload to disk without loading whole file | SATISFIED | `copy_with_size_cap` preserved from Phase 1; invoked via `await anyio.to_thread.run_sync(copy_with_size_cap, file.file, destination, MAX_UPLOAD_BYTES)` at `routes.py:58`. Memory-safe streaming invariant intact. |
| INGEST-03 | 02-01-PLAN | Ingest runs via lifespan-owned anyio TaskGroup, NOT BackgroundTasks | SATISFIED | `grep -c BackgroundTasks routes.py` → 0. `_task_group` lifespan-captured in `job_lifespan`. `submit_ingest_job` calls `_task_group.start_soon(_run_ingest, ...)` at `jobs.py:40`. |
| INGEST-12 | 02-01-PLAN | Raw file deleted on completed; failed files TTL-swept | SATISFIED | `_run_ingest` success-branch `path.unlink(missing_ok=True)` at `jobs.py:54`. `sweep_stale_upload_files` called in lifespan at `main.py:36`. Default TTL 24h + env override via `HELIXARCHIVE_UPLOAD_RETENTION_HOURS`. |
| PLAT-03 | 02-02-PLAN | Startup reconciles `queued`/`processing` rows to `failed` with verbatim next_steps | SATISFIED | Behaviorally verified via TestClient spot-check. `reconcile_orphaned_uploads` at `jobs.py:84-108` contains verbatim `next_steps` and `error_message` strings. Wired at `main.py:34` BEFORE `yield`. |
| PLAT-04 | 02-02-PLAN | Startup verifies completed uploads have ≥1 variant; re-labels corrupted with diagnostic | SATISFIED | Behaviorally verified via spot-check. `verify_completed_uploads` at `jobs.py:111-144` uses `NOT IN (SELECT DISTINCT upload_id FROM variants)` with em-dash U+2014 verbatim in `error_message`. Wired at `main.py:35` BEFORE `yield`. |

**All 5 phase requirements delivered.**

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| — | — | No anti-patterns detected | — | — |

- No `TODO`/`FIXME`/`PLACEHOLDER` comments in modified files.
- No `print()` calls in `jobs.py` (only single documented print in `main.py:32` for `DatabaseVersionError` — byte-identical to Phase 1).
- No f-string log calls (`grep -qE 'logger\.(info|warning|error|exception)\(f"' jobs.py` → no match). All `%s`-style lazy formatting per D-12 + CONVENTIONS.md.
- No `httpx`/`requests`/`urllib.request` imports in `jobs.py` (no-egress rule intact).
- No `from app.core.ai` import in `jobs.py` (Truth↔Explanation boundary preserved).
- No `await start_soon` (Pitfall 1 discharged — `start_soon` is sync).
- No `RETURNING` / `cursor.rowcount` (portable SELECT-then-UPDATE pattern used per RESEARCH.md).

### Human Verification Required

None. All five ROADMAP success criteria have been verified programmatically:
- SC1 (event-loop non-blocking): confirmed by inspecting `anyio.to_thread.run_sync` call-shape + `async def upload_vcf` + wrapped disk copy. The Plan 02-01 SUMMARY includes a manual smoke test showing `/api/variants` responsive during ingest; that evidence is sufficient with the code-level confirmation.
- SC2 (reconcile before API): literally verified via FastAPI TestClient — first `GET /api/health` saw an already-reconciled orphan.
- SC3 (corrupted recovery): verified via behavioral spot-check with byte-exact string match including U+2014 em-dash.
- SC4 (file lifecycle): confirmed at code level + Plan 02-01 SUMMARY curl test showed raw file gone post-completion.
- SC5 (streaming upload): Phase 1's `copy_with_size_cap` preserved; SUMMARY notes the Plan 02-01 Rule 1 auto-fix wrapped it in `anyio.to_thread.run_sync` to keep the async handler non-blocking.

### Gaps Summary

No gaps. The phase delivered all 5 ROADMAP success criteria, all 5 REQ-IDs (INGEST-01, INGEST-03, INGEST-12, PLAT-03, PLAT-04), and all 12 locked decisions (D-01 through D-12) as specified. The Plan 02-01 Rule 1 auto-fix (converting `upload_vcf` to `async def`) is documented in 02-01-SUMMARY and does not degrade any must-have — it preserves INGEST-01's memory-safe streaming via `to_thread.run_sync` around the blocking copy, and it correctly puts `submit_ingest_job` on the event-loop thread so anyio's `start_soon` can call `asyncio.get_running_loop()`.

Phase 1's work is preserved byte-identical where required:
- `process_vcf_file` unchanged (sync, transactional BEGIN/COMMIT/ROLLBACK, out-of-txn status updates).
- `DatabaseVersionError` print-to-stderr branch byte-identical (single documented exception to no-print rule).
- `/api/*` router registered BEFORE SPA static mount.
- `copy_with_size_cap` unchanged (INGEST-01 streaming invariant).

---

## VERIFICATION PASSED

*Verified: 2026-04-23*
*Verifier: Claude (gsd-verifier)*
