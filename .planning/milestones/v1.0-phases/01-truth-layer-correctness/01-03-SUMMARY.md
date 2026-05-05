---
phase: 01-truth-layer-correctness
plan: 03
subsystem: infra
tags: [duckdb, transaction, rollback, upload, size-cap, vcf-parser, fastapi]

# Dependency graph
requires:
  - phase: 01-02
    provides: "copy_with_size_cap + UploadSizeCapExceeded in upload.py; MAX_UPLOAD_BYTES in config.py"
  - phase: 01-01
    provides: "update_upload_status signature; insert_variants payload shape reference"
provides:
  - "app/core/vcf_parser.py:process_vcf_file with single long-lived duckdb.connect + BEGIN/COMMIT/ROLLBACK"
  - "INSERT_VARIANTS_SQL constant + _row_to_params() helper inlined from database.py"
  - "_safe_relative() path hygiene helper for ROLLBACK-failure logging"
  - "app/api/routes.py:upload_vcf with header-check fast-fail + copy_with_size_cap bounded stream"
  - "HTTP 413 with _SIZE_CAP_MESSAGE on both header-check and stream-tally paths"
affects:
  - Phase 2 — Job Manager replaces BackgroundTasks; process_vcf_file is now transactionally correct
  - Phase 5 — tests exercise ROLLBACK path (malformed VCF at 60%) and size-cap stream-tally path

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Long-lived duckdb.connect() outside get_connection() CM — only for process_vcf_file (D-04)"
    - "BEGIN TRANSACTION / COMMIT / ROLLBACK with in_txn guard flag to prevent double-rollback"
    - "DELETE FROM variants WHERE upload_id = ? as first statement after BEGIN for idempotent retries (D-05)"
    - "update_upload_status calls always out-of-transaction via get_connection() CM (D-06)"
    - "con.executemany(INSERT_VARIANTS_SQL, [_row_to_params(r) for r in batch]) for batched inserts"
    - "_safe_relative(p) rewrites absolute paths before logging (CLAUDE.md path hygiene)"
    - "Header-check fast-fail (file.size is not None and file.size > MAX_UPLOAD_BYTES) before opening destination"
    - "copy_with_size_cap stream-tally as authoritative size defense; header-check is convenience only (D-11)"

key-files:
  created: []
  modified:
    - app/core/vcf_parser.py
    - app/api/routes.py

key-decisions:
  - "D-04: Single long-lived duckdb.connect() wraps entire file ingest — NOT via get_connection() CM which would close mid-txn"
  - "D-05: DELETE FROM variants WHERE upload_id = ? is first SQL after BEGIN — gives atomic replace-on-success / restore-on-failure semantics"
  - "D-06: update_upload_status stays on separate short-lived get_connection() — uploads row reflects failed even when variants txn rolls back"
  - "D-11: Two-layer defense — header-check for fast-fail on well-behaved clients; stream-tally is authoritative"
  - "D-13: _SIZE_CAP_MESSAGE names gzip and .vcf.gz explicitly so hobbyist users know the compression path"

patterns-established:
  - "Long-lived DuckDB connection pattern: duckdb.connect(str(DB_PATH)) + BEGIN + in_txn guard + COMMIT/ROLLBACK + finally: con.close()"
  - "insert_variants no longer called from vcf_parser.py; stays in database.py for back-compat but inserts go through long-lived con"

requirements-completed:
  - INGEST-02
  - INGEST-04
  - INGEST-05

# Metrics
duration: 2min
completed: 2026-04-24
---

# Phase 1 Plan 03: Transactional VCF Ingest + Upload Size Cap Summary

**Single long-lived DuckDB connection with BEGIN/COMMIT/ROLLBACK wraps the entire VCF file ingest; `copy_with_size_cap` replaces unbounded `shutil.copyfileobj` in the upload handler with HTTP 413 defense.**

## Performance

- **Duration:** ~2 min
- **Started:** 2026-04-24T01:19:48Z
- **Completed:** 2026-04-24T01:21:51Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- Rewrote `process_vcf_file` in `vcf_parser.py` to open one `duckdb.connect(str(DB_PATH))` for the entire file, wrap ingest in `BEGIN TRANSACTION` / `COMMIT` / `ROLLBACK`, and place `DELETE FROM variants WHERE upload_id = ?` as the first statement after `BEGIN` — giving atomic replace-on-success and restore-on-failure semantics for retries
- Added `in_txn` guard flag so `ROLLBACK` is only attempted when the transaction is actually open; `in_txn = False` is set immediately after `COMMIT` to prevent erroneous rollback on a status-update failure
- Inlined `INSERT_VARIANTS_SQL` constant and `_row_to_params()` helper (lifted verbatim from `database.py:insert_variants` payload shape) and `_safe_relative()` path hygiene helper; added module-level `logger`
- All `update_upload_status` calls remain out-of-transaction on the existing short-lived `get_connection()` CM (D-06)
- Wired `copy_with_size_cap` into `routes.py:upload_vcf` — header-check fast-fail before opening destination, stream-tally as authoritative defense, both paths return HTTP 413 with `_SIZE_CAP_MESSAGE` naming `gzip` and `.vcf.gz`
- Removed `import shutil` and `shutil.copyfileobj` from routes.py

## Task Commits

Each task was committed atomically:

1. **Task 1: Rewrite process_vcf_file with transactional ingest** - `f463d44` (feat)
2. **Task 2: Wire size-cap into routes.py:upload_vcf** - `54b7526` (feat)

**Plan metadata:** (docs commit — see below)

## Files Created/Modified

- `app/core/vcf_parser.py` — rewrote `process_vcf_file` body; added `INSERT_VARIANTS_SQL`, `_row_to_params()`, `_safe_relative()`, `logger`; updated imports (added `json`, `logging`, `duckdb`, `DB_PATH`, `DATA_DIR`; removed `insert_variants`)
- `app/api/routes.py` — added header-check + `copy_with_size_cap` bounded stream in `upload_vcf`; added `_SIZE_CAP_MESSAGE` constant; added imports for `MAX_UPLOAD_BYTES`, `copy_with_size_cap`, `UploadSizeCapExceeded`; removed `import shutil`

## Decisions Made

- `insert_variants` stays in `database.py` for back-compat but is no longer called from `vcf_parser.py` — inserts now go through the long-lived `con.executemany()`
- Long-lived connection is deliberately NOT wrapped in `get_connection()` CM — the CM closes the connection after `yield`, which would happen mid-transaction. This is the single intentional deviation from Pattern A per PATTERNS.md
- `in_txn = False` set immediately after `COMMIT` succeeds (before `update_upload_status("completed")`) so a failure in the status update does not trigger an erroneous ROLLBACK attempt

## Deviations from Plan

None — plan executed exactly as written.

## Known Stubs

None — both modifications are fully wired end-to-end.

## Threat Flags

No new network endpoints, auth paths, or schema changes beyond those in the plan's threat model. All six threat items mitigated per T-03-01 through T-03-06:

- T-03-01: `copy_with_size_cap` enforces `MAX_UPLOAD_BYTES` as hard cap on bytes written to disk
- T-03-02: Stream-tally is authoritative defense; header-check is fast-fail convenience
- T-03-03: `ROLLBACK` on any exception leaves zero rows for `upload_id` after `failed` status
- T-03-04: `DELETE FROM variants WHERE upload_id = ?` is first statement after `BEGIN`
- T-03-05: `_safe_relative(file_path)` rewrites absolute paths before `logger.exception(...)`
- T-03-06: All `con.execute` / `con.executemany` use `?` placeholders — no interpolation

## Issues Encountered

None.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness

- Phase 1 success criteria 2 and 3 now satisfied: partial ingest leaves zero rows after `failed`; oversized uploads return HTTP 413 before any bytes hit disk
- Plan 04 (schema versioning / refuse-to-start) is the remaining Wave 2 plan to complete Phase 1
- Phase 2 Job Manager can replace `background_tasks.add_task(process_vcf_file, ...)` with confidence that `process_vcf_file` is transactionally correct

## Self-Check: PASSED

| Item | Result |
|------|--------|
| `app/core/vcf_parser.py` exists | FOUND |
| `app/api/routes.py` exists | FOUND |
| `.planning/phases/01-truth-layer-correctness/01-03-SUMMARY.md` exists | FOUND |
| Commit `f463d44` (feat vcf_parser) | FOUND |
| Commit `54b7526` (feat routes) | FOUND |
| SC1: BEGIN TRANSACTION in vcf_parser.py | PASS |
| SC2: DELETE FROM variants WHERE upload_id = ? after BEGIN | PASS |
| SC3: ROLLBACK in except block | PASS |
| SC4: in_txn guard flag present | PASS |
| SC5: insert_variants not referenced in vcf_parser.py | PASS |
| SC6: copy_with_size_cap wired in routes.py | PASS |
| SC7: HTTP 413 status present in routes.py | PASS |
| SC8: shutil.copyfileobj removed from routes.py | PASS |
| SC9: `import app.core.vcf_parser` succeeds | PASS |
| SC10: `import app.api.routes` succeeds | PASS |

---
*Phase: 01-truth-layer-correctness*
*Completed: 2026-04-24*
