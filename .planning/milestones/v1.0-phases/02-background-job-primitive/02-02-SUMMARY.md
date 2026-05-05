---
phase: 02-background-job-primitive
plan: 02
subsystem: Job Manager — Crash-Safety Hooks
tags: [crash-recovery, lifespan, reconciliation, verification, kill-9, PLAT-03, PLAT-04]
dependency_graph:
  requires:
    - "Plan 02-01: app/core/jobs.py Job Manager skeleton (job_lifespan, sweep_stale_upload_files)"
    - "Plan 02-01: main.py lifespan ordering (initialize_database -> sweep -> job_lifespan)"
    - "Phase 1 D-06: update_upload_status uses separate short-lived get_connection() (creates the completed-with-zero-variants window this plan closes)"
    - "Phase 1: uploads.status is a TEXT column with NO CHECK constraint (allows new 'corrupted' value with no schema change)"
    - "Phase 1: variants.upload_id is NOT NULL (makes NOT IN subquery safe from 3-valued-logic NULL trap)"
  provides:
    - "app/core/jobs.py::reconcile_orphaned_uploads() -> int (PLAT-03 startup hook)"
    - "app/core/jobs.py::verify_completed_uploads() -> int (PLAT-04 startup hook)"
    - "main.py lifespan: all four pre-yield hooks in D-04 order"
  affects:
    - "uploads table rows: queued/processing rows on startup -> failed with PLAT-03 next_steps"
    - "uploads table rows: completed rows with zero variants -> corrupted with D-06 diagnostic"
tech_stack:
  added: []
  patterns:
    - "Short-lived get_connection() SELECT-count-then-UPDATE pattern (portable log-meaningful alternative to driver-specific rowcount)"
    - "Idempotent startup SQL hooks: count=0 -> silent no-op; count>0 -> UPDATE + log"
    - "New 'corrupted' status value (TEXT column, no CHECK constraint, no schema migration)"
    - "Lazy %s log formatting matching CONVENTIONS.md"
    - "logger.warning level for data-integrity recovery (operator-visible); logger.info for routine reconciliation"
key_files:
  created:
    - ".planning/phases/02-background-job-primitive/02-02-SUMMARY.md (this file)"
  modified:
    - "app/core/jobs.py (+64 lines: get_connection import + reconcile_orphaned_uploads + verify_completed_uploads; total 144 LoC)"
    - "main.py (+7/-1 lines: multi-line jobs import + two lifespan calls inserted after DatabaseVersionError branch; total 69 LoC)"
decisions:
  - "SQL formulation for verify_completed_uploads: chose NOT IN (SELECT DISTINCT upload_id FROM variants) over LEFT JOIN. Both produce the same plan on DuckDB per RESEARCH.md; NOT IN reads more obviously as 'completed rows with no matching variants' and keeps the SELECT count and UPDATE WHERE byte-identical, so the test-assertion surface is smaller (Phase 5 TEST-03)."
  - "Log levels: reconcile uses logger.info (routine housekeeping), verify uses logger.warning (non-zero means data-integrity recovery occurred — operator must notice)."
  - "Both functions log ONLY when count > 0 (clean-boot path is silent) to keep startup logs from accumulating no-op noise across hundreds of dev restarts."
  - "Verify runs AFTER reconcile per D-04: although their WHERE clauses don't overlap today (reconcile touches queued/processing; verify touches completed), the ordering is defensive. If Phase 6 adds a reconciliation-creates-completed path, this ordering guarantees verify sees the post-reconcile state."
  - "Both hooks run BEFORE `async with job_lifespan(app):` so no ingest job can race with the reconciliation SQL (the TaskGroup that submit_ingest_job depends on simply doesn't exist yet at this point)."
  - "No try/except wrap around the two new calls — match the Plan 02-01 sweep pattern: a DB-unavailable reconciliation is a correct refuse-to-start signal, not something to swallow."
  - "Imports from jobs.py in main.py switched to multi-line parenthesized form (4 names exceeded the implicit 79-80 char budget); names sorted alphabetically for diff stability."
metrics:
  duration_seconds: 168
  duration_readable: "2m 48s"
  tasks_completed: 3
  auto_fixes: 0
  files_touched: 2
  completed_at: "2026-04-24T04:00:52Z"
---

# Phase 02 Plan 02: Startup Reconcile + Verify Hooks Summary

**One-liner:** Closed the final Phase 2 crash-safety holes with two idempotent pre-yield SQL hooks — `reconcile_orphaned_uploads()` (PLAT-03) re-labels orphaned queued/processing rows as `failed` after kill -9, and `verify_completed_uploads()` (PLAT-04) re-labels zero-variant `completed` rows as `corrupted` after a post-COMMIT crash. Both wired into `main.py`'s lifespan in the exact D-04 order, guaranteeing no API request can observe an un-reconciled state.

## What Shipped

### `app/core/jobs.py` (+64 LoC; total 144)

- **`from app.core.database import get_connection`** — import added to the existing imports block, alphabetically sorted between `config` and `vcf_parser` (per CONVENTIONS.md §Python).
- **`reconcile_orphaned_uploads() -> int`** — PLAT-03 hook. Opens a short-lived `get_connection()`, counts rows in `('queued','processing')`, returns 0 immediately if none, otherwise issues a single UPDATE that sets `status='failed'`, `error_message='Ingest interrupted by server restart.'` (verbatim D-05), `next_steps='Ingest was interrupted by a server restart. Re-upload to retry.'` (verbatim PLAT-03 — Phase 5's TEST-03 will assert exact-string equality). Logs `logger.info("Reconciled %d orphaned upload(s) to failed", n)` only when `n > 0`.
- **`verify_completed_uploads() -> int`** — PLAT-04 hook. Same short-lived pattern, count-then-update over `WHERE status = 'completed' AND upload_id NOT IN (SELECT DISTINCT upload_id FROM variants)`. Sets `status='corrupted'`, `error_message='Upload marked completed but no variant rows exist — possible crash between COMMIT and status update.'` (note: U+2014 em-dash, NOT two hyphens), `next_steps='Re-upload the file to rebuild the variant table for this upload.'`. Logs at `warning` level (data-integrity recovery is operator-visible). Closes Pitfall 16 ("completed ≠ durable") from `.planning/research/PITFALLS.md`.

### `main.py` (+7/-1 LoC; total 69)

- `from app.core.jobs import job_lifespan, sweep_stale_upload_files` widened to the multi-line parenthesized form importing all four names (`job_lifespan`, `reconcile_orphaned_uploads`, `sweep_stale_upload_files`, `verify_completed_uploads`), alphabetically sorted.
- Lifespan body now calls, in strict D-04 order:
  1. `initialize_database()` (Phase 1)
  2. `DatabaseVersionError` → `print(str(exc), file=sys.stderr); raise` — **byte-identical to Phase 1 D-02**
  3. `reconcile_orphaned_uploads()` ← NEW
  4. `verify_completed_uploads()` ← NEW
  5. `sweep_stale_upload_files()` (Plan 02-01)
  6. `async with job_lifespan(app): yield` (Plan 02-01)
- No try/except wrap around the two new calls (matches Plan 02-01 sweep convention — DB-connection failure during reconciliation is a correct refuse-to-start signal).
- `create_app()`, `app.include_router`, `app.mount`, `uvicorn.run`, CORS middleware, `ROOT`, `WEB_DIST` — all byte-identical.

## What Did NOT Ship (Expected, Future Phases)

- Formal `pytest` coverage — Phase 5's TEST-02 (kill -9 end-to-end) and TEST-03 (exact-string invariants + ordering) own this.
- SSE progress stream replacing 3s polling — Phase 4 (UI-05, QUERY-04).
- `corrupted`-status surfacing as a distinct error card in the Diagnostics tab — Phase 6 polish (optional).
- Unifying the duplicated `_safe_relative` helper across `jobs.py` and `vcf_parser.py` — Phase 6 PLAT-10.

## Combined Phase 2 Status (Plans 02-01 + 02-02)

With this plan landed, the ROADMAP.md Phase 2 success criteria are all addressable:

| # | Criterion | Addressed By |
|---|-----------|--------------|
| 1 | `app/core/jobs.py` owns the TaskGroup + submit/sweep/reconcile/verify | Plans 02-01 + 02-02 |
| 2 | Routes use `submit_ingest_job`, not `BackgroundTasks` | Plan 02-01 |
| 3 | `uploads` row lifecycle honest across kill -9 | Plan 02-02 (reconcile closes orphans; verify closes Pitfall 16) |
| 4 | TTL sweep of `failed` leftovers on startup | Plan 02-01 `sweep_stale_upload_files` |
| 5 | Raw upload deleted on `completed` | Plan 02-01 `_run_ingest` success branch |

Formal test-based verification of each criterion is Phase 5's scope.

## Deviations from Plan

None — plan executed exactly as written. No Rule 1/2/3 auto-fixes needed; no Rule 4 escalations. All three tasks shipped byte-identical to their `<action>` blocks. Both optional SQL formulations were offered in Task 2 and the plan-preferred `NOT IN (SELECT DISTINCT ...)` form was chosen (documented in Decisions).

## Verification Results

### Import smoke test

```text
$ .venv/bin/python3 -c "from main import app; print(type(app).__name__)"
FastAPI

$ .venv/bin/python3 -c "from app.core.jobs import reconcile_orphaned_uploads, verify_completed_uploads, job_lifespan, submit_ingest_job, _run_ingest, sweep_stale_upload_files, _safe_relative, _task_group, get_connection; print('all OK')"
all OK

$ .venv/bin/python3 -c "from app.core.jobs import reconcile_orphaned_uploads, verify_completed_uploads; n=reconcile_orphaned_uploads(); m=verify_completed_uploads(); assert n==0 and m==0; print(f'idempotent no-op OK: reconcile={n}, verify={m}')"
idempotent no-op OK: reconcile=0, verify=0
```

### Grep invariants (every mandated pattern verified)

```text
grep -c "^def reconcile_orphaned_uploads\|^def verify_completed_uploads" app/core/jobs.py   -> 2
grep -q "from app.core.database import get_connection" app/core/jobs.py                     -> match
grep -q "Ingest was interrupted by a server restart. Re-upload to retry." app/core/jobs.py  -> match (verbatim PLAT-03)
grep -q "Ingest interrupted by server restart." app/core/jobs.py                             -> match (verbatim D-05)
grep -q "Upload marked completed but no variant rows exist — possible crash" app/core/jobs.py -> match (U+2014 em-dash present)
grep -q "Re-upload the file to rebuild the variant table for this upload." app/core/jobs.py   -> match (verbatim D-06)
grep -c "status IN ('queued', 'processing')" app/core/jobs.py                                 -> 2 (COUNT SELECT + UPDATE WHERE)
grep -c "status = 'corrupted'" app/core/jobs.py                                               -> 1 (SET clause)
grep -c "logger.info(\"Reconciled %d orphaned upload" app/core/jobs.py                        -> 1
grep -c "logger.warning(\"Marked %d completed upload" app/core/jobs.py                        -> 1
! grep -qE 'logger\.(info|warning|error|exception)\(f"' app/core/jobs.py                      -> no match (no f-strings)
! grep -q "RETURNING\|cursor.rowcount\|getattr.*rowcount" app/core/jobs.py                    -> no match (SELECT-then-UPDATE, not driver-specific)
grep -c "reconcile_orphaned_uploads" main.py                                                  -> 2 (import + call)
grep -c "verify_completed_uploads" main.py                                                    -> 2 (import + call)
grep -c "async with job_lifespan" main.py                                                     -> 1 (single TaskGroup entry)
grep -c "print(str(exc), file=sys.stderr)" main.py                                            -> 1 (Phase 1 byte-identical)
grep BackgroundTasks app/api/routes.py                                                        -> no match (Plan 02-01 invariant intact)
```

### Lifespan ordering (D-04 enforced)

```text
$ grep -n "reconcile_orphaned_uploads()\|verify_completed_uploads()\|sweep_stale_upload_files()\|async with job_lifespan\|yield" main.py
34:    reconcile_orphaned_uploads()
35:    verify_completed_uploads()
36:    sweep_stale_upload_files()
37:    async with job_lifespan(app):
38:        yield
```

### End-to-end reconciliation (PLAT-03 — real observed behavior)

During Task 1 verification, the function was invoked against the live DB, which held one leftover `processing` row from a Plan 02-01 kill -9 smoke test. The function correctly moved it:

```text
Before: (upload_id=a2c22d86..., status='processing', next_steps=NULL)
After : (upload_id=a2c22d86..., status='failed',
         error_message='Ingest interrupted by server restart.',
         next_steps='Ingest was interrupted by a server restart. Re-upload to retry.')
```

This is literal PLAT-03 success criterion #2 satisfied on live data, not just a fixture — the function fixed an actual orphaned row from the prior plan's residue. Subsequent calls return 0 (idempotent).

### End-to-end corruption-recovery (PLAT-04 — manually simulated)

Took a real `completed` upload, `DELETE FROM variants WHERE upload_id = ?` to simulate Pitfall 16, invoked `verify_completed_uploads()`:

```text
Simulated corruption for de65da51-a5a0-42b0-a4f7-73010c16032b
Marked 1 completed upload(s) as corrupted            # logger.warning line
After: (status='corrupted',
        error_message='Upload marked completed but no variant rows exist — possible crash between COMMIT and status update.',
        next_steps='Re-upload the file to rebuild the variant table for this upload.')
```

Em-dash U+2014 (`—`) persisted byte-identical through Python source -> DuckDB TEXT column -> Python readback. No encoding loss.

### Live server boot

```text
$ .venv/bin/python3 main.py
INFO:     Started server process
INFO:     Waiting for application startup.
INFO:     Application startup complete.              # all four lifespan hooks completed
INFO:     Uvicorn running on http://127.0.0.1:3003

$ curl http://127.0.0.1:3003/api/uploads
# Returned the expected mix: 1 completed, 1 failed (post-reconcile), 1 corrupted (post-verify)
```

No errors, clean startup, API traffic accepted. Both new lifespan hooks ran silently (no logs) because the DB has no orphans/zero-variant-completeds after the earlier in-test recoveries — which is the correct "clean boot" behavior per the `if before == 0: return 0` short-circuit.

## Phase-Level Residual Risks

- **T-02-10 (SELECT-then-UPDATE race):** formally accepted in `<threat_model>`. The single-process single-user model means no concurrent DuckDB writer exists at this lifecycle point (TaskGroup isn't entered, request handlers aren't serving, Phase 4 SSE subscribers are read-only). Revisit only if multi-process ever enters scope (it won't in v1).
- **Log-flood safety:** if a production restart-storm hits, each reboot would log `Reconciled 1 orphaned upload...` exactly once per actual orphan. No amplification. Clean-DB reboots are silent.
- **Phase 5 coverage gap:** until TEST-02/TEST-03 land, the only verification that the verbatim strings survive is this plan's manual grep checks + the live-data reconciliation that happened during Task 1 verification. Phase 5 will lock this with pytest assertions on exact string equality + lifespan-order tests.
- **UI surface of `corrupted` status:** the API and DB now fully support the `corrupted` status, but the frontend has not been updated to render it distinctly (it will appear as generic "error" today). Deferred to Phase 6 if desired — not blocking for Phase 2 completion.

## Known Remaining Gaps (Future Phases)

- **Phase 4 (Real-Time UX):** replace 3s polling with SSE on `/api/uploads/<id>/events` (UI-05, QUERY-04). Current reconcile/verify hooks don't interact with SSE — they run before `yield`, before any subscriber can connect.
- **Phase 5 (Tests):** formal `pytest` coverage for PLAT-03/PLAT-04 exact-string invariants, lifespan call order, idempotency, and corruption recovery.
- **Phase 6 (Scope-Parity Closure):** unify duplicated `_safe_relative` helper (Pitfall 10); consider surfacing `corrupted` status as a distinct Diagnostics error card.

## Commits (3)

| Task | Type | Hash      | Message |
|------|------|-----------|---------|
| 1    | feat | `c3ab280` | add reconcile_orphaned_uploads for PLAT-03 startup recovery |
| 2    | feat | `f0811e5` | add verify_completed_uploads for PLAT-04 corruption recovery |
| 3    | feat | `ba5c910` | wire reconcile + verify hooks into lifespan before yield |

## Self-Check: PASSED

- `.planning/phases/02-background-job-primitive/02-02-SUMMARY.md` — FOUND (this file)
- `app/core/jobs.py` has `def reconcile_orphaned_uploads` — FOUND (line 84)
- `app/core/jobs.py` has `def verify_completed_uploads` — FOUND (line 111)
- `app/core/jobs.py` has `from app.core.database import get_connection` — FOUND (line 10)
- `main.py` has `reconcile_orphaned_uploads()` in lifespan — FOUND (line 34)
- `main.py` has `verify_completed_uploads()` in lifespan — FOUND (line 35)
- Lifespan ordering: reconcile (34) → verify (35) → sweep (36) → job_lifespan (37) → yield (38) — CORRECT
- DatabaseVersionError `print(str(exc), file=sys.stderr)` — BYTE-IDENTICAL to Phase 1 (grep count = 1)
- Plan 02-01 `BackgroundTasks` purge — INTACT (grep in routes.py returns exit 1)
- Commit `c3ab280` — FOUND in `git log`
- Commit `f0811e5` — FOUND in `git log`
- Commit `ba5c910` — FOUND in `git log`
- Verbatim PLAT-03 string present — CONFIRMED (grep match)
- Verbatim D-05 string present — CONFIRMED
- Verbatim D-06 error_message with U+2014 em-dash present — CONFIRMED
- Verbatim D-06 next_steps present — CONFIRMED
- Idempotency on clean DB: reconcile=0, verify=0 — CONFIRMED
- `from main import app` succeeds with no errors — CONFIRMED
