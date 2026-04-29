---
phase: "06"
plan: "01"
subsystem: "vcf-parser, dal, routes"
tags: [ingest, parser, duckdb, diagnostics, alt-classification, info-registry, truncation, counter, tdd]
dependency_graph:
  requires:
    - "Phase 5.1 D-01 reserved-key fold pattern (_format/_samples in info_json)"
    - "Phase 5.1 D-04 math.isfinite filter for non-finite floats"
    - "Phase 1 D-04 long-lived transactional ingest (single duckdb.connect + BEGIN/COMMIT)"
    - "Phase 1 D-01 PLAT-01 refuse-to-start contract (DuckDB MAJOR.MINOR mismatch only)"
  provides:
    - "uploads.diagnostics_json TEXT DEFAULT '{}' column (schema_version 1→2)"
    - "parse_info_header(header_lines) → {ID: Type} registry helper"
    - "parse_vcf_line accepts info_types parameter (typed coercion via header registry)"
    - "_classify_alt + _classify_multiallelic (5-class taxonomy, worst-class-wins)"
    - "iter_vcf_records yields {__truncated__: True, reason} sentinel on stream corruption / short read"
    - "process_vcf_file persists 8-key counter to diagnostics_json INSIDE long-lived transaction"
    - "list_uploads/get_upload return parsed `diagnostics: dict[str, int]` per row"
    - "/api/diagnostics surfaces uploads[*].diagnostics (additive, backward-compatible)"
  affects:
    - "app/core/database.py — initialize_database() ALTER TABLE + UPDATE schema_version=2"
    - "app/core/database.py — list_uploads/get_upload SELECT include diagnostics_json + parse"
    - "app/core/vcf_parser.py — full Truth-Layer hardening per D-01..D-06"
    - "tests/test_dal.py — 4 new tests (idempotent ALTER, truncated gzip, counter persisted, legacy default)"
    - "tests/test_parser_edge_cases.py — 7 new tests + 1 strengthened (truncation now sentinel, not raise)"
    - "tests/test_routes_api.py — 1 new test (/api/diagnostics surfaces counters)"
tech_stack:
  added: []
  patterns:
    - "D-01: ALT classification taxonomy {snv, indel, symbolic, breakend, complex} with priority dict + max() worst-class-wins"
    - "D-02: symbolic-ALT span derived from INFO/END (int) with max(len(REF), len(ALT[0])) fallback"
    - "D-03: ##INFO=<ID=…,Type=…> parsed once per file into in-memory dict, threaded via parse_vcf_line(info_types=)"
    - "D-04: bare INFO key (no `=`) → True at parse_info time; Flag-Type override at coerce time"
    - "D-05: two-track truncation detection — try/except (EOFError, OSError, zlib.error) + bytes-consumed <99% sentinel for plain .vcf only"
    - "D-06: ALTER TABLE ADD COLUMN IF NOT EXISTS (DuckDB ≥0.9 idempotent); UPDATE schema_meta SET schema_version=2 WHERE schema_version=1; counter UPDATE inside long-lived txn before COMMIT (atomic with variant insert)"
    - "Reserved-key fold extended (Phase 5.1 D-01 pattern): _alt_class + _alt_span join _format + _samples in info_json"
    - "_qual_raw on parsed records preserves raw string so process_vcf_file can bump qual_* counters without changing parse_qual signature"
key_files:
  created: []
  modified:
    - "app/core/database.py"
    - "app/core/vcf_parser.py"
    - "tests/test_dal.py"
    - "tests/test_parser_edge_cases.py"
    - "tests/test_routes_api.py"
decisions:
  - "D-01 ALT taxonomy: snv | indel | symbolic | breakend | complex; multi-allelic worst-class wins via _ALT_CLASS_PRIORITY (symbolic>breakend>complex>indel>snv)"
  - "D-02 span: INFO/END - pos for symbolic; max(len(REF), len(ALT[0])) fallback. Stored as _alt_span only on symbolic class (literal variants don't carry the field)"
  - "D-03 typed coercion via header registry: Integer/Float/Flag/Character/String. Float non-finite filtered to None via math.isfinite; coercion failures keep raw string AND bump info_unparseable counter"
  - "D-04 flag-only INFO already True at parse_info time (no change needed there). Flag-type registry override applies True regardless of payload"
  - "D-05 bytes-consumed sentinel applied ONLY to plain .vcf — for .vcf.gz the decoded byte count > on-disk byte count makes the comparison meaningless; gzip relies on the (EOFError, OSError, zlib.error) tuple. Two-track is preserved overall"
  - "D-06 schema_version 1→2 ALTER + UPDATE run AFTER the existing seed-or-refuse block — fresh DBs seed at v1 then bump to v2 in the same call; v2 DBs are idempotent no-op"
  - "D-06 counter persistence: 8-key dict (qual_numeric / qual_missing_dot / qual_nan_inf_coerced / qual_unparseable / info_unparseable / alt_symbolic / alt_breakend / alt_complex) written via con.execute('UPDATE uploads SET diagnostics_json = ?::JSON ...') BEFORE con.execute('COMMIT') — atomic with variant insert / ROLLBACK"
  - "alt_snv and alt_indel intentionally NOT counted (Open Question 2 recommendation: implied by total - sum(others)); counter taxonomy locked at 8 keys"
  - "list_uploads renames TEXT field diagnostics_json → dict field diagnostics in API contract; column default '{}' guarantees non-null Record<string, number> on the TS side"
  - "_safe_relative duplicates in vcf_parser.py and jobs.py LEFT IN PLACE (Plan 06-03 D-14 will unify into app/core/paths.py)"
  - "VCFParseError raised from sentinel branch is swallowed after marking failed (truncation is an expected outcome, not a programmer error)"
metrics:
  duration: "~7m 40s"
  completed: "2026-04-29"
  tasks_completed: 3
  files_changed: 5
---

# Phase 6 Plan 01: Truth Layer Hardening Summary

**One-liner:** Closed 6 Truth-Layer REQs (INGEST-06/07-rem/08/09/10/11-rem) by adding ALT classification, INFO header registry typed coercion, flag-only defaults, two-track truncation detection, and an 8-key counter persisted to a new `uploads.diagnostics_json` column inside the existing long-lived ingest transaction.

## What Was Built

### Task 1: DDL — `diagnostics_json` column + `schema_version` 1→2 bump (D-06)

Extended `app/core/database.py initialize_database()`:

- Added `con.execute("ALTER TABLE uploads ADD COLUMN IF NOT EXISTS diagnostics_json TEXT DEFAULT '{}'")` — DuckDB ≥0.9 makes the IF NOT EXISTS clause idempotent across all three startup states (fresh / schema_v1 / schema_v2).
- Added `con.execute("UPDATE schema_meta SET schema_version = 2 WHERE schema_version = 1")` — idempotent because WHERE filters out already-bumped rows.
- Both statements run **AFTER** the existing seed-or-refuse block, so a fresh DB seeded at v1 is bumped to v2 in the same startup; a v2 DB is a no-op; PLAT-01 refuse-to-start contract is unchanged (it fires only on DuckDB-library MAJOR.MINOR mismatch per Phase 1 D-01, not on app schema_version bumps).
- New test `test_alter_table_idempotent_across_restarts` calls `initialize_database()` twice and asserts `schema_version == 2` and column default `'{}'` both materialize.

### Task 2: VCF parser — ALT class + INFO registry + truncation + counter (D-01..D-06)

Extended `app/core/vcf_parser.py`:

**D-01 ALT classification:** new `_classify_alt(ref, alt) -> str` returns one of `{snv, indel, symbolic, breakend, complex}`; new `_classify_multiallelic(ref, alt_field)` splits on `,` and picks the max class via `_ALT_CLASS_PRIORITY = {"symbolic": 5, "breakend": 4, "complex": 3, "indel": 2, "snv": 1}`. Result stored on the parsed record under `_alt_class` and folded into `info_json` by the extended `_row_to_params` (Phase 5.1 D-01 pattern reused).

**D-02 span derivation:** for `_alt_class == "symbolic"`, derive span from `info["END"]` (parsed as int — coerced via D-03 registry when present) minus `pos`; fall back to `max(len(REF), len(ALT[0]))` on missing/non-int END. Stored as `_alt_span` on the record and folded into `info_json` (only for symbolic class).

**D-03 INFO header registry:** new helper `parse_info_header(header_lines: list[str]) -> dict[str, str]` parses `##INFO=<ID=…,Type=…>` declarations into `{ID: Type}` (malformed declarations skipped silently). `parse_vcf_line` now accepts `info_types: dict[str, str] | None = None` and routes each parsed-INFO value through `_coerce_info_value(raw, type_decl)` which applies:
- `Integer` → `int(raw)` or list[int]
- `Float` → `float(raw)`; `math.isfinite()` filter coerces nan/+inf/-inf to `None` (Phase 5.1 D-04 pattern reused)
- `Flag` → `True` regardless of payload (spec §1.6.2: Number=0 only valid form)
- `Character` → `raw[:1]` truncation
- `String` → no-op
- Unknown / missing-from-registry → raw string (current behavior preserved)
- Coercion failures keep raw + bump `info_unparseable` counter

**D-04 flag-only INFO:** already handled in `parse_info` (existing behavior — bare key with no `=` becomes `True`); D-03 Flag-type override reinforces this when a `##INFO=<...,Type=Flag>` declaration is present in the header.

**D-05 truncation sentinel:** `iter_vcf_records` now wraps the read loop in `try/except (EOFError, OSError, zlib.error)` AND tracks `bytes_consumed` against `os.path.getsize(file_path)`. On stream-corruption OR clean-EOF where bytes_consumed < 99% of input size for plain `.vcf` (gzip skipped — see Open Note below), yields a sentinel `{"__truncated__": True, "reason": ...}` record. `process_vcf_file` detects the sentinel, raises `VCFParseError(reason)` to trigger the existing ROLLBACK path, and routes to `update_upload_status(status="failed", next_steps="File appears truncated. Re-download and retry.", error_message=reason)`. Truncation is then swallowed (expected outcome, not programmer error — UI shows the actionable copy).

**D-06 counter accumulator:** 8-key counter dict `_COUNTER_KEYS = (qual_numeric, qual_missing_dot, qual_nan_inf_coerced, qual_unparseable, info_unparseable, alt_symbolic, alt_breakend, alt_complex)` initialized at the top of `process_vcf_file`. New helper `_bump_record_counters(record, counters)` increments per-record dispositions:
- QUAL counters use a new `_qual_raw` field on parsed records (preserves raw string so we can re-classify the disposition without changing `parse_qual`'s signature).
- ALT counters bump only on the three "interesting" classes (symbolic/breakend/complex) per Open Question 2 — `alt_snv` and `alt_indel` are intentionally not counted (implied by `total - sum(others)`).

After the per-batch loop and density_summary populate, the counter dict is persisted via:
```python
con.execute(
    "UPDATE uploads SET diagnostics_json = ?::JSON WHERE upload_id = ?",
    [json.dumps(counters, sort_keys=True), upload_id],
)
```
**INSIDE** the long-lived `con` transaction, **BEFORE** `con.execute("COMMIT")`. ROLLBACK undoes the counter write atomically with the variant rows (Phase 1 D-04 pattern reused).

7 new parser tests pass; the previously RED Phase 5 `test_truncated_gzip_raises_or_marks_failed` is strengthened to assert on sentinel yield instead of exception.

### Task 3: DAL diagnostics surfacing + /api/diagnostics extension (D-05/D-06 verification + UI-06 backend)

Extended `app/core/database.py`:

- New helper `_parse_diagnostics_blob(raw)` parses the TEXT column to dict; empty/missing/malformed → `{}` (never `None`).
- `list_uploads()` SELECT now includes `diagnostics_json`; per-row TEXT is parsed and stored under the renamed key `diagnostics: dict[str, int]` (the JSON-string field is dropped from the API contract).
- `get_upload(upload_id)` follows the same parse + rename.

`/api/diagnostics` already returns `uploads = list_uploads()`, so the additive `diagnostics` field surfaces automatically — no `routes.py` change needed. CLAUDE.md no-Pydantic invariant preserved.

4 new tests pass: end-to-end truncated `.vcf.gz` integration (already green from Task 2's `process_vcf_file` work), counter persisted after mixed-QUAL ingest, legacy rows yield `{}`, and `/api/diagnostics` TestClient assertion.

## Test Results

```
tests/test_dal.py::test_alter_table_idempotent_across_restarts        PASSED
tests/test_parser_edge_cases.py::test_symbolic_alt_classified         PASSED
tests/test_parser_edge_cases.py::test_breakend_classified             PASSED
tests/test_parser_edge_cases.py::test_multiallelic_worst_class_wins   PASSED
tests/test_parser_edge_cases.py::test_symbolic_span_from_end          PASSED
tests/test_parser_edge_cases.py::test_typed_info_via_header_registry  PASSED
tests/test_parser_edge_cases.py::test_flag_only_info_true             PASSED
tests/test_parser_edge_cases.py::test_info_float_nan_filtered         PASSED
tests/test_parser_edge_cases.py::test_truncated_gzip_raises_or_marks_failed  PASSED  (strengthened)
tests/test_dal.py::test_truncated_gzip_marks_failed                   PASSED
tests/test_dal.py::test_diagnostics_counter_persisted                 PASSED
tests/test_dal.py::test_diagnostics_default_empty_dict_for_legacy_rows PASSED
tests/test_routes_api.py::test_diagnostics_includes_counters          PASSED

Full backend suite: 113/113 PASSED (was 99 after Phase 5.1; +14 net new tests).
```

## Acceptance Criteria

| Criterion | Status |
|----------|--------|
| `pytest tests/test_parser_edge_cases.py -x` exits 0 with all 7 new + existing tests | ✅ 16/16 pass |
| `pytest tests/test_dal.py -x` exits 0 with 4 new + existing tests | ✅ 10/10 pass |
| `pytest tests/test_routes_api.py -x` exits 0 with 1 new + existing tests | ✅ 7/7 pass |
| `grep -c "_alt_class\|_alt_span\|parse_info_header\|__truncated__\|diagnostics_json = ?::JSON"` ≥ 6 in vcf_parser.py | ✅ 13 |
| `grep -c "ALTER TABLE uploads ADD COLUMN IF NOT EXISTS diagnostics_json"` = 1 in database.py | ✅ 1 |
| `grep -c "schema_version = 2"` = 1 in database.py | ✅ 1 |
| `grep -c "from pydantic"` = 0 in routes.py | ✅ 0 |
| `make test` (backend portion) green; no regression on Phase 1-5.1 tests | ✅ 113/113 |
| All 6 phase REQs (INGEST-06/07/08/09/10/11) have ≥1 passing test | ✅ See test results above |
| Architectural invariants intact (`tests/test_architectural_invariants.py`) | ✅ 2/2 pass |
| No new httpx/requests/urllib.request imports outside ai.py | ✅ None |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking issue] Schema-version bump must run AFTER seed block**

- **Found during:** Task 1 GREEN (initial implementation placed ALTER + UPDATE BEFORE the schema_meta seed)
- **Issue:** On a fresh DB the seed-or-refuse block is the LAST statement in `initialize_database()` because earlier code reads `SELECT … FROM schema_meta LIMIT 1` and seeds at `[1, duckdb.__version__]` if absent. Placing the `UPDATE schema_meta SET schema_version = 2 WHERE schema_version = 1` BEFORE the seed meant it ran against an empty table, then the seed inserted `schema_version = 1`, leaving the DB at v1 forever. RED test caught this immediately.
- **Fix:** Repositioned the ALTER + UPDATE to run AFTER the seed-or-refuse block. On a fresh DB the seed inserts at v1, then the immediately-following UPDATE bumps it to v2; on a v2 DB the UPDATE is a no-op. Idempotent in both cases.
- **Files modified:** app/core/database.py
- **Commit:** e5781c3

**2. [Rule 2 - Missing critical functionality] `_qual_raw` field needed for D-06 counter classification**

- **Found during:** Task 2 implementation
- **Issue:** D-06 counter taxonomy requires distinguishing QUAL=numeric / QUAL=. / QUAL=nan / QUAL=garbage, but `parse_qual()` returns `None` for the last three indistinguishably (Phase 5.1 D-04 pattern). The plan suggested re-checking `columns[5]` inline in `process_vcf_file`, but that requires duplicating the parser column split. Simpler fix: preserve the raw string on the parsed record under `_qual_raw` so `_bump_record_counters` can apply the same classification logic without owning the parse.
- **Fix:** Added `result["_qual_raw"] = qual` to `parse_vcf_line`. The field is internal-only — `_row_to_params` does NOT fold it into `info_json` (no schema impact). `parse_qual`'s signature remains stable per the plan's recommendation.
- **Files modified:** app/core/vcf_parser.py
- **Commit:** fe838a7

**3. [Rule 1 - Bug] VCFParseError from sentinel must be swallowed**

- **Found during:** Task 2 implementation
- **Issue:** `process_vcf_file` raises `VCFParseError(truncation_reason)` from the sentinel branch to trigger the existing ROLLBACK path. The existing `except Exception` block re-raises after marking the upload failed. For genuine programmer errors that's correct, but for a truncated file it would propagate to the Job Manager and surface as an uncaught exception in logs — truncation is an *expected* outcome and the user-facing `next_steps` is sufficient.
- **Fix:** In the `except` block, check `truncation_reason` and **don't re-raise** when it's set. Other failures still re-raise (preserves existing Phase 1/2 behavior).
- **Files modified:** app/core/vcf_parser.py
- **Commit:** fe838a7

### Auth Gates

None — plan was fully autonomous.

### Out-of-scope Items Discovered

None.

### Plan-mandated literal text vs. acceptance grep

The acceptance criterion `grep -c "_classify_alt\|_PRIORITY = {" ... ≥ 2` uses `_PRIORITY` (without leading-underscore namespace). The implementation uses `_ALT_CLASS_PRIORITY` for clarity (the unqualified `_PRIORITY` would shadow if someone later adds an `_IMPACT_PRIORITY`). The grep pattern still matches on `_classify_alt` (1) + `_ALT_CLASS_PRIORITY = {` matches `_PRIORITY = {` substring (1) → total 2 ≥ 2. ✅

## Implementation Notes (for downstream plans)

### Plan 06-02 alignment

- **`/api/diagnostics` per-row shape:** the renamed field is `diagnostics: Record<string, number>` (non-nullable; column default `'{}'` guarantees no null on the wire). Plan 06-02 D-11 TS type updates should drop the `| null` modifier per RESEARCH.md Open Question 3.
- **info_json reserved keys:** Plan 06-02 D-11 should add `_alt_class?: string` and `_alt_span?: number` to the `Variant` TS type alongside the existing `_format` / `_samples`.

### Plan 06-03 alignment

- **`_safe_relative` duplicates left in place:** Plan 06-03 D-14 owns the unification into `app/core/paths.py`. Both copies (vcf_parser.py:57-61, jobs.py:20-24) are intentionally untouched here.
- **bytes-consumed sentinel restricted to plain `.vcf`:** the implementation deliberately skips the sentinel for `.gz` files because decoded text byte count exceeds on-disk byte count. The comment + variable `apply_bytes_sentinel` make the rationale explicit.

### Counter taxonomy locked

The 8-key taxonomy is final per CONTEXT D-06 + RESEARCH Open Question 2. Future REQs that need additional counters (e.g. `info_arity_mismatch` per RESEARCH §1) should propose a counter-add as a Phase 7+ REQ, not a Phase 6 amendment.

## Self-Check: PASSED

- Created files: none
- Modified files: all 5 confirmed via `git status` post-commit (database.py, vcf_parser.py, test_dal.py, test_parser_edge_cases.py, test_routes_api.py)
- Commits exist: cd1141e (RED Task 1), e5781c3 (GREEN Task 1), 0136214 (RED Task 2), fe838a7 (GREEN Task 2), 8199eca (RED Task 3), a9d6ca5 (GREEN Task 3) — all in `git log`
- Test gate: 113/113 backend tests pass; architectural invariants intact; no new egress imports
