---
phase: 05-pluggable-annotator-registry-test-suite
plan: "03"
subsystem: testing
tags: [pytest, vcf-parser, dal, routes, testclient, litellm-mock, xfail, escalation]
dependency_graph:
  requires:
    - 05-01 (pytest infrastructure — requirements-dev.txt, .venv pytest install)
    - 05-02 (conftest.py registry-reset autouse fixture)
  provides:
    - tests/test_parser_edge_cases.py: 8 TEST-01 tests (5 pass, 3 xfail ESCALATE-5.1)
    - tests/test_dal.py: 5 TEST-02 tests (all pass)
    - tests/test_routes_api.py: 6 TEST-03 tests (5 pass, 1 xfail ESCALATE-5.1)
  affects:
    - Phase 5.1 (if inserted): INGEST-07, INGEST-11, PLAT-05 bugs scoped from xfail audit trail
    - 05-04 (remaining backend coverage — annotators already done in 05-02)
tech_stack:
  added: []
  patterns:
    - "unittest.mock.patch in routes' namespace (app.api.routes.*) — routes uses 'from x import y' so mock targets the bound name, not source module"
    - "pytest.xfail(reason='ESCALATE-5.1: ...') — non-silent escalation audit trail for Phase 1-4 bugs discovered in Phase 5"
    - "module-scope TestClient fixture with lifespan active — single lifespan startup/teardown per test module"
    - "submit_ingest_job mocked at module scope to prevent background task side-effects during upload tests"
    - "source-inspection tests via pathlib.read_text for SQL contract assertions (no live DB writes needed)"
key_files:
  created:
    - tests/test_parser_edge_cases.py
    - tests/test_dal.py
    - tests/test_routes_api.py
  modified: []
key_decisions:
  - "Mock patch paths target routes' namespace (app.api.routes.copy_with_size_cap, app.api.routes.get_variant) because routes.py uses 'from app.core.X import Y' — standard Python mock convention"
  - "litellm.completion mocked at litellm.completion (package root) since ai.py does lazy 'import litellm' inside explain_variant body"
  - "DAL rollback/BEGIN assertions use source inspection of vcf_parser.py (not database.py) — the transaction lives in process_vcf_file, not the DAL module"
  - "TestClient module-scope fixture runs one lifespan per test module; initialize_database() against real DB works because DuckDB version is compatible"
  - "test_upload_happy_path mocks copy_with_size_cap to avoid writing to filesystem during test"
  - "INGEST-07 (multi-sample), INGEST-11 (nan/inf QUAL), PLAT-05 (health metadata) escalated via xfail — NOT fixed inline per D-07"
patterns-established:
  - "Patch in the namespace where the name is used, not the source module"
  - "xfail with ESCALATE-5.1 prefix as audit trail — enables /gsd-insert-phase 5.1 to scope bug clusters"
requirements-completed:
  - TEST-01
  - TEST-02
  - TEST-03
duration: "~5min"
completed: "2026-04-24"
---

# Phase 05 Plan 03: Backend Test Suite (TEST-01/02/03) Summary

**19-test pytest suite locking VCF parser edge cases, DAL idempotency/indexed-lookup, and API routes (upload/413/explain/health) against Phase 1-4 implementations — 15 pass, 4 xfail with ESCALATE-5.1 audit trails for three Phase 1-4 bugs.**

## Performance

- **Duration:** ~5 min
- **Started:** 2026-04-24T21:10:41Z
- **Completed:** 2026-04-24T21:15:13Z
- **Tasks:** 2
- **Files created:** 3

## Accomplishments

- `tests/test_parser_edge_cases.py` — 8 tests covering symbolic ALT (`<DEL>`), breakend ALT (`[chr2:1000[A`), multi-sample FORMAT (xfail), QUAL=dot/nan/inf, INFO flag-only key (`DB` → `True`), truncated gzip (`EOFError`)
- `tests/test_dal.py` — 5 tests covering get_variant None return, signature contract, idempotency DELETE source inspection, BEGIN+ROLLBACK source inspection, indexed WHERE clause
- `tests/test_routes_api.py` — 6 tests covering health ok, health metadata shape (xfail), upload happy path, 413 size cap, explain 404 (LLM never called), explain happy path (mocked litellm)
- Full suite: 95 passed, 4 xfailed — zero regressions against prior 80-test baseline

## Task Commits

1. **Task 1: test_parser_edge_cases.py (TEST-01)** — `492ef6e` (feat)
2. **Task 2: test_dal.py + test_routes_api.py (TEST-02/03)** — `05f9215` (feat)

## Files Created/Modified

- `tests/test_parser_edge_cases.py` — 8 VCF parser edge-case tests (TEST-01)
- `tests/test_dal.py` — 5 DAL contract tests (TEST-02)
- `tests/test_routes_api.py` — 6 API route tests via TestClient (TEST-03)

## Decisions Made

- **Mock namespace:** `app.api.routes.copy_with_size_cap` and `app.api.routes.get_variant` — routes.py uses `from app.core.X import Y` so mocks must target the bound name in `app.api.routes`, not the source module. Standard Python mock convention.
- **litellm mock path:** `litellm.completion` (package root) — `ai.py` does a lazy `import litellm` inside `explain_variant`'s body, so patching `app.core.ai.litellm` would not work; patching the package-level name does.
- **DAL source inspection targets vcf_parser.py for BEGIN/ROLLBACK:** The transaction is managed in `process_vcf_file` (vcf_parser.py), not in database.py. Source inspection must scan the correct file.
- **TestClient module-scope fixture:** Single lifespan startup per module keeps test execution fast. `initialize_database()` works against the real DB (DuckDB version compatible). `submit_ingest_job` mocked at module scope prevents background ingest side-effects.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed mock patch paths from source-module to routes-namespace**
- **Found during:** Task 2 (test_routes_api.py verification run)
- **Issue:** `patch("app.core.upload.copy_with_size_cap")` and `patch("app.core.database.get_variant")` did not intercept calls in `routes.py` because routes imports those names via `from X import Y` — the binding lives in `app.api.routes`, not the source module.
- **Fix:** Changed all route-level mocks to `app.api.routes.copy_with_size_cap` and `app.api.routes.get_variant` respectively.
- **Files modified:** `tests/test_routes_api.py`
- **Verification:** `.venv/bin/python -m pytest tests/test_routes_api.py -v` → 5 passed, 1 xfailed
- **Committed in:** `05f9215` (Task 2 commit — fixed before commit, not in separate commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 — incorrect mock patch paths)
**Impact on plan:** Necessary correctness fix for test isolation. No scope creep.

## Issues Encountered — Escalated to Phase 5.1

The following Phase 1-4 implementation bugs were discovered during test writing. Per D-07, they are NOT fixed inline. Each is documented with `pytest.xfail(reason="ESCALATE-5.1: ...")` for traceability.

| Bug ID | File | Description | Test |
|--------|------|-------------|------|
| INGEST-07 | app/core/vcf_parser.py | Multi-sample FORMAT columns (9+) silently dropped — `parse_vcf_line` only reads `columns[:8]`; no `samples` or `format` key returned | `test_multi_sample_format_preserved` |
| INGEST-11 | app/core/vcf_parser.py | `QUAL=nan` parsed as `float('nan')` instead of `None` — `float('nan')` breaks standard JSON serialization | `test_qual_nan_coerced` |
| INGEST-11 | app/core/vcf_parser.py | `QUAL=inf` parsed as `float('+inf')` instead of `None` or finite float — not a valid VCF quality score | `test_qual_inf_coerced` |
| PLAT-05 | app/api/routes.py | `/api/health` returns only `{ok, disclaimer}` — missing `version`, `git_sha`, `started_at`, `build_id` required by REQ PLAT-05 | `test_health_metadata_shape` |

**Recommended action:** Run `/gsd-insert-phase 5.1` to scope these four bugs into a targeted fix phase before Phase 6 (Scope-Parity Closure).

## Known Stubs

None — all tests assert against real behavior (pass) or escalate confirmed bugs (xfail). No stubs in test fixtures.

## Threat Flags

No new network endpoints, auth paths, file access patterns, or schema changes introduced. Test fixtures are local to `tmp_path`; no persistence outside test session. T-05-07, T-05-08, T-05-09, T-05-10 mitigations from plan threat register are implemented as specified.

## Self-Check: PASSED

| Item | Status |
|------|--------|
| tests/test_parser_edge_cases.py | FOUND |
| tests/test_dal.py | FOUND |
| tests/test_routes_api.py | FOUND |
| commit 492ef6e (Task 1) | FOUND |
| commit 05f9215 (Task 2) | FOUND |
| Full suite: 95 passed, 4 xfailed | VERIFIED |
