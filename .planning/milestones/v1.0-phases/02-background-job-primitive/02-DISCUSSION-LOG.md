# Phase 2: Background-Job Primitive - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-04-23
**Phase:** 02-background-job-primitive
**Mode:** `--auto` (all gray areas auto-selected to recommended defaults)
**Areas discussed:** Job Manager API shape; CPU offload strategy; Startup reconciliation structure; Raw-upload path discovery; Failed-upload retention / TTL; Corruption-detection strategy; Submit handle semantics; SSE publish stub; Test scope.

---

## Job Manager API Shape

| Option | Description | Selected |
|--------|-------------|----------|
| Module-level functions in `app/core/jobs.py` with lifespan-captured `_task_group` | Matches research ARCHITECTURE.md §Pattern 1 example verbatim; ~80 LoC target; no DI ceremony | ✓ (recommended) |
| `JobManager` class bound to `app.state.jobs` | Cleaner testability; route access via `Request.app.state.jobs.submit(...)` | |
| Global singleton with registration hook | More ceremony; no clear gain at single-user scale | |

**User's choice:** Module-level functions with lifespan-captured singleton (auto-selected recommended).
**Notes:** Consistent with the existing Truth-Layer convention (`database.py` is module-level functions). Phase 1's D-06 pattern (sync `def` DAL functions) extends here. See D-01.

---

## CPU Offload Strategy

| Option | Description | Selected |
|--------|-------------|----------|
| `anyio.to_thread.run_sync(process_vcf_file, ...)` inside the task | Least invasive; keeps `process_vcf_file` sync (DuckDB driver is sync); zero refactor risk to Phase 1 | ✓ (recommended) |
| Rewrite `process_vcf_file` as `async def` + `await anyio.sleep(0)` between batches | Native async but re-does Phase 1's work for no real win | |
| `ProcessPoolExecutor` | Isolates parse but DuckDB connection doesn't pickle across process boundary | |

**User's choice:** `anyio.to_thread.run_sync` offload inside the task (auto-selected recommended).
**Notes:** Research ARCHITECTURE.md §Pattern 1 explicitly recommends this. `anyio` is already a Starlette transitive dep — zero requirements.txt change. See D-02.

---

## Startup Reconciliation Structure

| Option | Description | Selected |
|--------|-------------|----------|
| Two separate functions: `reconcile_orphaned_uploads()` + `verify_completed_uploads()`, called sequentially in lifespan | Small, testable, one function per success criterion | ✓ (recommended) |
| Single `reconcile_all()` function covering both transitions | Fewer call sites but conflates two distinct invariants | |
| Delay reconciliation to first request | Defeats success criterion #2 ("before any API request is served") | |

**User's choice:** Two separate functions (auto-selected recommended).
**Notes:** Success criteria #2 and #3 are different invariants; one function each makes Phase 5's test suite cleaner (each test targets one function). See D-05, D-06.

---

## Raw-Upload Path Discovery

| Option | Description | Selected |
|--------|-------------|----------|
| Glob `UPLOAD_DIR / f"{upload_id}_*"` (derived from on-disk convention) | No schema change; UUID prefix guarantees uniqueness | ✓ (recommended) |
| Add `file_path TEXT` column to `uploads` | Explicit but requires schema change for something fully derivable | |
| In-memory `dict[upload_id, Path]` | Lost on restart — fails exactly the crash-safe scenario this phase addresses | |

**User's choice:** Glob by upload_id prefix (auto-selected recommended).
**Notes:** Honors Phase 1's "no schema change unless required" posture. See D-09.

---

## Failed-Upload Retention / TTL

| Option | Description | Selected |
|--------|-------------|----------|
| Keep raw file on `failed`; 24h startup TTL sweep (env-overridable) | Matches ROADMAP success criterion #4 exactly ("Files for `failed` uploads are retained until a startup TTL cleanup purges them") | ✓ (recommended) |
| Delete raw file on `failed` immediately — no retention | Contradicts ROADMAP success criterion #4 | |
| Keep forever — no TTL | Contradicts CONCERNS §M2 | |

**User's choice:** Keep on `failed` + 24h startup TTL sweep with env override (auto-selected recommended).
**Notes:** Research ARCHITECTURE.md §Pattern 6 recommends "a TTL cleanup on startup for anything older than 24 hours." Env var `HELIXARCHIVE_UPLOAD_RETENTION_HOURS` lets Phase 5's test pass 0-hour TTL. See D-08.

---

## Corruption-Detection Strategy (PLAT-04)

| Option | Description | Selected |
|--------|-------------|----------|
| Single SQL left-anti-join: find `completed` uploads with zero variant rows → set status `corrupted` + diagnostic message | O(completed_uploads × log(distinct upload_ids_in_variants)); matches Pitfall 16 verbatim | ✓ (recommended) |
| Per-upload COUNT(*) in a Python loop | Correct but unnecessarily expensive (N+1) | |
| Skip — rely on user re-upload if they notice | Violates PLAT-04 | |

**User's choice:** Single SQL left-anti-join (auto-selected recommended).
**Notes:** Exact SQL shape (`NOT IN (SELECT DISTINCT ...)` vs. `LEFT JOIN WHERE IS NULL`) is Claude's Discretion. See D-06.

---

## Submit Handle Semantics

| Option | Description | Selected |
|--------|-------------|----------|
| Fire-and-forget: `submit_ingest_job(upload_id, path) -> None`; status lives in `uploads` row | Matches research §Pattern 1; no cancellation machinery needed at single-user scale | ✓ (recommended) |
| Return `anyio.abc.Task` handle for await/cancel | No REQ requires cancel; route is sync and can't `await` without refactor | |
| Return an ID that callers can poll | Reinvents the existing `upload_id` that's already polled | |

**User's choice:** Fire-and-forget (auto-selected recommended).
**Notes:** `submit_ingest_job` is `def`, not `async def`, because `TaskGroup.start_soon` is synchronous — lets the sync `upload_vcf` route call it without refactor. See D-10.

---

## SSE Publish Stub

| Option | Description | Selected |
|--------|-------------|----------|
| Do not add `publish(upload_id, event)` stub this phase — Phase 4 introduces the broadcaster atomically | Keeps Phase 2 scope tight; avoids API surface Phase 4 may reshape | ✓ (recommended) |
| Add a no-op stub now; Phase 4 wires it | Creates one callsite that Phase 4 may have to touch anyway | |
| Full in-memory queue broadcaster now | Phase 4's explicit scope per ROADMAP; duplicating here causes Phase 4 rework | |

**User's choice:** Defer to Phase 4 (auto-selected recommended).
**Notes:** ROADMAP §Phase 4 explicitly delivers the SSE endpoint and broadcaster together. Ingest-side callsites for batch-progress `publish` will live in `app/core/vcf_parser.py` when Phase 4 adds them. See D-11.

---

## Test Scope for Phase 2

| Option | Description | Selected |
|--------|-------------|----------|
| Manual verification via the 5 success criteria; formal tests deferred to Phase 5 | Matches ROADMAP's explicit phase-ordering rule — Phase 5 owns the suite | ✓ (recommended) |
| Add minimal pytest tests now for reconciliation + cleanup | Duplicates Phase 5 work; blurs phase boundaries | |
| Add a smoke test that programmatically starts the app lifespan | Larger test-infra lift than Phase 2's scope; defer to Phase 5 | |

**User's choice:** Manual verification only (auto-selected recommended).
**Notes:** Phase 5's TEST-02 and TEST-03 explicitly cover the DAL + API-via-TestClient tests that Phase 2's functions will need. Phase 5 reads this CONTEXT.md's canonical_refs to know which paths to exercise.

---

## Claude's Discretion

Left open for the planner / executor:

- Exact SQL formulation for D-06 (`NOT IN (SELECT DISTINCT ...)` vs. `LEFT JOIN ... WHERE IS NULL`) — semantically equivalent on DuckDB.
- Whether `_run_ingest` catches the `process_vcf_file` exception and logs, or lets the TaskGroup aggregate it — research leans "catch and `logger.exception`" so other ingest jobs aren't cancelled by one failure.
- Whether to import `_safe_relative` from `vcf_parser.py` or inline the 4-line helper — either respects Pitfall 10 path-leak hygiene.
- Plan ordering (infrastructure-first vs. correctness-first) — the dependency graph is bidirectional; either is valid.
- Default thread pool size for `anyio.to_thread` — anyio's default is fine.

---

## Deferred Ideas (noted for future phases)

- SSE broadcaster + `GET /api/uploads/{id}/events` endpoint → Phase 4.
- In-UI surfacing of `corrupted` status in Diagnostics error-card list → Phase 4 or Phase 6.
- `cancel_job(upload_id)` API → not in v1; possible V2 consideration.
- Background (non-startup) sweep scheduler for stale upload files → revisit if needed.
- `file_path` column on `uploads` table → rejected by D-09; revisit only if non-conventional file naming enters scope.
- Multi-file batch upload → out of v1 scope.
- Resumable ingest (line-offset bookmarking) → not in v1; "Re-upload to retry" is the honest policy.
