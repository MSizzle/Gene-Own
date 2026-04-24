---
phase: 04-real-time-ux
plan: "02"
subsystem: database, ui
tags: [duckdb, density_summary, sse, react, typescript, click-to-filter, svg]

# Dependency graph
requires:
  - phase: 04-01
    provides: SSE broadcaster (events.py publish/stream), BlockingPortal bridge in job_lifespan, useUploadProgress hook
  - phase: 01-03
    provides: process_vcf_file transaction structure (D-04/D-05/D-06), initialize_database DDL pattern
provides:
  - density_summary DuckDB table (DDL in initialize_database, additive, schema_version stays 1)
  - variant_density() reads O(bins) from density_summary instead of O(variants) live GROUP BY
  - density DELETE+INSERT inside process_vcf_file transaction (same connection, before COMMIT)
  - 4 publish() callsites in process_vcf_file (processing-enter, batch-milestone, completed, failed)
  - focusedChrom state in App; click-to-filter on SymbolicDnaMap lane/bin SVG elements
  - Amber filter pill above FindingCards showing active chromosome with clear button
affects:
  - 04-03 (polling hardening — reads from /api/density which now hits density_summary)
  - 05-annotator-registry (vcf_parser.py changes co-located here)
  - 06-scope-parity (density_summary may surface in diagnostics view)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Lazy import inside function body for cross-layer dependencies (Truth Layer → API Layer)"
    - "density_summary as pre-materialized cache table: DELETE+INSERT inside ingest transaction"
    - "focusedChrom state lifted to App, threaded through Overview → SymbolicDnaMap"
    - "SVG interactive elements with tabIndex+onKeyDown for keyboard accessibility"

key-files:
  created: []
  modified:
    - app/core/database.py
    - app/core/vcf_parser.py
    - app/web/src/main.tsx

key-decisions:
  - "density_summary DDL is additive (CREATE TABLE IF NOT EXISTS); schema_version stays at 1 per Phase 1 D-15"
  - "variant_density() rewired to SELECT from density_summary only — response shape byte-identical (chrom, megabase_bin, count)"
  - "density DELETE+INSERT runs inside the long-lived duckdb.connect() transaction on same connection (D-04/D-12) — ROLLBACK undoes variants and density_summary atomically"
  - "publish() lazy-imported inside process_vcf_file body to preserve Truth Layer / API Layer module boundary (D-11)"
  - "corrupted status not published from process_vcf_file — that status is set by verify_completed_uploads() at startup before any SSE subscribers exist (D-06)"
  - "filter pill uses amber-50/amber-500/amber-900 palette matching Phase 3 advisory banner pattern (D-09)"
  - "SymbolicDnaMap active lane stroke switches to #0f766e (teal-700); inactive stays #cbd5e1 (slate-200)"

patterns-established:
  - "publish() is fire-and-forget with its own error handling inside events.py — SSE failure never impacts ingest correctness"
  - "Chromosome click-to-filter: state lives in App, flows down as focusedChrom + onFocusedChromChange callback"

requirements-completed:
  - QUERY-04
  - QUERY-05
  - UI-02
  - UI-03

# Metrics
duration: 3min
completed: 2026-04-24
---

# Phase 04 Plan 02: Real-Time UX — Density Materialization + Click-to-Filter Summary

**density_summary pre-materialized table wired into ingest transaction + O(bins) density reads, 4 SSE publish callsites in process_vcf_file, and click-to-filter chromosome interaction with amber filter pill on SymbolicDnaMap**

## Performance

- **Duration:** ~3 min
- **Started:** 2026-04-24T13:48:06Z
- **Completed:** 2026-04-24T13:50:50Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments

- `density_summary` DDL added to `initialize_database()` — additive `CREATE TABLE IF NOT EXISTS` with `PRIMARY KEY (upload_id, chrom, megabase_bin)`; no schema_version bump
- `variant_density()` rewritten to read exclusively from `density_summary` — O(bins) instead of O(variants); `upload_id=None` path does `SUM(count) GROUP BY`; `upload_id=X` path filters by upload; response shape byte-identical to old function
- `process_vcf_file` extended: density `DELETE + INSERT ... SELECT` runs inside the existing long-lived connection transaction before `COMMIT` — ROLLBACK undoes both `variants` and `density_summary` atomically
- 4 `publish()` callsites added in `process_vcf_file` (lazy import preserves Truth Layer boundary): processing-enter, per-batch milestone, completed, failed
- `focusedChrom` state added to App; threaded through `Overview` to `SymbolicDnaMap` and `FindingCards` filter predicate
- `<line>` and `<circle>` SVG elements in `SymbolicDnaMap` now have `onClick`, `tabIndex={0}`, `onKeyDown` (Enter/Space) handlers; active lane stroke switches to teal-700 (`#0f766e`)
- Amber filter pill renders above `FindingCards` when `focusedChrom` is set; clear button uses `aria-label="Clear chromosome filter"`
- Non-literal visualization badge preserved (`REQ UI-02`)
- `tsc --noEmit` clean; Vite build green (1585 modules, 184 KB JS / 58.75 KB gzipped)

## Task Commits

1. **Task 1: Backend — density_summary DDL, variant_density rewrite, publish callsites** — `4e0471d` (feat)
2. **Task 2: Frontend — focusedChrom state, click handlers, filter pill** — `cf8057d` (feat)

**Plan metadata:** (docs commit follows)

## Files Created/Modified

- `app/core/database.py` — density_summary DDL in initialize_database; variant_density() rewritten to read from density_summary only
- `app/core/vcf_parser.py` — density DELETE+INSERT inside transaction before COMMIT; lazy import of publish; 4 publish callsites
- `app/web/src/main.tsx` — focusedChrom state in App; Overview props extended; SymbolicDnaMap click handlers + keyboard a11y; filter pill; displayed predicate

## Decisions Made

- `density_summary` DDL is additive (`CREATE TABLE IF NOT EXISTS`); `schema_version` stays at 1 — Phase 1 D-15 confirmed no bump needed for additive tables.
- `variant_density()` response shape kept byte-identical (chrom, megabase_bin, count) — no TypeScript type changes needed.
- `density DELETE+INSERT` runs on the same long-lived connection inside the BEGIN/COMMIT transaction (D-04/D-12) — atomicity is the invariant; a ROLLBACK undoes both tables.
- `publish()` lazy-imported inside `process_vcf_file` body — Truth Layer does not hard-depend on API layer at module import time (D-11).
- `corrupted` status not published from `process_vcf_file` — set by `verify_completed_uploads()` at startup before any SSE subscribers can exist.
- Filter pill amber palette (`amber-50/amber-500/amber-900`) matches Phase 3 D-09 advisory banner pattern for visual consistency.

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None — no external service configuration required.

## Threat Surface Scan

No new network endpoints, auth paths, or schema changes at trust boundaries beyond those covered by the plan's threat model. The `density_summary` table is written only inside the same transaction as `variants` (T-04-02-02 mitigated). The `upload_id` query parameter in `/api/density` is parametrized (T-04-02-01 mitigated).

## Known Stubs

None — `density_summary` is populated by real ingest data; filter pill and click handlers are wired to live `focusedChrom` state.

## Next Phase Readiness

- `/api/density` now reads from `density_summary` — 04-03 polling hardening and cache-header work can proceed without touching the density query layer
- `process_vcf_file` now emits SSE events — the SSE pipeline is end-to-end (events.py + useUploadProgress hook + publish callsites all landed)
- No blockers for 04-03

---
*Phase: 04-real-time-ux*
*Completed: 2026-04-24*
