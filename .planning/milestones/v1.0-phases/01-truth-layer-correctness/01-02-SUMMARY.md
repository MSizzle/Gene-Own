---
phase: 01-truth-layer-correctness
plan: 02
subsystem: infra
tags: [duckdb, fastapi, upload, streaming, config, env-var]

# Dependency graph
requires: []
provides:
  - "MAX_UPLOAD_BYTES constant in config.py with HELIXARCHIVE_MAX_UPLOAD_BYTES env-var override"
  - "_env_int helper for fail-fast integer env-var coercion"
  - "app/core/upload.py: UploadSizeCapExceeded exception + copy_with_size_cap bounded streaming helper"
affects:
  - "01-03 (Wave 2) — wires copy_with_size_cap into routes.py:upload_vcf"
  - "Phase 5 — tests that exercise the 2GiB size cap with a small fixture cap override"

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "_env_int pattern: fail-fast int coercion for HELIXARCHIVE_* env vars with RuntimeError at import time"
    - "bounded streaming copy: chunk-loop with running byte tally; unlink on cap breach or unexpected exception"
    - "UploadSizeCapExceeded(Exception): control-flow signal, not RuntimeError, per T-02-01/T-02-02"

key-files:
  created:
    - app/core/upload.py
    - tests/test_01_02_config.py
    - tests/test_01_02_upload.py
  modified:
    - app/core/config.py

key-decisions:
  - "UploadSizeCapExceeded extends Exception not RuntimeError — it is a control-flow signal, not a subsystem error (PATTERNS.md Pattern C)"
  - "MAX_UPLOAD_BYTES placement: after DEFAULT_OLLAMA_MODEL, before RESEARCH_DISCLAIMER, before ensure_local_storage() — preserves existing symbol ordering"
  - "upload.py has no local project imports — keeps module test-friendly and avoids circular-import risk"
  - "logger declared in upload.py even with no Phase 1 calls — CLAUDE.md convention; Phase 5 may add logger.* calls"
  - "dest.unlink() called before raising UploadSizeCapExceeded so handle.close() flushes first (file closed before unlink on Windows paths)"

patterns-established:
  - "_env_int(name, default): canonical pattern for integer env vars in this codebase"
  - "copy_with_size_cap: all bounded file-copy operations in this codebase use this helper"

requirements-completed:
  - INGEST-02

# Metrics
duration: 3min
completed: 2026-04-24
---

# Phase 1 Plan 02: Upload Size Cap Foundation Summary

**`_env_int` + `MAX_UPLOAD_BYTES` in config.py and bounded `copy_with_size_cap` / `UploadSizeCapExceeded` in new `app/core/upload.py` — the 2 GiB stream-tally defense consumed by Plan 03**

## Performance

- **Duration:** ~3 min
- **Started:** 2026-04-24T01:14:41Z
- **Completed:** 2026-04-24T01:16:46Z
- **Tasks:** 2
- **Files modified:** 4 (2 new test files, 1 new module, 1 modified config)

## Accomplishments
- Added `_env_int` helper to `app/core/config.py`: reads env var as integer, raises `RuntimeError` at import time with the variable name on non-numeric input
- Added `MAX_UPLOAD_BYTES: int` constant defaulting to 2 GiB, overridable via `HELIXARCHIVE_MAX_UPLOAD_BYTES`
- Created `app/core/upload.py` with `UploadSizeCapExceeded(Exception)` and `copy_with_size_cap(src, dest, max_bytes, chunk_size=1MiB)` — streams in chunks, tallies bytes, aborts+unlinks on cap breach or any unexpected exception

## Task Commits

Each task was committed atomically:

1. **Task 1 RED: Failing config tests** - `13b9780` (test)
2. **Task 1 GREEN: _env_int + MAX_UPLOAD_BYTES in config.py** - `ffa4ec3` (feat)
3. **Task 2 RED: Failing upload module tests** - `db37b9b` (test)
4. **Task 2 GREEN: Create app/core/upload.py** - `f465d39` (feat)

**Plan metadata:** (docs commit — see below)

_Note: TDD tasks have test → feat commit pairs_

## Files Created/Modified
- `app/core/config.py` — added `_env_int` helper and `MAX_UPLOAD_BYTES: int = 2 GiB` constant
- `app/core/upload.py` — new module: `UploadSizeCapExceeded(Exception)` + `copy_with_size_cap()`
- `tests/test_01_02_config.py` — 5 tests covering default, env override, invalid env, helper importability, existing symbols unchanged
- `tests/test_01_02_upload.py` — 7 tests covering import, exception hierarchy, happy path, over-cap cleanup, mid-stream cleanup, unexpected exception cleanup, logger presence

## Decisions Made
- `UploadSizeCapExceeded` extends `Exception` (not `RuntimeError`) — control-flow signal per PATTERNS.md Pattern C. `RuntimeError` is for subsystem failures; this is an expected condition in normal request processing.
- No local imports in `upload.py` — the module has zero project dependencies, which keeps it purely test-friendly and avoids circular import risk (config → upload circular would be possible if upload imported config).
- `logger` declared in `upload.py` with no Phase 1 calls — CLAUDE.md mandates logger per module; Phase 5 tests may add `logger.debug` calls for tracing the chunk loop.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Plan 03 (Wave 2) can now `from app.core.upload import copy_with_size_cap, UploadSizeCapExceeded` and `from app.core.config import MAX_UPLOAD_BYTES` to wire the bounded copy into `routes.py:upload_vcf`
- No blockers

---
*Phase: 01-truth-layer-correctness*
*Completed: 2026-04-24*
