# Phase 2: Background-Job Primitive - Context

**Gathered:** 2026-04-23
**Status:** Ready for planning
**Mode:** `--auto` (all gray areas resolved to recommended defaults; see `02-DISCUSSION-LOG.md` for full trail)

<domain>
## Phase Boundary

**What this phase delivers:** a lifespan-owned `anyio.create_task_group()` Job Manager replaces FastAPI `BackgroundTasks` for ingest, and the `uploads` row lifecycle becomes crash-safe — orphaned rows from a `kill -9` are always reconciled on the next boot, zero-variant `completed` rows are never a lie, and the raw-upload buffer under `app/data/uploads/` has a bounded lifecycle.

Five observable conditions must hold at the end of this phase (quoted from ROADMAP.md §Phase 2 Success Criteria):

1. Uploading a multi-GB `.vcf.gz` never blocks `/api/variants` or `/api/diagnostics` — the UI stays responsive throughout ingest.
2. Killing the server mid-ingest (`kill -9`) and restarting it moves any `queued`/`processing` row to `failed` with a human-readable `next_steps = "Ingest was interrupted by a server restart. Re-upload to retry."` before any API request is served.
3. Any `completed` upload that somehow has zero variant rows is re-labeled `corrupted` on startup with a clear diagnostic message — the status is never a lie.
4. After an upload transitions to `completed`, the raw file under `app/data/uploads/` is gone (authoritative copy lives in DuckDB). Files for `failed` uploads are retained until a startup TTL cleanup purges them.
5. The raw upload is streamed to `app/data/uploads/<upload_id>_<filename>` without loading the whole file into memory.

**Out of scope this phase (belongs elsewhere):**
- SSE broadcaster + `GET /api/uploads/{id}/events` → **Phase 4** (UI-05, builds on this phase's Job Manager)
- In-memory `publish(upload_id, event)` pub/sub — deferred to **Phase 4** when SSE actually consumes it
- Materialized `density_summary` populated on ingest completion → **Phase 4** (QUERY-04)
- LLM prompt hardening → **Phase 3**
- VCF parser hardening (symbolic ALT, truncated-gzip detection, INFO typing, multi-sample) → **Phase 6**
- Formal pytest/vitest suites → **Phase 5** (Phase 2 verifies the 5 success criteria manually)
- Removing CORS middleware, cache headers → **Phase 4** (PLAT-08, PLAT-09)

</domain>

<decisions>
## Implementation Decisions

### Requirements Anchored (locked by REQUIREMENTS.md — no re-litigation)

- **D-00:** Phase 2 closes REQs INGEST-01, INGEST-03, INGEST-12, PLAT-03, PLAT-04. Each is falsifiable; these five are the only acceptance criteria for this phase.

### Job Manager API Shape (INGEST-03)

- **D-01: New module `app/core/jobs.py` exposes module-level functions backed by a lifespan-captured `anyio.abc.TaskGroup` held in a private module var.** Public API surface:
  - `job_lifespan(app)` — an `@asynccontextmanager` that starts the TaskGroup, captures it in the module-private `_task_group`, yields, and exits (TaskGroup exit waits for in-flight tasks or cancels them cleanly).
  - `submit_ingest_job(upload_id: str, path: Path) -> None` — fire-and-forget. Asserts the task group is active, calls `_task_group.start_soon(_run_ingest, upload_id, path)`.
  - `reconcile_orphaned_uploads() -> None` — startup hook (see D-05).
  - `verify_completed_uploads() -> None` — startup hook (see D-06).
  - `sweep_stale_upload_files(ttl_hours: float | None = None) -> int` — startup hook (see D-08). Returns count of files deleted (for optional logging).
  - `_run_ingest(upload_id: str, path: Path)` — private coroutine that delegates to `anyio.to_thread.run_sync(process_vcf_file, upload_id, path)` (see D-02).

  *Rationale:* Research ARCHITECTURE.md §Pattern 1 recommends this exact shape (module-level singleton captured in lifespan) at ~80 LoC. Class-based DI (`JobManager` bound to `app.state.jobs`) is rejected as ceremony for a single-user tool; `request.app.state.jobs.submit(...)` inside a route adds indirection without portability gain. Module-level functions match the Truth-Layer convention already set by `database.py`.

  *Source:* REQ INGEST-03; SUMMARY.md §Phase 2 ("Delivers: `app/core/jobs.py` with lifespan-owned `anyio.create_task_group()`"); ARCHITECTURE.md §Pattern 1 example.

### CPU Offload Strategy (PLAT-03 / ROADMAP success criterion #1)

- **D-02: `_run_ingest` offloads the sync `process_vcf_file` via `await anyio.to_thread.run_sync(process_vcf_file, upload_id, path)`.** `process_vcf_file` is deliberately **sync** (`def`, not `async def`) because DuckDB's Python driver is sync and the transactional ingest from Phase 1 runs in a tight CPU-bound loop. Awaiting `to_thread.run_sync` inside the anyio task keeps the event loop free for `/api/variants`, `/api/diagnostics`, and `/api/uploads` polls while ingest churns.

  Alternatives rejected:
  - Making `process_vcf_file` `async def` and sprinkling `await anyio.sleep(0)` between batches: invasive rewrite of Phase 1's work with no real benefit — the DuckDB driver call inside each batch is still blocking and `sleep(0)` only yields at the awaited boundary.
  - `ProcessPoolExecutor`: isolates the parse but pickling a DuckDB connection across the process boundary is impossible; would require re-opening the DB in the child. Overkill for single-user scale.
  - `concurrent.futures.ThreadPoolExecutor`: works but `anyio.to_thread.run_sync` is the idiomatic, already-available primitive (anyio is a transitive Starlette dep; see STACK.md).

  *Source:* REQ PLAT-03; ARCHITECTURE.md §Pattern 1 ("`run_in_executor` / `asyncio.to_thread` … use *inside* the task to offload the CPU-ish parsing loop if it's starving the event loop"); SUMMARY.md §Phase 2 ("`anyio.to_thread.run_sync` around CPU-bound parse loop").

### Routes Integration (INGEST-03, INGEST-01)

- **D-03: `app/api/routes.py:58` swaps `background_tasks.add_task(process_vcf_file, upload_id, destination)` → `submit_ingest_job(upload_id, destination)`.** The `BackgroundTasks` parameter is removed from `upload_vcf`'s signature along with its `fastapi.BackgroundTasks` import line. Everything else in the handler (filename validation, `copy_with_size_cap`, `create_upload`) stays untouched — Phase 1's bounded-streaming copy already satisfies INGEST-01's "without loading the whole file into memory" clause, so there is no I/O change; only the scheduler swaps.

  *Source:* REQ INGEST-03 verbatim; ARCHITECTURE.md §Pattern 1 ("routes.upload_vcf … jobs.submit_ingest_job(id, path) — NOT BackgroundTasks"); current code at `app/api/routes.py:5, 37, 58`.

### Lifespan Wiring (PLAT-03, PLAT-04, INGEST-12)

- **D-04: `main.py` lifespan calls, strictly in order:** `initialize_database()` → `reconcile_orphaned_uploads()` → `verify_completed_uploads()` → `sweep_stale_upload_files()` → enter `job_lifespan(app)` context → `yield`. Ordering is load-bearing:
  1. DB must initialize before any query runs (Phase 1's `DatabaseVersionError` still gates everything).
  2. Reconcile orphans **before** accepting traffic so success criterion #2 ("before any API request is served") holds literally.
  3. Verify completed-with-zero-variants next — consumes the post-reconcile state, tags corruptions before anyone queries them.
  4. Sweep stale upload files — does not block correctness but bounds disk use; runs once per boot so disk pressure surfaces visibly (no silent forever-growth).
  5. Enter TaskGroup last — only now can `submit_ingest_job` be called safely. `await submit_ingest_job(...)` from a route before this point would trip the assert.

  If any of steps 2–4 raises, the lifespan propagates the exception upward and the server does not start. `logger.exception(...)` lines are emitted inside each step before re-raising so the operator sees what failed.

  *Source:* REQs PLAT-03, PLAT-04, INGEST-12; ROADMAP success criteria #2, #3, #4; ARCHITECTURE.md §Pattern 6 example.

### Orphan Reconciliation (PLAT-03)

- **D-05: `reconcile_orphaned_uploads()` issues one SQL statement:**
  ```sql
  UPDATE uploads
     SET status = 'failed',
         error_message = 'Ingest interrupted by server restart.',
         next_steps = 'Ingest was interrupted by a server restart. Re-upload to retry.'
   WHERE status IN ('queued', 'processing')
  ```
  Runs inside a short-lived connection. No per-row Python loop — one atomic update covers both states in any volume. Logs `logger.info("Reconciled N orphaned uploads to failed")` when `N > 0`, silent when `N = 0`. The exact `next_steps` string is quoted verbatim from REQ PLAT-03.

  *Rationale:* the verbatim `next_steps` text is fixture-testable in Phase 5. Refusing to also call out an "interrupt diagnosis" is deliberate — PLAT-03 specifies one exact string.

  *Source:* REQ PLAT-03 verbatim; ARCHITECTURE.md §Pattern 6 example (amended to SQL-only, no file deletion here — that's D-07's turf).

### Completed-With-Zero-Variants Verification (PLAT-04)

- **D-06: `verify_completed_uploads()` runs one SQL left-anti-join to find `completed` uploads whose `variants` count is zero:**
  ```sql
  UPDATE uploads
     SET status = 'corrupted',
         error_message = 'Upload marked completed but no variant rows exist — possible crash between COMMIT and status update.',
         next_steps = 'Re-upload the file to rebuild the variant table for this upload.'
   WHERE status = 'completed'
     AND upload_id NOT IN (SELECT DISTINCT upload_id FROM variants)
  ```
  Runs once at startup. The `corrupted` status value is added to the documented set of valid statuses in code comments in `app/core/database.py` but requires no schema change (the `status` column is already `TEXT`, unconstrained). Logs `logger.warning("Marked N completed uploads as corrupted")` when `N > 0`.

  *Rationale:* the left-anti-join is O(completed_uploads × log(distinct upload_ids_in_variants)) which is effectively instant for the single-user scale. A `LEFT JOIN … WHERE v.upload_id IS NULL` formulation would also work; `NOT IN (SELECT DISTINCT ...)` reads more obviously in SQL review. Either formulation is Claude's Discretion — the SQL shape is not load-bearing.

  *Source:* REQ PLAT-04; ROADMAP success criterion #3; SUMMARY.md §Phase 2 + Pitfall 16 ("startup verification that each `completed` upload has ≥1 variant row").

### Raw-Upload Cleanup on Completion (INGEST-12 / ROADMAP success criterion #4)

- **D-07: The ingest coroutine `_run_ingest` deletes `app/data/uploads/<upload_id>_<filename>` after `process_vcf_file` returns without exception.** Implementation: `path.unlink(missing_ok=True)` in the `_run_ingest` coroutine's success branch, *after* `to_thread.run_sync` returns but *before* the coroutine exits. On exception (propagated from `process_vcf_file`), the raw file is **kept** — D-08's TTL sweep picks it up.

  The delete happens in the Job Manager, not inside `process_vcf_file`, because:
  1. `process_vcf_file`'s contract is "write variants transactionally" — file lifecycle is out of its concern.
  2. The Job Manager is where Pattern 6 (raw vs. canonical lifecycle separation) belongs per research.
  3. Keeps the `unlink` off the hot thread that `to_thread.run_sync` owns — the event loop gets the unlink back quickly.

  Logs `logger.info("Deleted raw upload for %s", _safe_relative(path))` on success. Swallows `OSError` with `logger.warning(...)` — an unlink failure must not fail a successful ingest (the DB copy is already authoritative).

  *Source:* REQ INGEST-12 verbatim; ROADMAP success criterion #4; ARCHITECTURE.md §Pattern 6; SUMMARY.md §Phase 2 ("uploads directory cleanup on `completed`").

### Stale-File TTL Sweep for `failed` Uploads (INGEST-12)

- **D-08: `sweep_stale_upload_files(ttl_hours: float | None = None)` deletes files under `app/data/uploads/` whose on-disk `mtime` is older than `ttl_hours` (default 24).** Files corresponding to uploads with `status = 'completed'` should be absent already (D-07), so this primarily catches `failed` files that exceeded the retention window plus any stray orphans (e.g., the raw file was written but `create_upload` failed in between).

  **TTL configuration:**
  - Constant lives in `app/core/config.py`: `UPLOAD_RETENTION_HOURS = 24`.
  - Optional env var `HELIXARCHIVE_UPLOAD_RETENTION_HOURS` overrides it (parsed via `float(os.environ.get(...))` with a `try/except ValueError` falling back to the default; on fallback logs `logger.warning(...)`).
  - Callers can pass `ttl_hours=` to force a value (used by tests in Phase 5; passing `0` means "delete everything").

  **Algorithm:**
  ```python
  now_ts = time.time()
  cutoff = now_ts - ttl_hours * 3600
  for path in UPLOAD_DIR.glob("*"):
      if path.is_file() and path.stat().st_mtime < cutoff:
          path.unlink(missing_ok=True)
  ```
  Startup-only (no background sweep). Logs one summary line: `logger.info("TTL sweep deleted N stale upload(s)")` when `N > 0`.

  *Rationale:* research ARCHITECTURE.md §Pattern 6 suggests "a TTL cleanup on startup for anything older than 24 hours." 24h is the ROADMAP-referenced default; env var lets the Phase 5 test use a 0-hour TTL. Startup-only sweep keeps operational surface minimal — a background scheduler would be second machinery for a problem that only manifests across restarts.

  *Source:* REQ INGEST-12 ("Files for `failed` uploads are retained until a startup TTL cleanup purges them"); ROADMAP success criterion #4; ARCHITECTURE.md §Pattern 6.

### Raw-Upload Path Discovery (no schema change)

- **D-09: Path discovery for cleanup uses `UPLOAD_DIR.glob(f"{upload_id}_*")` — no schema change.** The existing on-disk convention `<upload_id>_<filename>` (established in Phase 1 at `app/api/routes.py:50`) guarantees uniqueness because `upload_id` is a UUID4. The `uploads` table does **not** gain a `file_path` column in this phase.

  Uses:
  - D-07 (per-upload delete on completion) receives the `path` argument directly from `submit_ingest_job(upload_id, path)` — no glob needed; the caller passes the value the route computed.
  - D-08 (TTL sweep) globs everything under `UPLOAD_DIR` and filters by mtime — upload_id is not needed.

  Alternatives rejected:
  - Adding `file_path TEXT` to `uploads`: schema change for one column that's fully derivable. Would require a migration step even though the change is backward-compatible (`ALTER TABLE ... ADD COLUMN` is fine for DuckDB; the issue is the dev-ergonomics principle of "don't add state you don't need").
  - In-memory `dict[upload_id, Path]`: lost on restart — fails exactly the crash-safe scenario this phase is about.

  *Rationale:* minimizes blast radius of Phase 2 changes and respects the "no schema change unless required" posture from Phase 1's D-15.

### Fire-and-Forget Submit (INGEST-03)

- **D-10: `submit_ingest_job(upload_id, path)` returns `None`; no task handle, no cancellation, no await.** Status visibility lives in the `uploads` row (`get_upload(upload_id)`) — callers poll or subscribe (Phase 4's SSE). A hypothetical `cancel_job(upload_id)` is deferred because the user-visible behavior "cancel an in-flight ingest" is not in v1 scope (REQUIREMENTS.md has no such REQ).

  The function is `def`, not `async def`, because it does no awaiting — `start_soon` is synchronous on a TaskGroup (adds the coroutine to the group and returns). This lets `upload_vcf` (a sync route) call it without `await` or explicit event-loop juggling.

  *Source:* REQ INGEST-03; ARCHITECTURE.md §Pattern 1 example; FastAPI's documentation of `TaskGroup.start_soon` (sync).

### SSE Publish Stub (explicitly deferred)

- **D-11: No `publish(upload_id, event)` function in `jobs.py` this phase.** Phase 4 (`ROADMAP.md §Phase 4`) delivers the SSE endpoint *and* the broadcaster (`app/api/events.py`) *and* the ingest code that calls `publish(...)` at batch milestones. Adding a stub in Phase 2 would create API surface Phase 4 may reshape; cleaner to let Phase 4 introduce it atomically.

  If Phase 4 discovers it needs ingest-side callsites (batch completion hook), those callsites live in `app/core/vcf_parser.py`'s batch loop — that's where progress events originate. Phase 2 leaves the parser untouched.

  *Source:* ROADMAP §Phase 4 ("SSE progress endpoint"); SUMMARY.md explicit phase boundary ("SSE is ≤50 LoC with `sse-starlette`" — a Phase 4 line item, not Phase 2).

### Logger Conventions

- **D-12: `app/core/jobs.py` uses `logger = logging.getLogger(__name__)` per module convention.** Log lines:
  - `logger.info("Submitted ingest job for %s", upload_id)` on `submit_ingest_job`.
  - `logger.info("Reconciled %d orphaned uploads to failed", n)` when `n > 0` in `reconcile_orphaned_uploads`.
  - `logger.warning("Marked %d completed uploads as corrupted", n)` when `n > 0` in `verify_completed_uploads`.
  - `logger.info("TTL sweep deleted %d stale upload(s)", n)` when `n > 0` in `sweep_stale_upload_files`.
  - `logger.info("Deleted raw upload for %s", _safe_relative(path))` in the success path of `_run_ingest`.
  - `logger.warning("Failed to delete raw upload %s: %s", _safe_relative(path), exc)` on unlink exception.
  - `logger.exception("Ingest job crashed for %s", upload_id)` if `process_vcf_file` raises (outside its own status-update path — this is a Job-Manager-observed crash, not a parse error).

  No `print` statements. `_safe_relative(path)` reuses the helper pattern from `app/core/vcf_parser.py:48-52` — rewrites paths via `Path.relative_to(DATA_DIR)` before logging, matching Pitfall 10 (path-leak hygiene; the full PLAT-10 wiring is Phase 6's job but the convention is already established in Phase 1).

  *Source:* CONVENTIONS.md — "`logger = logging.getLogger(__name__)` per module", "no `print` in backend source"; REQ PLAT-06 (formal wiring in Phase 6).

### Claude's Discretion

Left open for the planner / executor — each is a technical choice that does not affect success criteria:

- **Exact SQL formulation for D-06** — `NOT IN (SELECT DISTINCT ...)` vs. `LEFT JOIN … WHERE v.upload_id IS NULL`. Both hit the same plan on DuckDB; choose whichever reads cleaner in review.
- **Whether `sweep_stale_upload_files` reports path relative or absolute in its summary log line** — the summary only mentions count (`N stale uploads`), not paths, so the question only matters if the planner opts for per-file log lines. Prefer the count-only summary.
- **Whether `_run_ingest` catches the `process_vcf_file` exception and logs, or lets it propagate to the TaskGroup** — TaskGroup aggregates exceptions cleanly at shutdown; catching-and-logging inside the coroutine loses the stack trace. Research leans "catch and `logger.exception`" so the server keeps running and other ingest jobs aren't cancelled. Either way, `process_vcf_file` itself has already written the `failed` status via its internal `except` (Phase 1's D-04 gives us this for free) — the Job Manager's catch is purely for logging.
- **Whether the TaskGroup uses `anyio.create_task_group()` or the `start_blocking_portal()` helper** — research example uses `create_task_group()` directly; either works.
- **Default thread pool size for `anyio.to_thread`** — anyio's default (usually `min(32, os.cpu_count() + 4)`) is fine for single-user single-ingest load. No override needed.
- **Whether `jobs.py` exports a `get_task_group()` accessor for test introspection** — Phase 5 (tests) can decide; Phase 2 does not need it.

### Folded Todos

None — `gsd-tools list-todos` returned zero pending todos.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase-level source of truth
- `.planning/ROADMAP.md` §Phase 2 — goal, success criteria, requirements list, plan target (2 plans).
- `.planning/REQUIREMENTS.md` — INGEST-01, INGEST-03, INGEST-12, PLAT-03, PLAT-04 (the 5 REQs for this phase).
- `.planning/PROJECT.md` — Core Value ("deterministic correctness first"), Constraints, Key Decisions table.
- `.planning/STATE.md` — current progress; Phase 1 complete, Phase 2 is next.

### Phase 1 context (what we build on)
- `.planning/phases/01-truth-layer-correctness/01-CONTEXT.md` — transactional ingest design (D-04 through D-06 there): `process_vcf_file` is sync, uses one long-lived connection, status writes on separate short-lived conn. **Phase 2 does not alter any of this.**
- `.planning/phases/01-truth-layer-correctness/01-VERIFICATION.md` — Phase 1 exit verification; establishes the ingest path that Phase 2's Job Manager drives.

### Research (prescriptive verdicts for this phase)
- `.planning/research/SUMMARY.md` §Phase 2 — rationale ("`BackgroundTasks` is tied to request scope and silently swallows exceptions"); deliverables list; addresses M6 + M2.
- `.planning/research/ARCHITECTURE.md` §Pattern 1 — **primary reference.** Lifespan-owned `anyio.create_task_group()`, `anyio.to_thread.run_sync` offload, example code in §Example block (~lines 152–174). Verdict table on `BackgroundTasks` vs. alternatives.
- `.planning/research/ARCHITECTURE.md` §Pattern 6 — raw artifact ≠ canonical row; separate lifecycles; crash recovery at startup; 24h TTL recommendation; example code for `reconcile_orphaned_uploads()` (~lines 374–388).
- `.planning/research/ARCHITECTURE.md` §Anti-Pattern 1 — `BackgroundTasks` failure modes documented (request-scope cancellation, `UploadFile` closure bug, no persistence, event-loop starvation).
- `.planning/research/PITFALLS.md` §Pitfall 16 — "completed ≠ durable"; startup verification that each `completed` upload has ≥1 variant row → Phase 2 closure.

### Codebase (what exists today; what must change)
- `.planning/codebase/CONCERNS.md` §M2 — uploads directory grows forever (closed by D-07 + D-08).
- `.planning/codebase/CONCERNS.md` §M6 — no cleanup of stale `processing` rows on restart (closed by D-05).
- `.planning/codebase/ARCHITECTURE.md` — layered-monolith boundary; Truth↔Explanation invariant still in force (Phase 2 does not touch `app/core/ai.py`).
- `.planning/codebase/STRUCTURE.md` §`app/api/` and §`app/core/` — file-level map; confirms `jobs.py` is the only new file this phase.
- `.planning/codebase/CONVENTIONS.md` — no-`print`, `logger = logging.getLogger(__name__)` per module, `Path.relative_to(DATA_DIR)` before logging paths, `dict[str, Any]` return types.
- `.planning/codebase/STACK.md` — confirms `anyio` is already present as a Starlette transitive dep; no new `requirements.txt` entry needed.

### Spec (authoritative for scope boundaries)
- `genown_initial_scope.md` §2 — tech stack lock; "single-process `python main.py`" delivery target (rules out ARQ / Celery / Redis).
- `genown_initial_scope.md` §4 — file layout (`app/core/jobs.py` fits cleanly).

### Existing code to modify (primary edit surface)
- `app/api/routes.py:5,18,34-59` — swap `BackgroundTasks` import + parameter + `.add_task(...)` call for `submit_ingest_job(...)`.
- `app/core/vcf_parser.py` — **no changes.** `process_vcf_file` stays sync; Job Manager owns the async boundary.
- `app/core/database.py` — **no schema changes.** The `corrupted` status value is a new enum on the existing `status` TEXT column; document in a comment near `create_upload`.
- `app/core/config.py` — add `UPLOAD_RETENTION_HOURS = 24` constant + `HELIXARCHIVE_UPLOAD_RETENTION_HOURS` env-var parse helper.
- `main.py:18-28` lifespan — extend to call `reconcile_orphaned_uploads()`, `verify_completed_uploads()`, `sweep_stale_upload_files()` in order, then enter `job_lifespan(app)` around the existing `yield`.

### New code (single new file this phase)
- `app/core/jobs.py` — target ≤ 100 LoC; contains everything in D-01's public API + `_run_ingest` private coroutine + `_task_group` module var. No imports from `app/core/ai.py` (Truth↔Explanation invariant holds trivially since we're on the Truth side).

### External specs (consult as needed)
- AnyIO docs — `create_task_group()`, `TaskGroup.start_soon`, `to_thread.run_sync`. Current version ships with Starlette; `anyio>=4.0` API shape is what FastAPI pins.
- FastAPI lifespan docs — `@asynccontextmanager`, nested contexts (how `job_lifespan` composes with the existing `lifespan`).
- DuckDB SQL — `NOT IN (SELECT DISTINCT ...)` vs. `LEFT JOIN` semantics for D-06 formulation.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets

- **`get_connection()` context manager** (`app/core/database.py`): reuse for the two startup-reconciliation functions (D-05, D-06) and for any reads the Job Manager performs. Matches Phase 1 D-06's "status writes on short-lived conn" pattern.
- **`_safe_relative(path)`** (`app/core/vcf_parser.py:48-52`): copy the helper into `jobs.py` or import it — rewrites absolute paths via `relative_to(DATA_DIR)` before logging. Phase 6's PLAT-10 will codify this project-wide; Phase 2 uses the existing pattern.
- **`create_upload`, `update_upload_status`, `get_upload`, `list_uploads`** (`app/core/database.py`): all unchanged. The `status` TEXT column accepts `corrupted` without any DDL change.
- **`process_vcf_file(upload_id, path, annotator=None, batch_size=1000)`** (`app/core/vcf_parser.py:55-147`): sync function. Phase 2 calls it via `anyio.to_thread.run_sync`. Its internal try/except already writes `status='failed'` on parse errors — Job Manager adds only a log line, doesn't duplicate the status write.
- **`MAX_UPLOAD_BYTES`** (`app/core/config.py`): Phase 2 adds `UPLOAD_RETENTION_HOURS` next to it — same file, same pattern (constant + env override).
- **Lifespan `@asynccontextmanager`** (`main.py:18-28`): already in place from Phase 1 for `DatabaseVersionError`. Phase 2 nests `job_lifespan(app)` around the existing `yield` — the `initialize_database()` path stays, new pre-yield calls slot in after it.

### Established Patterns

- **Connection-per-call for short-lived writes** (Phase 1 D-06): D-05 and D-06 follow this pattern — one `get_connection()` context per startup call, not a shared long-lived connection.
- **Long-lived connection for variant ingest** (Phase 1 D-04): preserved unchanged. Job Manager never opens a DuckDB connection itself — it only submits jobs that do.
- **Sync `def` DAL functions** (Phase 1): `jobs.py` uses sync `def` for `submit_ingest_job`, `reconcile_orphaned_uploads`, `verify_completed_uploads`, `sweep_stale_upload_files`. The async surface (`_run_ingest`, `job_lifespan`) is confined to the Job Manager's internal lifecycle.
- **Private module vars for singletons** (Phase 1 pattern for `_connection` in the transactional path): `_task_group: anyio.abc.TaskGroup | None = None` follows the same naming.
- **No `pydantic` models** (CONVENTIONS.md): Job Manager's data model lives in the `uploads` table; no API types are added this phase (SSE event schema is Phase 4's).
- **UUID filename prefix on disk** (Phase 1 at `routes.py:50`): guarantees `<upload_id>_*` globs to exactly one file. D-09 relies on this invariant.

### Integration Points

- **`main.py:17-28` lifespan** — primary wiring site. The four new calls (reconcile, verify, sweep, enter job_lifespan) slot between `initialize_database()` and the `yield`.
- **`app/api/routes.py:34-59` `upload_vcf`** — single change: remove `BackgroundTasks` import + parameter, swap `.add_task(...)` → `submit_ingest_job(...)`. The rest of the handler is unchanged.
- **No frontend changes.** Phase 2 is pure backend. The UI's 3s polling of `/api/uploads/{id}` already surfaces `queued` → `processing` → `completed`/`failed`/`corrupted` states via the unchanged `status` field. The new `corrupted` value will render as-is in the existing Diagnostics tab's error-card list (since the diagnostics view filters on `status == 'failed'` today, `corrupted` rows will **not** appear there — Phase 4 or Phase 6 can decide whether to extend the filter; Phase 2 leaves that alone).

### What NOT to touch in Phase 2

- `app/core/ai.py` — locked boundary, do not import; Phase 3 work.
- `app/core/annotators.py` — registry refactor is Phase 5.
- `app/core/vcf_parser.py` — Phase 1's transactional ingest is complete; do not refactor. Phase 6 hardens the parser for symbolic ALT / multi-sample / gzip truncation; Phase 2 does not.
- `app/web/src/*` — no UI changes. SSE hook is Phase 4; `corrupted`-status UI surfacing is deferred to Phase 4 or 6.
- CORS middleware removal — Phase 4 work (`PLAT-08`), not here.
- `app/core/upload.py`'s `copy_with_size_cap` — Phase 1's bounded copy already satisfies INGEST-01's memory-safety clause; no change.

### Current vs. Target State (Phase 2 diff summary)

| Surface | Current (Phase 1 end) | Target (Phase 2 end) |
|---------|-----------------------|----------------------|
| Ingest scheduler | `BackgroundTasks.add_task` in route | `submit_ingest_job` via lifespan `anyio.TaskGroup` |
| Startup reconciliation | None — `queued`/`processing` rows survive forever | `reconcile_orphaned_uploads()` runs in lifespan |
| Completed-row integrity check | None — zero-variant `completed` rows possible | `verify_completed_uploads()` re-labels to `corrupted` |
| Raw file lifecycle | Kept forever under `app/data/uploads/` | Deleted on `completed`; TTL-swept on `failed` |
| `app/data/uploads/` disk pressure | Unbounded | Bounded by 24h-TTL + success-delete |
| New module | — | `app/core/jobs.py` |
| Schema changes | — | None |
| `app/core/vcf_parser.py` | Transactional, sync `process_vcf_file` | Unchanged |
| Routes | `upload_vcf` takes `BackgroundTasks` | `upload_vcf` takes only `file` |
| Event loop blocking during large ingest | Potential — `BackgroundTasks` runs in event loop | Offloaded via `anyio.to_thread.run_sync` |

</code_context>

<specifics>
## Specific Ideas

- **The `next_steps` text for orphan reconciliation is quoted verbatim from REQ PLAT-03:** `"Ingest was interrupted by a server restart. Re-upload to retry."` — do not reword. Phase 5's test asserts exact-string equality.
- **The `error_message` / `next_steps` copy for `corrupted`-status uploads** should read like a diagnostic, not a user-action prompt: `error_message = "Upload marked completed but no variant rows exist — possible crash between COMMIT and status update."`, `next_steps = "Re-upload the file to rebuild the variant table for this upload."` The `next_steps` stays user-actionable; the `error_message` tells the on-call operator (in this case, the operator reading their own logs) what *probably* happened.
- **Log messages prefer `%s`-style formatting (`logger.info("... %s", path)`) not f-strings** — matches Python logging best practice (lazy formatting + structured log parsers).
- **The 2-plan target from ROADMAP** (`TBD (target 2: jobs.py + lifespan wiring; reconciliation + uploads cleanup + TTL)`) remains the planning target. Plan boundaries suggested:
  - **02-01**: `app/core/jobs.py` module (task group + `submit_ingest_job` + `_run_ingest` + `sweep_stale_upload_files`) + `app/core/config.py` TTL constant + `main.py` lifespan wiring for `job_lifespan` and sweep.
  - **02-02**: `reconcile_orphaned_uploads()` + `verify_completed_uploads()` + `main.py` lifespan wiring for them + `app/api/routes.py` swap from `BackgroundTasks` to `submit_ingest_job`.
  - Either plan order is valid (Plan 02-01 landable first means a functioning but un-reconciled Job Manager; Plan 02-02 after that adds the safety checks). The planner may swap if dependency analysis favors the reverse.
- **No new runtime dependencies.** `anyio` is already a transitive dep of Starlette. `requirements.txt` is unchanged this phase.

</specifics>

<deferred>
## Deferred Ideas

- **SSE broadcaster (`publish(upload_id, event)`) and `GET /api/uploads/{id}/events` endpoint** — deferred to Phase 4 per ROADMAP. Phase 2 delivers the Job Manager primitive; Phase 4 delivers the client-facing stream on top of it.
- **In-UI surfacing of `corrupted` status** — the Diagnostics error-card list currently filters `status == 'failed'`. Extending it to also show `corrupted` is a UI change that belongs with UI-10 (error-envelope polish) in Phase 6, or with the SSE-driven Diagnostics refresh in Phase 4.
- **Cancellable ingest (`cancel_job(upload_id)`)** — no REQ covers it; a v1 hobbyist tool does not need "cancel the in-flight upload" plumbing. Revisit if V2 scope introduces "abort running ingest" as a feature.
- **Background sweep scheduler** (periodic, not startup-only) — ruled out for Phase 2. If disk pressure becomes observable during a single server session with many rapid `failed` uploads, a future phase can add it; startup-only is enough for the single-user model.
- **Schema change to add `file_path` column to `uploads`** — rejected by D-09. If a future phase needs to track non-`<upload_id>_*`-named files (e.g., user-specified upload paths), revisit then.
- **Multi-file batch upload** — one upload per `POST /api/uploads` stays. Batch-upload plumbing is out of v1 scope.
- **Persistent job queue across restarts** — the job state *already* persists in the `uploads` table; reconciliation converts in-flight rows to `failed` on restart (the only honest resumption policy when the server died mid-parse, per REQ PLAT-03's "Re-upload to retry"). True resumable ingest (picking up where a parse left off) would require line-offset bookmarking in the upload row — not in v1 and unlikely ever given the idempotent-DELETE retry model.

</deferred>

---

*Phase: 02-background-job-primitive*
*Context gathered: 2026-04-23*
*Mode: --auto (all 9 gray areas auto-resolved to recommended defaults; see 02-DISCUSSION-LOG.md for the full trail)*
