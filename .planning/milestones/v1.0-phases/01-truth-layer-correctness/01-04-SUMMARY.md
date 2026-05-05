---
phase: 01-truth-layer-correctness
plan: "04"
subsystem: database
tags: [duckdb, schema-versioning, migration-policy, startup-guard, logging]

dependency_graph:
  requires:
    - phase: 01-01
      provides: "get_variant and query_variants already in database.py; import block confirmed"
  provides:
    - app/core/database.py:DatabaseVersionError
    - app/core/database.py:_major_minor
    - app/core/database.py:schema_meta (CREATE + seed + version-check inside initialize_database)
    - main.py:lifespan catches DatabaseVersionError and prints to stderr before halting
  affects:
    - Phase 2 (lifespan extended; anyio.TaskGroup will be added inside the same lifespan)
    - Phase 5 (test fixture for PLAT-01 refuse-to-start per D-16)

tech-stack:
  added: []
  patterns:
    - "DatabaseVersionError(RuntimeError) — domain exception for startup guard, follows VCFParseError precedent"
    - "_major_minor(version) — MAJOR.MINOR only compare; patch bumps allowed (D-02)"
    - "schema_meta one-row table — seed-on-first-run, refuse-on-MAJOR.MINOR-mismatch (D-01, D-03)"
    - "lifespan try/except DatabaseVersionError + deliberate print(str(exc), file=sys.stderr) — message lands above uvicorn traceback"
    - "logger = logging.getLogger(__name__) — first logger in the codebase (Pattern G)"

key-files:
  created: []
  modified:
    - app/core/database.py
    - main.py

key-decisions:
  - "D-01: Refuse to start with copy-pasteable mv command on any MAJOR.MINOR mismatch; never auto-rename or auto-migrate genomic data"
  - "D-02: MAJOR.MINOR compare only — patch bumps (same MAJOR.MINOR) are compatible per DuckDB release notes"
  - "D-03: Legacy DB (no schema_meta) is seeded once on first upgrade; not rejected"
  - "D-14: schema_meta schema exact: schema_version INT, duckdb_version_at_create TEXT, applied_at TIMESTAMP DEFAULT now()"
  - "D-15: schema_version starts at 1; no ALTER machinery needed in v1"
  - "Deliberate print() exception: refuse-to-start message must land above uvicorn traceback; logger.critical() lands below it"

requirements-completed:
  - PLAT-01
  - PLAT-02

duration: 5min
completed: "2026-04-24"
---

# Phase 1 Plan 4: schema_meta + DatabaseVersionError + lifespan refuse-to-start Summary

**MAJOR.MINOR DuckDB version guard via schema_meta table — seeds on first run, refuses startup with copy-pasteable mv command on incompatible version**

## Performance

- **Duration:** ~5 min
- **Started:** 2026-04-24T01:22:00Z
- **Completed:** 2026-04-24T01:26:59Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- `schema_meta(schema_version INT, duckdb_version_at_create TEXT, applied_at TIMESTAMP)` table added to `initialize_database()` — seeds automatically on first run (new DB or brownfield legacy DB)
- `DatabaseVersionError(RuntimeError)` + `_major_minor(version)` helper established in `database.py`; version mismatch raises with relative path + copy-pasteable `mv ... .bak-<UTC-ISO-timestamp>` shell command
- `main.py` lifespan catches `DatabaseVersionError`, prints to `sys.stderr` (deliberate CLAUDE.md exception so message lands above uvicorn traceback), then re-raises to halt startup cleanly

## Task Commits

1. **Task 1: schema_meta + DatabaseVersionError + _major_minor in database.py** - `2eba997` (feat)
2. **Task 2: Wire DatabaseVersionError into main.py lifespan** - `a0ce03f` (feat)

## Files Created/Modified

- `app/core/database.py` — added `logging` import, `datetime`/`timezone` import, module-level `logger`, `DatabaseVersionError(RuntimeError)`, `_major_minor(version: str) -> tuple[int, int]`, `schema_meta` CREATE TABLE, seed-or-refuse logic inside `initialize_database()`
- `main.py` — added `import sys`, `DatabaseVersionError` to database import, `try/except DatabaseVersionError` wrapping `initialize_database()` in lifespan with `print(str(exc), file=sys.stderr)` + `raise`

## Decisions Made

- D-01: Refuse-to-start is the only policy for MAJOR.MINOR mismatch; auto-rename rejected as it could silently destroy genomic data without user awareness
- D-02: MAJOR.MINOR compare only — `"1.4.1"` vs `"1.4.4"` compatible; `"1.4.x"` vs `"1.5.x"` not — patch bumps preserve DuckDB file format
- D-03: Brownfield seed (pre-versioning DB gets schema_meta inserted once with current duckdb.__version__); emits `logger.warning` per exact D-03 wording
- The `print()` in lifespan is the single documented CLAUDE.md exception to the no-print rule — it ensures the user-facing refuse-to-start message appears before uvicorn's own traceback output

## Deviations from Plan

None — plan executed exactly as written.

## Known Stubs

None — both functions are fully wired end-to-end.

## Threat Flags

No new surface beyond the plan's threat model. T-04-03 mitigation verified: error message uses relative path `app/data/helixarchive.duckdb` (not absolute filesystem path).

## Issues Encountered

None.

## Next Phase Readiness

- All Phase 1 plans now complete (01-01 through 01-04)
- Phase 1 success criteria 4 satisfied: starting server against incompatible DuckDB version halts with copy-pasteable mv command
- Phase 2 (Background-Job Primitive) can begin; lifespan is the integration point for anyio.TaskGroup

## Self-Check: PASSED

| Item | Result |
|------|--------|
| `app/core/database.py` schema_meta CREATE | FOUND (line 87) |
| `DatabaseVersionError(RuntimeError)` class | FOUND |
| `_major_minor` helper | FOUND |
| `main.py` except DatabaseVersionError | FOUND (line 22) |
| `main.py` sys.stderr | FOUND (line 26) |
| `main.py` yield present | FOUND |
| `main.py` CORSMiddleware intact | FOUND |
| `python -c "import main"` | PASS |
| `python -c "from app.core.database import DatabaseVersionError"` | PASS |
| Commit `2eba997` (feat database) | FOUND |
| Commit `a0ce03f` (feat main.py) | FOUND |
| All 10 plan success criteria | PASS |

---
*Phase: 01-truth-layer-correctness*
*Completed: 2026-04-24*
