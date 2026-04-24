---
phase: 01-truth-layer-correctness
plan: 01
subsystem: truth-layer
tags: [dal, pagination, variant-lookup, sql, tdd]
dependency_graph:
  requires: []
  provides:
    - app/core/database.py:get_variant
    - app/core/database.py:query_variants(offset)
    - app/api/routes.py:/explain-uses-get_variant
    - app/api/routes.py:/variants-offset-param
  affects:
    - app/api/routes.py (explain, variants handlers)
tech_stack:
  added: []
  patterns:
    - "indexed single-row DAL lookup mirroring get_upload pattern"
    - "parameterized SQL binding for all user-supplied IDs (T-01-01)"
    - "server-side limit clamp [1,500] unchanged (T-01-02)"
    - "offset >= 0 server-side validation → HTTP 400 (T-01-03)"
    - "TDD RED/GREEN cycle per plan spec"
key_files:
  created:
    - tests/__init__.py
    - tests/test_01_01_database.py
    - tests/test_01_01_routes.py
  modified:
    - app/core/database.py
    - app/api/routes.py
decisions:
  - "D-07: get_variant uses single indexed SELECT on PRIMARY KEY — O(log n) lookup replacing O(500) scan"
  - "D-08: /explain drops matches=[row for row in query_variants(limit=500)...] scan; uses get_variant(variant_id) + None->404"
  - "D-09: variant_id ASC added as final tiebreaker in query_variants ORDER BY for deterministic pagination"
  - "D-10: offset kwarg added to query_variants and /variants handler; rejected below 0 with HTTP 400"
metrics:
  duration_minutes: 15
  completed_date: "2026-04-24"
  tasks_completed: 2
  tasks_total: 2
  files_modified: 2
  files_created: 3
---

# Phase 1 Plan 1: DAL get_variant + query_variants Pagination Summary

**One-liner:** Indexed `get_variant(variant_id)` DAL lookup replaces O(500) scan in `/explain`; `query_variants` gains `variant_id ASC` tiebreaker and `LIMIT ? OFFSET ?` pagination.

## What Was Built

### Task 1: Add `get_variant` + extend `query_variants` in `database.py`

Added `get_variant(variant_id: str) -> dict[str, Any] | None` directly after `get_upload` (line 185), mirroring `get_upload`'s exact pattern:
- Single `SELECT … FROM variants WHERE variant_id = ? LIMIT 1` on the PRIMARY KEY — O(log n)
- 12-column SELECT list identical to `query_variants` so `explain_variant(row)` reads the same keys
- Returns `None` on miss; caller translates to HTTP 404

Extended `query_variants` with two surgical edits:
- `offset: int = 0` kwarg added after `limit: int = 100`
- `params.append(offset)` added after `params.append(limit)`
- ORDER BY changed from `…chrom, pos` to `…chrom, pos, variant_id ASC` (D-09)
- SQL changed from `LIMIT ?` to `LIMIT ? OFFSET ?` (D-10)

### Task 2: Wire `get_variant` into `/explain` and `offset` into `/variants` in `routes.py`

`/explain` handler:
- Added `get_variant` to the `from app.core.database import (...)` block
- Replaced `matches = [row for row in query_variants(limit=500) if row["variant_id"] == variant_id]` with `row = get_variant(variant_id)`
- Replaced `if not matches:` with `if row is None:`
- Passed `row` (not `matches[0]`) to `explain_variant(row)` — response shape unchanged
- Closes concern H1: `/explain` now finds any variant by ID regardless of DB size or rank

`/variants` handler:
- Added `offset: int = 0` parameter
- Added `if offset < 0: raise HTTPException(status_code=400, detail="offset must be >= 0.")`
- Added `offset=offset` to `query_variants(...)` call
- Existing `limit=min(max(limit, 1), 500)` clamp unchanged

## Tests Written (TDD)

**RED commits:** `ad66dbd` (database), `6c3f572` (routes)
**GREEN commits:** `054243b` (database), `a78a322` (routes)

All 10 tests pass:
- `test_get_variant_returns_none_for_nonexistent_id` — None-on-miss
- `test_get_variant_signature` — correct positional param
- `test_query_variants_has_offset_kwarg` — offset kwarg with default 0
- `test_query_variants_offset_zero_same_as_no_offset` — offset=0 idempotent
- `test_query_variants_offset_50_returns_list` — returns list on any valid offset
- `test_get_variant_imported_in_routes` — import present in routes namespace
- `test_explain_handler_uses_get_variant_not_scan` — source check: new pattern in, old scan out
- `test_variants_handler_has_offset_param` — parameter exists with default 0
- `test_variants_handler_rejects_negative_offset` — HTTP 400 on offset=-1
- `test_variants_handler_offset_zero_ok` — HTTP 200 on offset=0

## Deviations from Plan

None — plan executed exactly as written.

## Known Stubs

None — both functions are fully wired end-to-end.

## Threat Flags

No new network endpoints, auth paths, file access patterns, or schema changes introduced beyond those in the plan's threat model. All four threat items mitigated:
- T-01-01: `variant_id` is always a parameterized `?` placeholder — no interpolation
- T-01-02: `limit` clamped server-side to `[1, 500]` — unchanged
- T-01-03: `offset < 0` rejected HTTP 400 before hitting DB
- T-01-04: `None` → generic "Variant not found." 404 — no ID format leakage

## TDD Gate Compliance

| Gate | Commit | Status |
|------|--------|--------|
| RED (database) | `ad66dbd` — `test(01-01): add failing tests for get_variant + query_variants offset` | PASS |
| GREEN (database) | `054243b` — `feat(01-01): add get_variant + extend query_variants...` | PASS |
| RED (routes) | `6c3f572` — `test(01-01): add failing tests for /explain get_variant wiring...` | PASS |
| GREEN (routes) | `a78a322` — `feat(01-01): wire get_variant into /explain and offset into /variants` | PASS |

## Self-Check: PASSED

| Item | Result |
|------|--------|
| `app/core/database.py` exists | FOUND |
| `app/api/routes.py` exists | FOUND |
| `tests/test_01_01_database.py` exists | FOUND |
| `tests/test_01_01_routes.py` exists | FOUND |
| `01-01-SUMMARY.md` exists | FOUND |
| Commit `054243b` (feat database) | FOUND |
| Commit `a78a322` (feat routes) | FOUND |
| All 10 tests pass | 10 passed |
