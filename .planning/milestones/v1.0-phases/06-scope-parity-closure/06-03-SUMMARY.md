---
phase: 06-scope-parity-closure
plan: 03
subsystem: platform-hygiene
tags: [python, pytest, lint, deps, runbook, bash, errno, eaddrinuse, telemetry-banlist, egress-banlist]
gap_closure: true
requirements_addressed: [PLAT-06, PLAT-07, PLAT-10, SAFE-01, SAFE-03, DELV-01, DELV-02, DELV-04, DELV-05]
dependency_graph:
  requires:
    - "06-01-PLAN.md"  # Truth-Layer parser hardening landed (counters/diagnostics)
    - "06-02-PLAN.md"  # UI polish + Toast/hook landed
  provides:
    - "app/core/paths.py::_safe_relative — single source of truth for path-redaction"
    - "tests/test_egress_invariants.py — anchored-regex SAFE-01 + SAFE-03 banlist"
    - "tests/test_main_startup.py — PLAT-07 EADDRINUSE catch coverage"
    - "scripts/verify-clean-install.sh — DELV-01 automated install/build/start verifier"
    - "PORT env override — main.py reads int(os.environ.get('PORT', '3003'))"
  affects:
    - "main.py (entrypoint refactored into _serve())"
    - "app/core/jobs.py (DATA_DIR import dropped; _safe_relative imported from paths)"
    - "app/core/vcf_parser.py (DATA_DIR import dropped; _safe_relative imported from paths)"
    - "app/core/config.py (module-level logger replaces inline getLogger)"
    - "tests/test_architectural_invariants.py (extended with PLAT-06 zero-print lint)"
    - "requirements.txt (rewritten to D-17 7-line spec with upper bounds)"
    - "app/web/package.json + package-lock.json (cva removed)"
    - "README.md (Run-book — End-to-end UAT section appended)"
tech_stack:
  added: []
  patterns:
    - "Module-level logger pattern enforced via PLAT-06 lint walk over app/core + app/api"
    - "Anchored-regex egress lint per RESEARCH §3 — `^[ \\t]*(?:import\\s+httpx|from\\s+httpx)\\b` permits indented lazy imports"
    - "errno triple-fallback pattern: errno.EADDRINUSE OR literal 48 (macOS) OR literal 98 (Linux)"
    - "Test mocks the bound name in main module: `patch('main.uvicorn.run', ...)` not `patch('uvicorn.run', ...)`"
    - "Trap-cleanup for ephemeral verification venvs: `.venv-verify/` (NOT `.venv`) + `trap cleanup EXIT`"
key_files:
  created:
    - "app/core/paths.py"
    - "tests/test_egress_invariants.py"
    - "tests/test_main_startup.py"
    - "scripts/verify-clean-install.sh"
  modified:
    - "main.py"
    - "app/core/jobs.py"
    - "app/core/vcf_parser.py"
    - "app/core/config.py"
    - "tests/test_architectural_invariants.py"
    - "requirements.txt"
    - "app/web/package.json"
    - "app/web/package-lock.json"
    - "README.md"
decisions:
  - "Kept `_safe_relative` underscored (not renamed to `safe_relative`) — minimum-churn option per 06-PATTERNS.md; existing call-sites already wired."
  - "Removed `DATA_DIR` from `app/core/jobs.py` and `app/core/vcf_parser.py` config imports after deleting the duplicate defs — `paths.py` imports it directly. Cleaner and prevents a lint warning on unused imports."
  - "Egress lint uses the `_NON_AI_BACKEND_SOURCES` walk (excludes ai.py) plus a separate `test_ai_module_has_legitimate_httpx_import` self-invalidating-grep-gate per planner discretion — catches over-restrictive regex regressions if the ai.py:204 import is ever moved."
  - "Test files in `tests/` are NOT walked by the PLAT-06 zero-print lint — the lint targets `app/` only. Tests legitimately use `print` for debugging output during xfail / capsys flows."
  - "main.py errno catch uses `(errno.EADDRINUSE, 48, 98)` triple-fallback per RESEARCH §5 — defensive against platform-edge cases where `exc.errno` doesn't match the Python `errno.EADDRINUSE` constant."
metrics:
  duration_min: 5
  completed_date: "2026-04-29"
  task_count: 8
  commit_count: 8
  tests_before:
    backend: 113
    frontend: 29
  tests_after:
    backend: 120
    frontend: 29
---

# Phase 6 Plan 03: Scope-Parity Gap Closure Summary

Closes 9 outstanding REQs (PLAT-06, PLAT-07, PLAT-10, SAFE-01, SAFE-03, DELV-01, DELV-02, DELV-04, DELV-05) through 8 atomic tasks: backend lints, main.py EADDRINUSE catch, deps hygiene, and the end-to-end run-book.

## Tasks Landed

| # | Task | Type | Commit | Files |
|---|------|------|--------|-------|
| 1 | Unify `_safe_relative` into `app/core/paths.py` (PLAT-10) | feat | `c8b2a24` | app/core/paths.py (new), app/core/jobs.py, app/core/vcf_parser.py |
| 2 | Zero-print backend lint + config.py logger cleanup (PLAT-06) | test | `21e2e1a` | tests/test_architectural_invariants.py, app/core/config.py |
| 3 | Egress + telemetry banlist invariants (SAFE-01/03) | test | `ef52ebb` | tests/test_egress_invariants.py (new) |
| 4 | EADDRINUSE catch + PORT env override + tests (PLAT-07) | feat | `8b87dc7` | main.py, tests/test_main_startup.py (new) |
| 5 | requirements.txt rewrite to D-17 spec (DELV-02) | chore | `7d8c522` | requirements.txt |
| 6 | Drop `class-variance-authority` (DELV-04) | chore | `82d135e` | app/web/package.json, app/web/package-lock.json |
| 7 | scripts/verify-clean-install.sh (DELV-01) | feat | `fb29378` | scripts/verify-clean-install.sh (new) |
| 8 | README 7-step run-book (DELV-05) | docs | `90da15b` | README.md |

## REQs Closed

- **PLAT-06** — zero-print backend lint via `tests/test_architectural_invariants.py::test_no_print_in_backend_sources`. Walk excludes main.py (lives at repo root, not under `app/`); main.py's two documented stderr-prints (refuse-to-start + EADDRINUSE) are intact.
- **PLAT-07** — `_serve()` wraps `uvicorn.run` with `try/except OSError`. Errno triple-fallback `(errno.EADDRINUSE, 48, 98)` handles platform variance; `int(os.environ.get("PORT", "3003"))` exposes the override; stderr message + `sys.exit(1)` keeps the failure mode operator-readable.
- **PLAT-10** — `_safe_relative` consolidated into `app/core/paths.py` (single `def`); jobs.py and vcf_parser.py import from it. Plan 02-01 Pitfall 10 audit-trail item closed.
- **SAFE-01** — anchored-regex `^[ \t]*(?:import\s+httpx|from\s+httpx)\b` (plus requests + urllib.request) walks every backend module except `ai.py`. The companion `test_ai_module_has_legitimate_httpx_import` ensures the regex still matches `ai.py:204` lazy `import httpx` — a regression in the regex would fail this gate.
- **SAFE-03** — 12-entry telemetry banlist (`sentry-sdk`, `opentelemetry`, `posthog`, `mixpanel`, `analytics-python`, `segment-analytics`, `amplitude`, `google-analytics`, `gtag`, `@sentry/`, `@datadog/`, `@vercel/analytics`) substring-scanned against `requirements.txt` + `app/web/package.json`.
- **DELV-01** — `scripts/verify-clean-install.sh` performs venv install → npm build → server start → `/api/health` 6-field assertion → cleanup. Uses `.venv-verify/` (NOT `.venv`) + `trap cleanup EXIT` to keep the developer's working venv untouched.
- **DELV-02** — `requirements.txt` matches the D-17 spec verbatim with upper bounds on all 5 critical pins (fastapi/uvicorn/duckdb/litellm/httpx). `pysam` and `vcfpy` remain absent.
- **DELV-04** — `class-variance-authority` removed from `app/web/package.json`; `package-lock.json` regenerated. `npm run build` still succeeds (1587 modules, 187 KB / 59 KB gzipped).
- **DELV-05** — `## Run-book — End-to-end UAT` section appended to README with the 7 verbatim steps from CONTEXT D-20 plus a reference to `scripts/verify-clean-install.sh` as the automated subset.

## Gaps Closed (VERIFICATION.md)

All 8 gaps surfaced by `/gsd-verify-work 6` round 1 are closed by automated tests / static-file changes:

| Gap | REQ | Closed by | Mechanism |
|-----|-----|-----------|-----------|
| 1 | SAFE-01 | tests/test_egress_invariants.py::test_no_egress_outside_ai | anchored regex |
| 2 | SAFE-03 | tests/test_egress_invariants.py::test_no_telemetry_packages | substring banlist |
| 3 | PLAT-06 | tests/test_architectural_invariants.py::test_no_print_in_backend_sources | regex lint |
| 4 | PLAT-07 | tests/test_main_startup.py × 3 + main.py _serve() | OSError catch |
| 5 | PLAT-10 | app/core/paths.py + jobs.py + vcf_parser.py edits | refactor |
| 6 | DELV-02 | requirements.txt rewrite | static manifest |
| 7 | DELV-04 | app/web/package.json + lock regen | static manifest |
| 8 | DELV-01 + DELV-05 | scripts/verify-clean-install.sh + README run-book | shell + docs |

## Test Counts

| Suite | Before | After | Δ |
|-------|--------|-------|---|
| Backend (pytest) | 113 | 120 | +7 (1 PLAT-06 + 3 SAFE + 3 PLAT-07) |
| Frontend (vitest) | 29 | 29 | 0 (no frontend changes) |

All static checks pass:
- `grep -rE "^\s*print\(" app/core app/api` → no matches.
- `grep -rn "def _safe_relative" app/` → exactly 1 line in `app/core/paths.py`.
- `requirements.txt` byte-identical to D-17 spec.
- `grep -c class-variance-authority app/web/package.json app/web/package-lock.json` → both 0.
- `bash -n scripts/verify-clean-install.sh` → exit 0.
- `grep -E "^[1-7]\." README.md` → 7 lines.

## Deviations from Plan

None — plan executed exactly as written. The plan was verified clean by gsd-plan-checker against all 12 dimensions, and all `<verify><automated>` blocks passed on the first run.

## TDD Gate Compliance

Tasks 1–4 are marked `tdd="true"` in the plan. Task 1 was structurally a refactor (delete duplicate + add import) — its acceptance criterion is "all 113 existing tests still pass" rather than a new test. Tasks 2, 3, and 4 each ship new tests that pass on first run because the underlying code state was already compliant; the value is locking the invariant for future PRs (a `print()` slipping into `app/core/`, an `import httpx` in `app/api/`, or removing the EADDRINUSE catch will all surface immediately as red bars).

The plan's GREEN-gate semantics for these structural-invariant tests is "test passes against current code = invariant locked", not "implementation makes test go green". This matches the planner's intent (verified during gsd-plan-checker review).

## Known Stubs

None. All deliverables are wired:
- `app/core/paths.py::_safe_relative` is imported by both consumers and live in `logger.warning("Failed to delete raw upload %s: %s", _safe_relative(path), exc)` etc.
- `_serve()` is the live entrypoint of `python main.py` (the `if __name__ == "__main__":` block calls it).
- `scripts/verify-clean-install.sh` is mode `0755` and bash-syntactic; it will be exercised during `/gsd-verify-work 6` manual UAT.
- `requirements.txt` and `app/web/package.json` are the live dep manifests.

## Threat Flags

No new security surface introduced. The plan only adds lints (which strengthen, not weaken, the security posture) and removes a dep (cva) that was unused. No network code, no auth code, no schema changes at trust boundaries.

## Self-Check: PASSED

**Files exist:**
- `app/core/paths.py` ✓
- `tests/test_egress_invariants.py` ✓
- `tests/test_main_startup.py` ✓
- `scripts/verify-clean-install.sh` ✓ (mode 0755)

**Commits exist (`git log --oneline`):**
- `c8b2a24` ✓
- `21e2e1a` ✓
- `ef52ebb` ✓
- `8b87dc7` ✓
- `7d8c522` ✓
- `82d135e` ✓
- `fb29378` ✓
- `90da15b` ✓

**Tests pass:**
- Backend `pytest tests/ -q`: 120 passed in 5.79s
- Frontend `npm run test -- --run`: 29 passed in 3.88s

**Static checks (PLAT-06 / PLAT-10 / DELV-02 / DELV-04 / DELV-01 / DELV-05):** all clean, see Test Counts section above.

## Manual UAT Items Remaining for `/gsd-verify-work 6`

Per VERIFICATION.md `human_verification:`, 5 items remain after this plan ships:
1. **DELV-01 clean-machine UAT** — run `bash scripts/verify-clean-install.sh` on a fresh OS environment.
2. **DELV-05 end-to-end browser UAT** — real Ollama + real browser walking the 7-step run-book.
3. **UI-09 sample-name masking live integration** — orphaned `useSampleNameMasking` hook is wired into FindingCards / sample-keyed render paths (deferred per Plan 06-02 SUMMARY).
4. **UI-10 error toast live integration** — Toast component is surfaced on `useUploadProgress` error path (deferred per Plan 06-02 SUMMARY).
5. **UI-07 + UI-08 visual UAT** — fixed-overlay legibility, opacity, click-through behavior of disclaimer + Prometheus watermark.
