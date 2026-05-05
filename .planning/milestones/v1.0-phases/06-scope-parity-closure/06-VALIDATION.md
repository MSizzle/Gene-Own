---
phase: 6
slug: scope-parity-closure
status: complete
nyquist_compliant: true
wave_0_complete: true
created: 2026-04-25
updated: 2026-05-05
note: "Frontmatter flipped during /gsd-audit-milestone v1.0 close. Wave 0 fully landed: 10 new test files (parser INFO/ALT/truncation, no-print lint, egress lint, telemetry banlist, EADDRINUSE, paths, build_info, Toast, useSampleNameMasking) — 120 pytest + 29 vitest green."
---

# Phase 6 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution. Phase 6 is finishing closure across 20 REQs; validation maps every REQ to a specific automated test command per RESEARCH.md §Validation Architecture.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x (backend) + vitest 1.x (frontend) — already wired in Phase 5 |
| **Config file** | `pytest` defaults; `app/web/vite.config.ts` (vitest merged per Phase 5 D-09) |
| **Quick run command** | `.venv/bin/python -m pytest tests/ -x -q` |
| **Full suite command** | `make test` (runs pytest + vitest sequentially per Phase 5 D-11) |
| **Estimated runtime** | ~25 seconds (pytest ~15s + vitest ~10s) |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python -m pytest tests/{relevant_file}.py -x` (single-file targeted run)
- **After every plan wave:** Run `make test` (full backend + frontend)
- **Before `/gsd-verify-work 6`:** Full suite must be green; manual UAT (D-20 README run-book) executed
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 06-01-01 | 01 | 1 | INGEST-06 | T-06-01 / VCF prompt-injection echoed in classification | Symbolic ALT classified `_alt_class=symbolic`; never inserted as literal sequence | unit | `.venv/bin/python -m pytest tests/test_parser_edge_cases.py::test_symbolic_alt_classified -x` | ❌ W0 | ⬜ pending |
| 06-01-02 | 01 | 1 | INGEST-06 | — | Breakend ALT classified `_alt_class=breakend` | unit | `.venv/bin/python -m pytest tests/test_parser_edge_cases.py::test_breakend_classified -x` | ❌ W0 | ⬜ pending |
| 06-01-03 | 01 | 1 | INGEST-09 | T-06-02 / Type confusion via header forgery | Typed INFO coerced per `##INFO=<...>` header registry; non-finite floats → None | unit | `.venv/bin/python -m pytest tests/test_parser_edge_cases.py::test_info_typed_coercion -x` | ❌ W0 | ⬜ pending |
| 06-01-04 | 01 | 1 | INGEST-08 | — | Flag-only INFO key (`DB`) coerces to `True` | unit | `.venv/bin/python -m pytest tests/test_parser_edge_cases.py::test_info_flag_only -x` | ❌ W0 | ⬜ pending |
| 06-01-05 | 01 | 1 | INGEST-10 | T-06-03 / Truncated payload silently completed | Truncated `.vcf.gz` → upload `failed` with `next_steps='File appears truncated…'` | integration | `.venv/bin/python -m pytest tests/test_parser_edge_cases.py::test_truncated_gzip_failed -x` | ❌ W0 | ⬜ pending |
| 06-01-06 | 01 | 1 | INGEST-11 | — | Counter dict persisted to `uploads.diagnostics_json`; ROLLBACK-safe | integration | `.venv/bin/python -m pytest tests/test_dal.py::test_diagnostics_json_persisted -x` | ❌ W0 | ⬜ pending |
| 06-01-07 | 01 | 1 | INGEST-07 | — | Multi-sample FORMAT structured surfacing via `info_json._samples` | unit | `.venv/bin/python -m pytest tests/test_parser_edge_cases.py::test_multi_sample_structured -x` | ✅ partial (Phase 5.1) | ⬜ pending |
| 06-02-01 | 02 | 2 | UI-07, UI-08 | T-06-04 / Watermark blocks click | Disclaimer + watermark render in root layout; pointer-events:none | unit | `cd app/web && npm run test -- main.test.tsx -t "renders disclaimer.*watermark"` | ❌ W0 | ⬜ pending |
| 06-02-02 | 02 | 2 | UI-09 | T-06-05 / Sample-name re-identification leak | Default-masked; sessionStorage toggle reveals; clears on tab close | unit | `cd app/web && npm run test -- useSampleNameMasking.test.ts` | ❌ W0 | ⬜ pending |
| 06-02-03 | 02 | 2 | UI-10 | T-06-06 / Stack trace leaks file paths | Toast renders `next_steps`, never `error.stack` | unit | `cd app/web && npm run test -- Toast.test.tsx` | ❌ W0 | ⬜ pending |
| 06-02-04 | 02 | 2 | UI-06 | — | Diagnostics tab renders build metadata + per-upload counters | unit | `cd app/web && npm run test -- DiagnosticsView.test.tsx` | ❌ W0 | ⬜ pending |
| 06-02-05 | 02 | 2 | PLAT-05 (UI-side) | — | `version`/`git_sha`/`started_at`/`build_id` strip rendered from `/api/health` | unit | `cd app/web && npm run test -- DiagnosticsView.test.tsx -t "build metadata"` | ❌ W0 | ⬜ pending |
| 06-03-01 | 03 | 3 | PLAT-06 | — | No `print()` in `app/core/*.py` or `app/api/*.py` (main.py exempted) | source-grep | `.venv/bin/python -m pytest tests/test_architectural_invariants.py::test_no_print_in_backend_src -x` | ❌ W0 | ⬜ pending |
| 06-03-02 | 03 | 3 | PLAT-07 | — | Port-collision EADDRINUSE → human-readable stderr message + exit 1 | integration | `.venv/bin/python -m pytest tests/test_main_startup.py::test_port_collision_message -x` | ❌ W0 | ⬜ pending |
| 06-03-03 | 03 | 3 | PLAT-10 | T-06-07 / Absolute path in error body leaks DATA_DIR | All loggers + API error bodies route through `paths._safe_relative` | source-grep + integration | `.venv/bin/python -m pytest tests/test_path_invariants.py::test_no_absolute_paths_in_logs -x` | ❌ W0 | ⬜ pending |
| 06-03-04 | 03 | 3 | SAFE-01 | T-06-08 / Egress to non-localhost endpoint | Only `app/core/ai.py` may import `requests`/`httpx`/`urllib.request` | source-grep | `.venv/bin/python -m pytest tests/test_egress_invariants.py::test_egress_imports_isolated -x` | ❌ W0 | ⬜ pending |
| 06-03-05 | 03 | 3 | SAFE-03 | — | No telemetry SDK in requirements.txt or app/web/package.json | source-grep | `.venv/bin/python -m pytest tests/test_egress_invariants.py::test_no_telemetry_deps -x` | ❌ W0 | ⬜ pending |
| 06-03-06 | 03 | 3 | DELV-02 | — | requirements.txt pins exact REQUIREMENTS.md DELV-02 spec | source-grep | `.venv/bin/python -m pytest tests/test_egress_invariants.py::test_requirements_pins -x` | ❌ W0 | ⬜ pending |
| 06-03-07 | 03 | 3 | DELV-04 | — | `class-variance-authority` absent from `app/web/package.json` | source-grep | `cd app/web && ! grep -q '"class-variance-authority"' package.json` | ✅ in-repo | ⬜ pending |
| 06-03-08 | 03 | 3 | DELV-01 | — | `scripts/verify-clean-install.sh` exits 0 in clean environment | integration | `bash scripts/verify-clean-install.sh` (CI mode) | ❌ W0 | ⬜ pending |
| 06-03-09 | 03 | 3 | DELV-05 | — | README.md run-book covers ingest → click → explain → diagnostics | manual UAT | `/gsd-verify-work 6` | ✅ in-repo | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

Wave 0 lands the test files referenced above before any implementation task runs. Per RESEARCH.md, Phase 6 needs:

**Backend tests (new files):**
- [ ] `tests/test_egress_invariants.py` — D-15 + D-16 source-grep tests (egress imports + telemetry banlist + requirements pins). Net-new file.
- [ ] `tests/test_main_startup.py` — D-13 port-collision integration test. Net-new file.
- [ ] `tests/test_path_invariants.py` — PLAT-10 absolute-path-in-logs source-grep. Net-new file.

**Backend tests (extend existing):**
- [ ] `tests/test_architectural_invariants.py` — extend with D-12 zero-print test (existing file from Phase 3).
- [ ] `tests/test_parser_edge_cases.py` — extend with symbolic ALT, breakend, INFO header registry, flag-only, truncated-gzip tests (existing file from Phase 5.1).
- [ ] `tests/test_dal.py` — extend with `diagnostics_json` persistence test (existing file from Phase 5).

**Frontend tests (new files):**
- [ ] `app/web/src/components/ui/Toast.test.tsx` — D-09 toast component tests.
- [ ] `app/web/src/hooks/useSampleNameMasking.test.ts` — D-08 hook tests with sessionStorage mocking.
- [ ] `app/web/src/components/DiagnosticsView.test.tsx` — D-10 build metadata + counter rendering.
- [ ] `app/web/src/main.test.tsx` (or extracted root-layout test file) — D-07 disclaimer + watermark presence test.

**No framework install needed:** pytest 8.x + vitest 1.x already wired in Phase 5 (D-13/D-14 of 05-CONTEXT). No new fixtures library.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Watermark visual subtlety + non-click-blocking on real screens | UI-08 | Visual judgment + cross-browser cursor behavior; vitest can assert `pointer-events:none` is in CSS but cannot assert "looks subtle, doesn't block" | Open `http://127.0.0.1:3003`; resize to mobile + desktop; click bottom-right corner UI elements through the watermark; verify clicks register on underlying buttons. |
| Disclaimer text legibility against light + dark theme | UI-07 | Color contrast + WCAG-style judgment | Toggle dark/light theme (if any); verify disclaimer text remains readable at 11px/55% opacity in both. |
| Sample-name reveal flow end-to-end on real multi-sample VCF | UI-09 | Requires real multi-sample fixture upload + click flow; integration test mocks at component boundary | Upload `examples/multi-sample.vcf` (or fixture); confirm sample names show as "Sample 1/2/3" by default; click reveal link → confirm real names shown; close tab → reopen → confirm masked again. |
| Clean-install verification on a real fresh-checkout machine | DELV-01, DELV-05 | Scripted in `verify-clean-install.sh` for CI but the **clean-machine** assertion (no compiler toolchain) requires running on a machine without `gcc`/`clang` | Spin up a fresh `python3.10-slim` container or fresh Mac; clone repo; run `verify-clean-install.sh`; confirm exit 0; manually walk the README run-book end-to-end. |
| Diagnostics tab renders correctly on a populated DB | UI-06 | Requires a populated DuckDB with multiple ingests + various counter values; component test mocks the data | Ingest 3 different `.vcf` files (one with symbolic ALTs, one with QUAL=nan rows, one truncated `.vcf.gz`); open Diagnostics tab; confirm build metadata strip + per-upload counter table render correctly. |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references (10 new test files / extensions enumerated above)
- [ ] No watch-mode flags (pytest -x; vitest run, not vitest dev)
- [ ] Feedback latency < 30s (full `make test` runs in ~25s per Phase 5 metrics)
- [ ] Manual-only verifications enumerated above; `/gsd-verify-work 6` covers them
- [ ] `nyquist_compliant: true` set in frontmatter once Wave 0 lands

**Approval:** pending — flips to approved on completion of Wave 0 plus passing make test green run.
