---
status: gaps_found
phase: 06-scope-parity-closure
score_verified: 12/20
verified_at: 2026-04-29T23:56:26Z
gaps:
  - truth: "Architectural egress lint test asserts no module outside app/core/ai.py imports requests / httpx.Client / urllib.request (SAFE-01)."
    status: failed
    reason: "tests/test_egress_invariants.py does not exist. tests/test_architectural_invariants.py covers AI-08 (ai.py does not import database) only — there is no SAFE-01 lint asserting the egress boundary. Code state is currently clean (only ai.py:204 imports httpx, lazily), but the enforcement test required by REQ SAFE-01 is absent."
    artifacts:
      - path: "tests/test_egress_invariants.py"
        issue: "File does not exist — REQ SAFE-01 requires an architectural lint test, not just clean code."
    missing:
      - "Create tests/test_egress_invariants.py with a test that walks app/core/*.py and app/api/*.py and asserts `re.search(r'^(import|from) httpx|^import requests|^from requests|^import urllib\\.request|^from urllib\\.request', line, re.MULTILINE)` matches zero lines per file except app/core/ai.py."
  - truth: "Telemetry-package banlist test on requirements.txt + app/web/package.json (SAFE-03)."
    status: failed
    reason: "No banlist test exists. Current dep state is clean (no sentry/opentelemetry/posthog/mixpanel/amplitude SDKs in either manifest), but REQ SAFE-03 explicitly requires a regression-preventing assertion."
    artifacts:
      - path: "tests/test_egress_invariants.py"
        issue: "File does not exist — second test in the same file per CONTEXT D-16."
    missing:
      - "Add a second test to tests/test_egress_invariants.py reading requirements.txt + app/web/package.json as text and asserting zero substring matches against the hardcoded banlist (sentry-sdk, opentelemetry, posthog, mixpanel, analytics-python, segment-analytics, amplitude, google-analytics, gtag, @sentry/, @datadog/, @vercel/analytics)."
  - truth: "Zero `print(` calls in backend src outside the documented main.py exception, enforced by a source-grep lint test (PLAT-06)."
    status: partial
    reason: "Code state is correct — only main.py:78 has a print() call, which is the single documented exception. However REQ PLAT-06 + CONTEXT D-12 require an enforcement test to extend tests/test_architectural_invariants.py. No such test exists. Additionally, app/core/config.py:42 uses inline `logging.getLogger(__name__).warning(...)` rather than the module-level `logger = logging.getLogger(__name__)` pattern declared by CONVENTIONS.md and CONTEXT D-12 (`Reusable Assets` notes this trivial cleanup)."
    artifacts:
      - path: "tests/test_architectural_invariants.py"
        issue: "Missing the test_no_print_in_backend lint test extending the existing AI-08 invariant test."
      - path: "app/core/config.py:42"
        issue: "Uses inline getLogger rather than module-level logger = logging.getLogger(__name__) — minor style deviation flagged in CONTEXT 'Reusable Assets'."
    missing:
      - "Extend tests/test_architectural_invariants.py with a test walking app/core/*.py + app/api/*.py and asserting zero `^\\s*print\\(` matches per file. Document main.py exemption."
      - "Optional cleanup: replace app/core/config.py:42 inline getLogger with module-level logger pattern."
  - truth: "main.py handles port-3003 collision with the prescribed message and a non-zero exit (PLAT-07)."
    status: failed
    reason: "main.py:116 calls `uvicorn.run('main:app', host='127.0.0.1', port=3003, reload=False)` bare — there is no try/except wrapping uvicorn.run, no EADDRINUSE handling, no PORT env-var read, no human-readable 'Port 3003 already in use' message, and no `sys.exit(1)`. CONTEXT D-13 specifies the exact wrapping pattern."
    artifacts:
      - path: "main.py"
        issue: "Lines 115-116: bare uvicorn.run with no port-collision handler. PLAT-07 success criterion requires the prescribed stderr message + non-zero exit on EADDRINUSE."
    missing:
      - "Wrap uvicorn.run in try/except OSError catching EADDRINUSE; print 'Port 3003 already in use — set PORT=… or stop the other process.' to stderr; sys.exit(1)."
      - "Read PORT env-var via int(os.environ.get('PORT', '3003')) per CONTEXT D-13 to allow override."
      - "Document the second deliberate print exemption in CLAUDE.md / CONVENTIONS.md alongside the existing main.py:78 refuse-to-start exception."
  - truth: "_safe_relative is unified into app/core/paths.py and imported by both jobs.py and vcf_parser.py — duplicate definitions deleted (PLAT-10)."
    status: failed
    reason: "app/core/paths.py does not exist. _safe_relative is still defined twice — at app/core/jobs.py:20 and at app/core/vcf_parser.py:176. CONTEXT D-14 explicitly says this closes Plan 02-01 Pitfall 10 audit-trail item."
    artifacts:
      - path: "app/core/paths.py"
        issue: "File does not exist — required new module per CONTEXT D-14."
      - path: "app/core/jobs.py:20"
        issue: "Local _safe_relative definition still in place; should be deleted in favor of `from app.core.paths import _safe_relative`."
      - path: "app/core/vcf_parser.py:176"
        issue: "Local _safe_relative definition still in place; should be deleted in favor of `from app.core.paths import _safe_relative`."
    missing:
      - "Create app/core/paths.py exporting `_safe_relative(path: str | Path) -> str` (single source of truth)."
      - "Delete duplicate definitions from app/core/jobs.py:20 and app/core/vcf_parser.py:176; replace with imports."
      - "Audit logger.* calls and HTTPException details across app/core/ + app/api/ for any absolute filesystem paths that should be passed through _safe_relative."
  - truth: "requirements.txt pins match the REQUIREMENTS.md DELV-02 spec verbatim (DELV-02)."
    status: failed
    reason: "requirements.txt does NOT match the DELV-02 specification. Current contents: `duckdb>=0.10.0`, `fastapi>=0.110.0`, `httpx>=0.27.0`, `litellm>=1.35.0`, `python-multipart>=0.0.9`, `sse-starlette>=2,<4`, `uvicorn[standard]>=0.27.0`. Missing required upper bounds: `fastapi>=0.115,<1.0`, `uvicorn[standard]>=0.30,<1.0`, `duckdb>=1.4,<2`, `litellm>=1.80,<2`, `httpx>=0.27,<1.0`. Lower bounds for fastapi/uvicorn/duckdb/litellm are also out of date."
    artifacts:
      - path: "requirements.txt"
        issue: "Does not match REQUIREMENTS.md DELV-02 spec — missing upper bounds and out-of-date lower bounds on 4 critical pins."
    missing:
      - "Rewrite requirements.txt to: fastapi>=0.115,<1.0 / uvicorn[standard]>=0.30,<1.0 / duckdb>=1.4,<2 / litellm>=1.80,<2 / httpx>=0.27,<1.0 / python-multipart>=0.0.9 / sse-starlette>=2,<4 (existing line preserved)."
      - "Verify pip install succeeds without compiler toolchain (DELV-01 cross-check)."
      - "Confirm pysam / vcfpy remain absent (CONTEXT D-17 + REQUIREMENTS OOS table)."
  - truth: "class-variance-authority is removed from app/web/package.json (DELV-04)."
    status: failed
    reason: "app/web/package.json:14 still contains `\"class-variance-authority\": \"^0.7.0\"`. The dep was verified as unused by Plan 06-02 scout (no imports across app/web/src/) but the package.json line remains."
    artifacts:
      - path: "app/web/package.json:14"
        issue: "class-variance-authority dep entry still present — REQ DELV-04 + CONTEXT D-18 require removal."
    missing:
      - "Delete the class-variance-authority line from app/web/package.json dependencies."
      - "Run npm install to regenerate package-lock.json."
      - "Confirm `cd app/web && npm run build` still succeeds (no source impact since no imports exist)."
  - truth: "Clean-checkout install → build → start verification script exists and verifies the path without compiler toolchain (DELV-01)."
    status: failed
    reason: "No scripts/ directory exists; no scripts/verify-clean-install.sh; no `verify-install` target in Makefile. The current Makefile has `install`, `build`, `test`, `clean` targets only. CONTEXT D-19 specifies either a shell script or a Makefile target as the deliverable."
    artifacts:
      - path: "scripts/verify-clean-install.sh"
        issue: "File does not exist (no scripts/ directory)."
      - path: "Makefile"
        issue: "No `verify-install` target — install / build / test / clean only."
    missing:
      - "Create scripts/verify-clean-install.sh OR add Makefile:verify-install target per CONTEXT D-19. Steps: python3 -m venv .venv → .venv/bin/pip install -r requirements.txt → cd app/web && npm install && npm run build && cd ../.. → start server in bg → curl /api/health asserts 200 + 6-field JSON → kill server. Exit non-zero on any step failure."
  - truth: "README run-book matches DELV-05 success criteria — covers ingest examples/sample.vcf → click Finding Card → see explanation → view Diagnostics (DELV-05)."
    status: partial
    reason: "Current README.md (27 lines) covers only `python3 -m venv .venv` → install → build → run, plus a brief Local AI note. It does NOT include the 7-step run-book specified in CONTEXT D-20 (open browser, upload examples/sample.vcf, click Finding Card, click Explain, view Diagnostics tab). examples/sample.vcf exists, but README does not reference it as the test fixture."
    artifacts:
      - path: "README.md"
        issue: "Run-book section ends after `python main.py`; missing the 7-step end-to-end UAT walk-through specified in CONTEXT D-20."
    missing:
      - "Append the 7-step run-book to README.md per CONTEXT D-20 verbatim: (1) venv+pip install, (2) npm install + build, (3) python main.py, (4) open http://127.0.0.1:3003, (5) Upload examples/sample.vcf → wait for completed, (6) click Finding Card → Explain → wait for LLM summary, (7) Diagnostics tab → confirm parser counters + build metadata render."
deferred: []
human_verification:
  - test: "DELV-01 clean-checkout install on a real clean machine"
    expected: "python3 -m venv .venv → .venv/bin/pip install -r requirements.txt → cd app/web && npm install && npm run build → .venv/bin/python main.py succeeds without compiler toolchain; /api/health returns 200 with 6 fields. Verifies both the dep pins (DELV-02) and the absence of pysam/vcfpy compile path."
    why_human: "DELV-01 explicitly requires verification on a CLEAN MACHINE. Even with a verify-clean-install.sh script in place, the canonical proof is a fresh checkout in a fresh OS environment. CI substitutes are out of scope per .planning/research/ARCHITECTURE.md."
  - test: "DELV-05 end-to-end run-book walk-through"
    expected: "Open http://127.0.0.1:3003 → Upload examples/sample.vcf → wait for completed → click any Finding Card → click Explain → wait for the local-LLM summary → click Diagnostics tab → confirm parser counters and build metadata render. All 7 steps succeed without intervention."
    why_human: "Requires a live Ollama server on localhost:11434 with a model pulled, plus a real browser to click through the UI. Not automatable with the current stack (Playwright/MSW/browser-mode Vitest are explicitly OOS per REQUIREMENTS.md)."
  - test: "UI-09 sample-name masking live integration"
    expected: "On a real multi-sample VCF (examples/sample.vcf or similar), the sample-keyed values displayed in the Variant detail panel default to 'Sample 1', 'Sample 2', … and a 'Reveal sample names' link toggles them to the real names; close+reopen the tab and they default-mask again."
    why_human: "useSampleNameMasking hook + tests pass (6/6), but the hook is NOT yet called from any rendering component (FindingCards/Variant detail). Per Plan 06-02 SUMMARY: 'live wiring (replacing real sample names from info_json._samples in FindingCards) is a manual-UAT concern.' Verifier cannot grep-confirm consumer wiring exists; user must drive the UI on a real multi-sample VCF."
  - test: "UI-10 error toast live integration on a real polling failure"
    expected: "Force a server-side failure (e.g. stop the server mid-upload) and confirm the SPA renders the in-house Toast in top-right with the server's `next_steps` field as the body — no Error: prefix, no stack frames, dismissible via X button, auto-dismisses after 8s."
    why_human: "Toast component + tests pass (6/6), but no consumer imports Toast or wires it into useUploadProgress's error path or polling-failure handlers. Per Plan 06-02 SUMMARY: 'live wiring is a follow-on / manual UAT concern.' Verifier cannot grep-confirm consumer wiring exists; user must drive a real failure scenario."
  - test: "UI-07 disclaimer + UI-08 watermark visual UAT in light + dark Tailwind themes"
    expected: "Disclaimer text legible at the bottom-center; Prometheus watermark subtle in bottom-right at 30% opacity; both overlays do not intercept clicks on real screens (verify via clicking through underlying SPA buttons that sit below the overlay's bounding box)."
    why_human: "vitest smoke tests assert pointer-events:none + position:fixed via inline style attributes (jsdom-safe), but legibility + actual visual subtlety + click-through behavior under hover/focus are visual-only properties. CONTEXT D-07 + Plan 06-02 deferred this to /gsd-verify-work 6 manual UAT."
---

# Phase 06: Scope-Parity Closure — Verification Report

**Phase Goal:** Close every remaining gap between `genown_initial_scope.md` and the as-built code (20 REQs across VCF parser hardening, UI polish, platform hygiene, architectural lint + deps, and run-book). With Phases 1–5 + 5.1 landed, Phase 06 was scoped to 20 REQs; the phase shipped only **2 of the 3 planned plans** (06-01 + 06-02), leaving 8 REQs unclosed (PLAT-06, PLAT-07, PLAT-10, SAFE-01, SAFE-03, DELV-01, DELV-02, DELV-04, DELV-05) and 1 partial (PLAT-06 code state is correct but enforcement test absent).

**Verified:** 2026-04-29T23:56:26Z
**Status:** gaps_found
**Re-verification:** No — initial verification.

## Verdict

Plans 06-01 (Truth Layer hardening) and 06-02 (UI polish) landed cleanly and close 12 of the 20 REQs in scope. However, the third planned plan (06-03 Platform hygiene + deps + run-book) was never written or executed — `.planning/phases/06-scope-parity-closure/` contains 06-01-PLAN/SUMMARY and 06-02-PLAN/SUMMARY, but no 06-03 artifacts exist. ROADMAP.md row for Phase 6 reflects this state honestly: "2/3 In progress." The 8 unclosed REQs span every category covered by the missing plan: architectural lint tests (SAFE-01, SAFE-03), platform hygiene (PLAT-06 enforcement, PLAT-07 port-collision, PLAT-10 _safe_relative unification), deps hygiene (DELV-02 pin update, DELV-04 cva removal), and run-book (DELV-01 verify script, DELV-05 README walk-through). The phase goal — "every remaining gap … is closed" — is therefore NOT achieved.

## Goal Achievement

### Observable Truths (from ROADMAP Success Criteria + 06-CONTEXT scope)

| #  | Truth | Status | Evidence |
|----|-------|--------|----------|
| 1  | Symbolic ALT (`<DEL>`/`<INS>`/`<DUP>`/`<INV>`) classified as `_alt_class=symbolic` and not stored as literal sequences (INGEST-06) | ✓ VERIFIED | app/core/vcf_parser.py:154-157, 366, 488, 500; tests/test_parser_edge_cases.py::test_symbolic_alt_classified PASSED |
| 2  | Breakend ALT (`G[chr2:321682[`) classified as `_alt_class=breakend` (INGEST-06) | ✓ VERIFIED | tests/test_parser_edge_cases.py::test_breakend_classified PASSED |
| 3  | Multi-allelic ALT takes worst class (symbolic > breakend > complex > indel > snv) (INGEST-06) | ✓ VERIFIED | tests/test_parser_edge_cases.py::test_multiallelic_worst_class_wins PASSED |
| 4  | Typed INFO via `##INFO=<...>` header registry (Integer/Float/Flag/Character/String coercion) (INGEST-07-rem, INGEST-09) | ✓ VERIFIED | app/core/vcf_parser.py:73 parse_info_header helper; tests/test_parser_edge_cases.py::test_typed_info_via_header_registry + test_info_float_nan_filtered PASSED |
| 5  | Flag-only INFO (no `=`) coerces to True (INGEST-08) | ✓ VERIFIED | tests/test_parser_edge_cases.py::test_flag_only_info_true PASSED |
| 6  | Truncated `.vcf.gz` marks upload `failed` with `next_steps='File appears truncated. Re-download and retry.'` (INGEST-10) | ✓ VERIFIED | app/core/vcf_parser.py:49 _TRUNCATION_NEXT_STEPS, :216, :381, :439 sentinel; tests/test_dal.py::test_truncated_gzip_marks_failed PASSED |
| 7  | Counter dict (8 keys) persisted to `uploads.diagnostics_json` inside long-lived ingest transaction (INGEST-11) | ✓ VERIFIED | app/core/vcf_parser.py:39-46 (8-key tuple), :281 UPDATE before COMMIT; app/core/database.py:142 ALTER TABLE; tests/test_dal.py::test_diagnostics_counter_persisted PASSED |
| 8  | `/api/diagnostics` includes per-upload `diagnostics: Record<str,int>`; legacy rows render `{}` (UI-06 backend) | ✓ VERIFIED | app/core/database.py:265, 269 _parse_diagnostics_blob rename; tests/test_routes_api.py::test_diagnostics_includes_counters + test_diagnostics_default_empty_dict_for_legacy_rows PASSED |
| 9  | Every view renders disclaimer "For Research and Educational Use Only…" as fixed-position bottom-center overlay (UI-07) | ✓ VERIFIED | app/web/src/main.tsx:11 DISCLAIMER constant + :197-202 fixed-position div with `pointerEvents:'none'`; main.test.tsx 2/2 PASSED |
| 10 | Every view renders "Prometheus" watermark bottom-right with low opacity (UI-08) | ✓ VERIFIED | app/web/src/main.tsx:205-218; main.test.tsx assertion on getByTestId('prometheus-watermark') PASSED |
| 11 | DiagnosticsView surfaces `/api/health` build metadata strip (version, git_sha[:7], started_at, build_id) (UI-06 + PLAT-05 surfacing) | ✓ VERIFIED | app/web/src/main.tsx:50 fetch('/api/health'), :356-358 Build Metadata section; DiagnosticsView.test.tsx::test_renders_build_metadata_strip PASSED |
| 12 | DiagnosticsView surfaces per-upload parser counter table from `uploads[i].diagnostics` (UI-06) | ✓ VERIFIED | app/web/src/main.tsx:364 Parser Counters section; DiagnosticsView.test.tsx::test_renders_per_upload_counter_table PASSED |
| 13 | useSampleNameMasking hook backed by sessionStorage; default-masked; degrades silently in private mode (UI-09) | ⚠️ PARTIAL | Hook exists at app/web/src/hooks/useSampleNameMasking.ts (6/6 tests PASSED) but is NOT imported by any consumer — see grep across app/web/src/. Live consumer wiring (FindingCards / sample-keyed render) deferred to manual UAT per Plan 06-02 SUMMARY. |
| 14 | Toast component renders `{what_went_wrong, next_steps}`; auto-dismiss 8s; role=status; never renders error.stack (UI-10) | ⚠️ PARTIAL | Component exists at app/web/src/components/ui/Toast.tsx (6/6 tests PASSED) but is NOT imported by any consumer (no `<Toast` JSX outside the test file; no consumer imports `from "./Toast"` outside the test). Live wiring into useUploadProgress error path / polling failure handler deferred to manual UAT per Plan 06-02 SUMMARY. |
| 15 | Architectural test asserts no module outside app/core/ai.py imports requests / httpx.Client / urllib.request (SAFE-01) | ✗ FAILED | tests/test_egress_invariants.py does NOT exist. tests/test_architectural_invariants.py covers AI-08 only. Code state is currently clean (only ai.py:204 imports httpx, lazily) but the enforcement test is absent. |
| 16 | Telemetry-package banlist test on requirements.txt + app/web/package.json (SAFE-03) | ✗ FAILED | No banlist test exists. Dep state is currently clean (no sentry/opentelemetry/posthog/etc.) but enforcement test absent. |
| 17 | Zero `print(` calls in backend src outside main.py exception, enforced by lint test (PLAT-06) | ⚠️ PARTIAL | Code state is correct — only main.py:78 has print(); also app/core/config.py:42 uses inline getLogger (minor style deviation). PLAT-06 lint test extending tests/test_architectural_invariants.py does NOT exist. |
| 18 | main.py handles port-3003 collision with prescribed message + non-zero exit (PLAT-07) | ✗ FAILED | main.py:116 calls bare `uvicorn.run(...)` with no try/except, no EADDRINUSE handling, no PORT env-var read, no human-readable error message. |
| 19 | `_safe_relative` unified into app/core/paths.py; duplicate definitions deleted (PLAT-10) | ✗ FAILED | app/core/paths.py does NOT exist. _safe_relative still duplicated at app/core/jobs.py:20 and app/core/vcf_parser.py:176. |
| 20 | requirements.txt pins match DELV-02 spec (DELV-02) | ✗ FAILED | Current pins: `duckdb>=0.10.0`, `fastapi>=0.110.0`, `httpx>=0.27.0`, `litellm>=1.35.0`, `uvicorn[standard]>=0.27.0`. Missing required upper bounds (`<1.0` / `<2`) on 4 of 5 critical deps; lower bounds on fastapi/uvicorn/duckdb/litellm are out of date vs spec. |
| 21 | `class-variance-authority` removed from app/web/package.json (DELV-04) | ✗ FAILED | app/web/package.json:14 still contains `"class-variance-authority": "^0.7.0"`. |
| 22 | Clean-checkout install→build→start verified (DELV-01) | ✗ FAILED | No scripts/verify-clean-install.sh exists; no `verify-install` Makefile target. Current Makefile has only install/build/test/clean. |
| 23 | README run-book covers ingest → click Finding Card → explanation → Diagnostics (DELV-05) | ⚠️ PARTIAL | README.md (27 lines) covers install/build/run only. Missing 7-step end-to-end run-book per CONTEXT D-20 (browser open, upload examples/sample.vcf, click Finding Card, Explain, Diagnostics tab walk-through). |

**Score:** 12/20 REQs verified clean (60%). 2 PARTIAL (UI-09 hook + UI-10 Toast — exist but not live-wired; documented as manual UAT). 1 PARTIAL (PLAT-06 — code state correct, enforcement test missing). 8 FAILED (SAFE-01, SAFE-03, PLAT-07, PLAT-10, DELV-02, DELV-04, DELV-01, DELV-05).

**Score (truth count):** 14/23 truths verified, 3 partial, 6 failed, 5 require human verification.

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `app/core/vcf_parser.py` | parse_info_header helper; parse_vcf_line(info_types=); _alt_class/_alt_span fold; truncation sentinel; counter accumulator | ✓ VERIFIED | Lines 73 (parse_info_header), 154-157 (info_json fold), 281 (UPDATE counter inside txn), 439 (sentinel yield), 49 (_TRUNCATION_NEXT_STEPS) |
| `app/core/database.py` | ALTER TABLE uploads ADD COLUMN diagnostics_json + schema_version 1→2 + _parse_diagnostics_blob | ✓ VERIFIED | Lines 142, 149, 238, 269 |
| `app/api/routes.py` | /api/diagnostics surfaces uploads[i].diagnostics additively | ✓ VERIFIED | Lines 128-146 unchanged; list_uploads() adds the diagnostics field automatically |
| `app/web/src/main.tsx` | Root-layout disclaimer + watermark; DiagnosticsView with Build Metadata + Parser Counters; /api/health fetch | ✓ VERIFIED | Lines 11 (DISCLAIMER), 50 (/api/health), 197-218 (overlays), 356-364 (DiagnosticsView extension) |
| `app/web/src/types/api.ts` | Health type, UploadStatus.diagnostics, Variant.info_json refinement | ✓ VERIFIED | Lines 13, 89 |
| `app/web/src/components/ui/Toast.tsx` | Toast({what_went_wrong, next_steps, onDismiss}) | ⚠️ ORPHANED | Exists; not imported by any consumer outside its own test file |
| `app/web/src/hooks/useSampleNameMasking.ts` | useSampleNameMasking hook | ⚠️ ORPHANED | Exists; not imported by any consumer outside its own test file |
| `app/core/paths.py` | _safe_relative unified | ✗ MISSING | File does not exist |
| `tests/test_egress_invariants.py` | SAFE-01 + SAFE-03 lint tests | ✗ MISSING | File does not exist |
| `tests/test_architectural_invariants.py` (extended) | PLAT-06 zero-print test added alongside AI-08 test | ✗ STUB | File exists with AI-08 tests only — PLAT-06 lint not added |
| `scripts/verify-clean-install.sh` OR Makefile:verify-install | DELV-01 clean-checkout verification | ✗ MISSING | Neither exists |
| `requirements.txt` | DELV-02 spec — 7 lines with exact bounds | ✗ STUB | File exists but content does not match spec — missing upper bounds, out-of-date lower bounds |
| `app/web/package.json` (cva removed) | DELV-04 — class-variance-authority absent | ✗ STUB | File exists; cva line still present at :14 |
| `README.md` (extended) | DELV-05 — 7-step run-book | ✗ STUB | File exists with minimal install/build/run only |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|----|--------|---------|
| `iter_vcf_records` | `parse_vcf_line` | `info_types=` kwarg threading | ✓ WIRED | app/core/vcf_parser.py:411 (info_types = parse_info_header(...)) → :419 (parse_vcf_line called with info_types) |
| `process_vcf_file` | `uploads.diagnostics_json` | `UPDATE uploads SET diagnostics_json = ?::JSON` inside long-lived txn before COMMIT | ✓ WIRED | app/core/vcf_parser.py:281 |
| `routes.py /api/diagnostics` | `uploads.diagnostics_json` | `list_uploads()` returns parsed `diagnostics: dict[str,int]` | ✓ WIRED | app/core/database.py:269 (rename); app/api/routes.py:128 forwards |
| `main.tsx App()` | `/api/health` | fetch fan-out → setHealth → DiagnosticsView prop | ✓ WIRED | app/web/src/main.tsx:50 |
| `main.tsx App()` | `Toast` component | (consumer wiring) | ✗ NOT_WIRED | Toast not imported anywhere outside Toast.test.tsx |
| `FindingCards` / Variant render | `useSampleNameMasking().displayName` | (consumer wiring) | ✗ NOT_WIRED | Hook not imported anywhere outside useSampleNameMasking.test.ts |
| `main.py` | `EADDRINUSE` handler | try/except OSError around uvicorn.run | ✗ NOT_WIRED | Bare uvicorn.run at main.py:116 |
| `app/core/jobs.py` + `app/core/vcf_parser.py` | `app/core/paths.py:_safe_relative` | `from app.core.paths import _safe_relative` | ✗ NOT_WIRED | paths.py doesn't exist; locals at jobs.py:20 + vcf_parser.py:176 |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|--------------|--------|-------------------|--------|
| DiagnosticsView Build Metadata strip | `health.{version, git_sha, started_at, build_id}` | `/api/health` (Phase 5.1 build_info module) | Yes — health() at app/api/routes.py:30-32 returns real values from app/core/build_info.py | ✓ FLOWING |
| DiagnosticsView Parser Counters table | `uploads[i].diagnostics` | `/api/diagnostics` → list_uploads() → uploads.diagnostics_json | Yes — counter dict written by process_vcf_file at vcf_parser.py:281 inside ingest txn | ✓ FLOWING |
| Disclaimer overlay | DISCLAIMER constant | Static string at main.tsx:11 | Static — REQUIRED for UI-07 (text is the intended deliverable) | ✓ FLOWING (intentional static) |
| Prometheus watermark | "Prometheus" literal | Static JSX at main.tsx:218 | Static — REQUIRED for UI-08 | ✓ FLOWING (intentional static) |
| useSampleNameMasking hook output | `displayName(real, idx)` | Hook is callable but no consumer invokes it | N/A — no data flow | ✗ HOLLOW_PROP (no consumer) |
| Toast component | `{what_went_wrong, next_steps}` props | Component is renderable but no consumer mounts it | N/A — no data flow | ✗ HOLLOW_PROP (no consumer) |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Backend test suite passes | `.venv/bin/python -m pytest tests/ -q --tb=no` | `113 passed in 3.23s` | ✓ PASS |
| Frontend test suite passes | `cd app/web && npm run test -- --run` | `Test Files  7 passed (7) / Tests 29 passed (29)` | ✓ PASS |
| Architectural invariants intact (AI-08) | `pytest tests/test_architectural_invariants.py -x` | Implicit pass within full suite (113/113) | ✓ PASS |
| No new egress imports outside ai.py | `grep -rE "import httpx\|from httpx\|import requests\|from requests\|import urllib.request" app/core/ app/api/ main.py` | Only `app/core/ai.py:204: import httpx` (lazy, inside function body) | ✓ PASS |
| No telemetry SDKs in dependency manifests | `grep -nE "sentry\|opentelemetry\|posthog\|mixpanel\|amplitude\|@sentry\|@datadog\|@vercel/analytics" requirements.txt app/web/package.json` | No matches | ✓ PASS |
| No print() calls in backend modules outside main.py | `grep -rE "^\s*print\(" app/core/ app/api/` | No matches | ✓ PASS |
| examples/sample.vcf exists for run-book | `ls examples/sample.vcf` | Present | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| INGEST-06 | 06-01 | Symbolic ALT + breakend classification | ✓ SATISFIED | parse_vcf_line _classify_alt + _classify_multiallelic; 3 tests PASSED |
| INGEST-07 | 06-01 (+ Phase 5.1) | Per-sample FORMAT capture (5.1) + typed-INFO surfacing (06-01) | ✓ SATISFIED | parse_info_header + info_types kwarg; tests PASSED |
| INGEST-08 | 06-01 | Flag-only INFO → True | ✓ SATISFIED | test_flag_only_info_true PASSED |
| INGEST-09 | 06-01 | Typed INFO coercion via header registry | ✓ SATISFIED | test_typed_info_via_header_registry + test_info_float_nan_filtered PASSED |
| INGEST-10 | 06-01 | Truncated gzip detection | ✓ SATISFIED | test_truncated_gzip_marks_failed PASSED |
| INGEST-11 | 06-01 (+ Phase 5.1) | nan/inf coercion (5.1) + counter + Diagnostics surfacing (06-01) | ✓ SATISFIED | 8-key counter, UPDATE inside txn; multiple tests PASSED |
| UI-06 | 06-02 | Diagnostics tab surfaces parser counters + build metadata | ✓ SATISFIED | DiagnosticsView Build Metadata + Parser Counters sections; 2 tests PASSED |
| UI-07 | 06-02 | Persistent bottom-center research disclaimer | ✓ SATISFIED | Fixed-position overlay; main.test.tsx PASSED |
| UI-08 | 06-02 | Persistent Prometheus watermark | ✓ SATISFIED | Fixed-position overlay; main.test.tsx PASSED |
| UI-09 | 06-02 | Sample-name default-mask + per-session reveal | ⚠️ PARTIAL | Hook + 6 tests PASSED, but no live consumer; per Plan 06-02 SUMMARY this is intentional manual-UAT closure |
| UI-10 | 06-02 | Error toasts use server next_steps copy, never raw stack traces | ⚠️ PARTIAL | Component + 6 tests PASSED, but no live consumer; per Plan 06-02 SUMMARY this is intentional manual-UAT closure |
| PLAT-05 | Phase 5.1 (endpoint) + 06-02 (UI) | /api/health 6-field shape (5.1) + Diagnostics surfacing (06-02) | ✓ SATISFIED | Build Metadata strip in DiagnosticsView fed by /api/health |
| PLAT-06 | 06-03 (NOT EXECUTED) | logger = logging.getLogger(__name__) everywhere; no print outside main.py exception | ✗ BLOCKED | Code state correct (no print outside main.py:78) but enforcement test missing; minor style deviation at config.py:42 |
| PLAT-07 | 06-03 (NOT EXECUTED) | Port-in-use → "Port 3003 already in use" + non-zero exit | ✗ BLOCKED | Bare uvicorn.run at main.py:116; no handler |
| PLAT-10 | 06-03 (NOT EXECUTED) | Path.relative_to(DATA_DIR) rewrite; _safe_relative unified into paths.py | ✗ BLOCKED | paths.py missing; duplicates remain at jobs.py:20, vcf_parser.py:176 |
| SAFE-01 | 06-03 (NOT EXECUTED) | Architectural test: no httpx/requests/urllib.request outside ai.py | ✗ BLOCKED | test_egress_invariants.py does not exist |
| SAFE-03 | 06-03 (NOT EXECUTED) | Telemetry-package banlist test | ✗ BLOCKED | No banlist test exists |
| DELV-01 | 06-03 (NOT EXECUTED) | Clean-checkout install → build → start verified | ✗ BLOCKED | No scripts/verify-clean-install.sh; no Makefile target; needs human UAT regardless |
| DELV-02 | 06-03 (NOT EXECUTED) | requirements.txt pins to spec; pysam/vcfpy absent | ✗ BLOCKED | Pins out of date — missing upper bounds on 4 critical deps |
| DELV-04 | 06-03 (NOT EXECUTED) | class-variance-authority removed from package.json | ✗ BLOCKED | Still at package.json:14 |
| DELV-05 | 06-03 (NOT EXECUTED) | README end-to-end run-book | ⚠️ PARTIAL | README has install/build/run only; missing 7-step UAT walk-through |

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| app/core/vcf_parser.py | 176 | Duplicate `_safe_relative` definition | ⚠️ Warning | PLAT-10 unification not done; CONCERNS Plan 02-01 Pitfall 10 audit-trail item still open |
| app/core/jobs.py | 20 | Duplicate `_safe_relative` definition | ⚠️ Warning | Same as above |
| main.py | 116 | Bare `uvicorn.run(...)` with no port-collision handler | 🛑 Blocker (PLAT-07) | Server failure mode is a Python traceback dump rather than the prescribed user-facing message |
| requirements.txt | 1-7 | Pins missing upper bounds and out-of-date lower bounds | 🛑 Blocker (DELV-02) | Future dep upgrades could break the install path; spec contract violated |
| app/web/package.json | 14 | Unused `class-variance-authority` dep | ℹ️ Info / 🛑 Blocker (DELV-04) | Inflates dep surface for SAFE-03 (banlist) and DELV-04 |
| README.md | full | Run-book ends at `python main.py` | 🛑 Blocker (DELV-05) | DELV-05 success criterion explicitly requires the 7-step end-to-end walk-through |
| app/web/src/main.tsx, FindingCards.tsx | n/a | No consumer of `useSampleNameMasking` hook or `Toast` component | ⚠️ Warning | Hook + Toast pass unit tests but are not live-wired; UI-09 + UI-10 user-facing behavior unverified |
| app/core/config.py | 42 | Inline `logging.getLogger(__name__).warning(...)` rather than module-level `logger = logging.getLogger(__name__)` | ℹ️ Info | Minor style deviation flagged in CONTEXT D-12 "Reusable Assets"; PLAT-06 lint should normalize |

### Human Verification Required

See frontmatter `human_verification:` section above for the 5 items needing human testing:

1. **DELV-01 clean-checkout install on a real clean machine** — even with a verify script in place, the canonical proof requires a fresh OS environment.
2. **DELV-05 end-to-end run-book walk-through** — requires a live Ollama server + real browser; not automatable per OOS table.
3. **UI-09 sample-name masking live integration** — hook is unconsumed; user must drive UI on a real multi-sample VCF after consumer wiring lands.
4. **UI-10 error toast live integration** — Toast is unconsumed; user must drive a real failure scenario after consumer wiring lands.
5. **UI-07 disclaimer + UI-08 watermark visual UAT** — legibility, opacity subtlety, click-through behavior in light + dark Tailwind themes.

### Gaps Summary

The phase shipped 2 of 3 planned plans, closing 12/20 in-scope REQs cleanly + 2 manual-UAT-deferred (UI-09, UI-10) + 1 partial (PLAT-06 state correct, enforcement test missing). The 6 remaining REQs (SAFE-01, SAFE-03, PLAT-07, PLAT-10, DELV-02, DELV-04) plus the partial DELV-05 are all attributable to Plan 06-03 never being authored or executed.

**Root cause:** Plan 06-03 (Platform hygiene + deps + run-book per CONTEXT D-21) is missing from the phase. ROADMAP.md row reflects this honestly: "Phase 6: Scope-Parity Closure | 2/3 | In progress | -".

**Grouping for closure:** A single Plan 06-03 covering CONTEXT D-12 through D-20 inclusive will close all 6 failed REQs in one wave. The work is cross-cutting hygiene with no internal dependencies (per CONTEXT D-21 plan-structure rationale) and the deliverables are concentrated:

- 2 new test files (`tests/test_egress_invariants.py`, extension to `tests/test_architectural_invariants.py`)
- 1 new module (`app/core/paths.py` + delete duplicates from jobs.py + vcf_parser.py)
- 3 file rewrites (`requirements.txt`, `app/web/package.json` line removal, `README.md` run-book extension)
- 1 main.py wrap (try/except OSError around uvicorn.run)
- 1 new shell script or Makefile target (`scripts/verify-clean-install.sh` or `Makefile:verify-install`)

**Recommended:** Run `/gsd-plan-phase 6 --gaps` to author Plan 06-03 from this VERIFICATION.md frontmatter `gaps:` section. Manual UAT items (5 in `human_verification:`) belong to the post-Plan-06-03 `/gsd-verify-work 6` checkpoint.

## Test Suite Summary

- **Backend:** 113/113 passed (pytest tests/ -q --tb=no, 3.23s)
- **Frontend:** 29/29 passed across 7 test files (vitest run, 3.18s)
- **Architectural invariants:** 2/2 (AI-08) PASSED. SAFE-01 / SAFE-03 / PLAT-06 lint tests do NOT exist — this is a gap, not a failure.

---

_Verified: 2026-04-29T23:56:26Z_
_Verifier: Claude (gsd-verifier)_
