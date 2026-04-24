---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
status: executing
stopped_at: Phase 2 complete — ready to plan Phase 3 (Explanation-Layer Hardening)
last_updated: "2026-04-24T04:00:52Z"
last_activity: 2026-04-24 -- Phase 02 Plan 02 executed (reconcile + verify lifespan hooks) — Phase 2 complete
progress:
  total_phases: 6
  completed_phases: 2
  total_plans: 6
  completed_plans: 6
  percent: 100
---

# Project State

## Project Reference

See: `.planning/PROJECT.md` (updated 2026-04-23)

**Core value:** Deterministic, high-fidelity VCF parsing and reporting first; LLM explanation is additive and never authoritative.
**Current focus:** Phase 02 — Background-Job Primitive

## Current Position

Phase: 02 (Background-Job Primitive) — COMPLETE
Plan: 2 of 2 (Phase 2 done; Phase 3 plans TBD)
Status: Phase 2 complete (reconcile + verify lifespan hooks landed). Ready to plan Phase 3 (Explanation-Layer Hardening).
Last activity: 2026-04-24 -- Phase 02 Plan 02 executed (reconcile + verify lifespan hooks)

Progress: `[██████████]` 100% of planned plans (Phases 3–6 plan counts are TBD)

## Performance Metrics

**Velocity:**

- Total plans completed: 9
- Average duration: ~4 min/plan
- Total execution time: ~0.3 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 1. Truth-Layer Correctness | 4/4 | ~16 min | ~4 min |
| 2. Background-Job Primitive | 2/2 | ~9 min 15s | ~4m 38s |
| 3. Explanation-Layer Hardening | 0/TBD | — | — |
| 4. Real-Time UX | 0/TBD | — | — |
| 5. Annotator Registry + Tests | 0/TBD | — | — |
| 6. Scope-Parity Closure | 0/TBD | — | — |

**Recent Trend:** Plan 02-02 completed in 2m 48s with zero deviations — the plan's verbatim-string invariants landed exactly, including the U+2014 em-dash. Live DB verification caught a real leftover orphaned row from Plan 02-01's smoke tests (correctly reconciled).

*Updated after each plan completion.*

## Accumulated Context

### Decisions

Decisions are logged in `PROJECT.md` → Key Decisions.
Recent/entering-state decisions affecting current work:

- **Pre-Phase 1:** Hand-rolled VCF parser retained (do not adopt `pysam`/`vcfpy`). `pysam` has no cp314 wheel (issue #1364); `vcfpy` transitively depends on `pysam`. Violates the "no compiler toolchain" install invariant. Status in `PROJECT.md` Key Decisions to be flipped from "⚠️ Revisit" to "Decided — hand-rolled hardened" when Phase 6 lands.
- **Pre-Phase 1:** Six-phase structure with non-negotiable ordering — truth correctness → job primitive → explanation hardening → real-time UX → annotators+tests → scope-parity closure. Source: `.planning/research/SUMMARY.md` §Implications.
- **Pre-Phase 3:** Explanation persistence deferred to V2-AI-01 to keep the "Explanation layer never writes" invariant intact.
- **Pre-Phase 6:** Gene-symbol search deferred to V2-Q-01 — fallback semantics when VCF lacks `INFO/GENE` need product-scope discussion, not a rebuild fix.
- **Plan 01-02:** UploadSizeCapExceeded extends Exception (not RuntimeError) — control-flow signal, not a subsystem error. _env_int pattern established for all future integer env-vars in this codebase.
- **Plan 01-03 D-04:** Single long-lived duckdb.connect() wraps entire file ingest — deliberately NOT via get_connection() CM which closes mid-txn; the only intentional exception to Pattern A.
- **Plan 01-03 D-05:** DELETE FROM variants WHERE upload_id = ? is first SQL after BEGIN — atomic replace-on-success / restore-on-failure for retries.
- **Plan 01-03 D-06:** update_upload_status stays on separate short-lived get_connection() — uploads row reflects failed even when variants txn rolls back.
- **Plan 01-03 D-11/D-13:** Header-check fast-fail + copy_with_size_cap stream-tally; both return HTTP 413 with _SIZE_CAP_MESSAGE naming gzip and .vcf.gz explicitly.
- **Plan 01-04 D-01:** Refuse-to-start is the only policy for MAJOR.MINOR mismatch; copy-pasteable mv command with UTC ISO timestamp; relative path only (T-04-03 mitigation).
- **Plan 01-04 D-02:** MAJOR.MINOR compare only via _major_minor() — patch bumps compatible, minor/major bumps not.
- **Plan 01-04 D-03:** Legacy DB (no schema_meta) seeded once with current duckdb.__version__; logger.warning emitted per exact D-03 wording.
- **Plan 01-04 deliberate print():** lifespan uses print(str(exc), file=sys.stderr) — single documented CLAUDE.md exception so refuse-to-start message lands above uvicorn traceback.
- **Plan 02-01 D-07/D-08:** Raw upload delete-on-completed via missing_ok=True + OSError guard (failed unlink logs but does not crash — DuckDB is authoritative). Startup-only sweep_stale_upload_files(); invalid HELIXARCHIVE_UPLOAD_RETENTION_HOURS falls back to default 24h with a warning log (NOT a RuntimeError like _env_int — sweep correctness must not block startup).
- **Plan 02-01 Pitfall 10:** `_safe_relative` is duplicated into `jobs.py` rather than imported from `vcf_parser.py` — the Truth Layer must not depend on the Job Manager. Phase 6 PLAT-10 will unify.
- **Plan 02-01 Rule 1 auto-fix:** `upload_vcf` converted from sync `def` to `async def`. FastAPI runs sync handlers in a worker thread via `run_in_threadpool`; anyio's `TaskGroup.start_soon` calls `asyncio.get_running_loop()` which raises RuntimeError in a worker thread. Research gap: 02-RESEARCH.md claimed `submit_ingest_job` was callable from a sync handler but only verified against a standalone anyio script, not through FastAPI's threadpool. Blocking `copy_with_size_cap` is now pushed to a worker thread via `anyio.to_thread.run_sync` so the event loop stays free.
- **Plan 02-02 D-04 lifespan order:** `initialize_database()` → `reconcile_orphaned_uploads()` → `verify_completed_uploads()` → `sweep_stale_upload_files()` → `async with job_lifespan(app): yield`. All four DB/FS hooks run BEFORE `yield` so no API request can observe an un-reconciled state (literal PLAT-03 "before any API request is served" clause).
- **Plan 02-02 SQL choice:** chose `NOT IN (SELECT DISTINCT upload_id FROM variants)` over `LEFT JOIN ... WHERE v.upload_id IS NULL` for verify — both produce the same plan on DuckDB, but NOT IN keeps the COUNT SELECT byte-identical to the UPDATE WHERE, shrinking Phase 5's test-assertion surface.
- **Plan 02-02 log levels:** reconcile uses `logger.info` (routine housekeeping on every boot post-crash); verify uses `logger.warning` (non-zero count means data-integrity recovery — operator must notice). Both silent on `count == 0` (clean boots accumulate no noise).
- **Plan 02-02 new status value:** `'corrupted'` joins `queued | processing | completed | failed` in the `uploads.status` TEXT column — no schema change required because there was never a CHECK constraint. UI currently renders it as generic error; distinct error-card surfacing deferred to Phase 6 (optional).

### Pending Todos

None yet.

### Blockers/Concerns

- **Phase 1 research flag — DuckDB migration policy: RESOLVED 2026-04-23** via `/gsd-discuss-phase 1 --auto`. Decision D-01: refuse-to-start with export instructions on any `MAJOR.MINOR` mismatch; never auto-rename. D-03 seeds `schema_meta` on the existing legacy DB one time. See `.planning/phases/01-truth-layer-correctness/01-CONTEXT.md`.

## Deferred Items

Items carried forward from prior work (catalogued at rebuild start):

| Category | Item | Status | Deferred At |
|----------|------|--------|-------------|
| AI | V2-AI-01 — persist explanations per `variant_id` | Deferred to v1.1 | 2026-04-23 |
| AI | V2-AI-02 — SSE-streamed explanation tokens | Deferred to v1.1 | 2026-04-23 |
| AI | V2-AI-03 — in-UI Ollama model picker | Deferred to v1.1 | 2026-04-23 |
| Query | V2-Q-01 — gene-symbol free-text search | Deferred to v1.1 | 2026-04-23 |
| Query | V2-Q-02 — CSV export of filtered variants | Deferred to v1.1 | 2026-04-23 |
| Query | V2-Q-03 — side-by-side upload comparison | Deferred to v1.1 | 2026-04-23 |
| Annotators | V2-ANN-01 — bundled ClinVar annotator | Deferred to v2 | 2026-04-23 |
| Annotators | V2-ANN-02 — bundled dbSNP annotator | Deferred to v2 | 2026-04-23 |
| Ops | V2-OPS-01 — "Delete all data" destructive action | Deferred to v1.1 | 2026-04-23 |
| Ops | V2-OPS-02 — first-launch research-only modal | Deferred to v1.1 | 2026-04-23 |

## Session Continuity

Last session: 2026-04-24T04:00:52Z
Stopped at: Phase 2 complete (all 5 ROADMAP success criteria now addressable; formal test coverage lands in Phase 5)
Resume file: (Phase 3 planning entry point — run `/gsd-plan-phase 3` to plan Explanation-Layer Hardening)
