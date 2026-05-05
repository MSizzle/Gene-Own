---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: Brownfield Fidelity Rebuild
status: complete
stopped_at: All 7 phases verified PASS; /gsd-audit-milestone v1.0 returned tech_debt (paperwork only); doc-refresh applied — ready for /gsd-complete-milestone v1.0
last_updated: "2026-05-05T00:00:00Z"
last_activity: 2026-05-05 -- /gsd-audit-milestone v1.0 returned 58/60 satisfied + 2 partial-by-design + 0 unsatisfied; doc-refresh commit flips 23 stale REQUIREMENTS.md trace rows + 2 stale Nyquist frontmatter flags; v1.0-MILESTONE-AUDIT.md written
progress:
  total_phases: 7
  completed_phases: 7
  total_plans: 23
  completed_plans: 23
  percent: 100
---

# Project State

## Project Reference

See: `.planning/PROJECT.md` (updated 2026-04-23)

**Core value:** Deterministic, high-fidelity VCF parsing and reporting first; LLM explanation is additive and never authoritative.
**Current focus:** v1.0 milestone close — `/gsd-complete-milestone v1.0`

## Current Position

Phase: 06 (scope-parity-closure) — COMPLETE
Plan: 3 of 3 complete; 06-HUMAN-UAT.md status complete (4 pass / 0 issues / 1 third-party blocked)
Previous phase: 05.1 (ESCALATE-5.1 Bug Closure) — COMPLETE
Next step: /gsd-complete-milestone v1.0
Status: Audit returned tech_debt (paperwork only); doc-refresh applied — REQUIREMENTS.md trace + Nyquist frontmatter now reflect ground truth.
Last activity: 2026-05-05 -- /gsd-audit-milestone v1.0 returned 58/60 satisfied + 2 partial-by-design + 0 unsatisfied; doc-refresh commit applied; v1.0-MILESTONE-AUDIT.md at .planning/

Progress: `[██████████]` 100% of planned plans (23/23 complete)

## Performance Metrics

**Velocity:**

- Total plans completed: 11
- Average duration: ~4 min/plan
- Total execution time: ~0.9 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 1. Truth-Layer Correctness | 4/4 | ~16 min | ~4 min |
| 2. Background-Job Primitive | 2/2 | ~9 min 15s | ~4m 38s |
| 3. Explanation-Layer Hardening | 2/2 | ~32 min | ~16 min |
| 4. Real-Time UX | 0/TBD | — | — |
| 5. Annotator Registry + Tests | 3/4 | ~11 min | ~3m 40s |
| 6. Scope-Parity Closure | 2/3 | ~17m | ~8m 30s |

**Recent Trend:** Plan 03-02 finished in 27 min across two runtime sessions — the first executor agent ran out of usage budget after Task 1 step 2 (regex/phrases/helpers added but `explain_variant` body not yet extended and nothing committed); the orchestrator finished Task 1 inline and proceeded to Tasks 2–4 directly. All 4 implementation tasks landed atomically (one commit each), `tsc --noEmit` clean, Vite production build green (1584 modules, 184 KB JS gzipped to 58 KB), AI-08 architectural invariant test still passes. The `human-verify` checkpoint (Task 5 — live red-team smoke against Ollama) was auto-approved per `--auto` chain flag and deferred to the user via `/gsd-verify-work 3`.

*Updated after each plan completion.*

## Accumulated Context

### Roadmap Evolution

- 2026-04-24 — Phase 5.1 inserted after Phase 5: ESCALATE-5.1 Bug Closure (URGENT). Closes 4 Phase 1-4 bugs surfaced by Phase 5 tests (INGEST-07 multi-sample FORMAT, INGEST-11 QUAL nan/+inf coercion, PLAT-05 /api/health metadata). xfail markers become passing tests.

### Decisions

Decisions are logged in `PROJECT.md` → Key Decisions.
Recent/entering-state decisions affecting current work:

- **Pre-Phase 1:** Hand-rolled VCF parser retained (do not adopt `pysam`/`vcfpy`). `pysam` has no cp314 wheel (issue #1364); `vcfpy` transitively depends on `pysam`. Violates the "no compiler toolchain" install invariant. Status in `PROJECT.md` Key Decisions to be flipped from "⚠️ Revisit" to "Decided — hand-rolled hardened" when Phase 6 lands.
- **Pre-Phase 1:** Six-phase structure with non-negotiable ordering — truth correctness → job primitive → explanation hardening → real-time UX → annotators+tests → scope-parity closure. Source: `.planning/research/SUMMARY.md` §Implications.
- **Pre-Phase 3:** Explanation persistence deferred to V2-AI-01 to keep the "Explanation layer never writes" invariant intact.
- **Pre-Phase 6:** Gene-symbol search deferred to V2-Q-01 — fallback semantics when VCF lacks `INFO/GENE` need product-scope discussion, not a rebuild fix.
- **Plan 01-02:** UploadSizeCapExceeded extends Exception (not RuntimeError) — control-flow signal, not a subsystem error. _env_int pattern established for all future integer env-vars in this codebase.
- **Plan 01-03 D-04:** Single long-lived duckdb.connect() wraps entire file ingest — deliberately NOT via get_connection() CM which closes mid-txn; the only intentional exception to Pattern A.
- **Plan 01-03 D-05:** DELETE FROM variants WHERE upload_id = ? is first SQL after BEGIN — atomic replace-on-success / restore-on-failure for retries.
- **Plan 01-03 D-06:** update_upload_status stays on separate short-lived get_connection() — uploads row reflects failed even when variants txn rolls back.
- **Plan 01-03 D-11/D-13:** Header-check fast-fail + copy_with_size_cap stream-tally; both return HTTP 413 with _SIZE_CAP_MESSAGE naming gzip and .vcf.gz explicitly.
- **Plan 01-04 D-01:** Refuse-to-start is the only policy for MAJOR.MINOR mismatch; copy-pasteable mv command with UTC ISO timestamp; relative path only (T-04-03 mitigation).
- **Plan 01-04 D-02:** MAJOR.MINOR compare only via _major_minor() — patch bumps compatible, minor/major bumps not.
- **Plan 01-04 D-03:** Legacy DB (no schema_meta) seeded once with current duckdb.__version__; logger.warning emitted per exact D-03 wording.
- **Plan 01-04 deliberate print():** lifespan uses print(str(exc), file=sys.stderr) — single documented CLAUDE.md exception so refuse-to-start message lands above uvicorn traceback.
- **Plan 02-01 D-07/D-08:** Raw upload delete-on-completed via missing_ok=True + OSError guard (failed unlink logs but does not crash — DuckDB is authoritative). Startup-only sweep_stale_upload_files(); invalid HELIXARCHIVE_UPLOAD_RETENTION_HOURS falls back to default 24h with a warning log (NOT a RuntimeError like _env_int — sweep correctness must not block startup).
- **Plan 02-01 Pitfall 10:** `_safe_relative` is duplicated into `jobs.py` rather than imported from `vcf_parser.py` — the Truth Layer must not depend on the Job Manager. Phase 6 PLAT-10 will unify.
- **Plan 02-01 Rule 1 auto-fix:** `upload_vcf` converted from sync `def` to `async def`. FastAPI runs sync handlers in a worker thread via `run_in_threadpool`; anyio's `TaskGroup.start_soon` calls `asyncio.get_running_loop()` which raises RuntimeError in a worker thread. Research gap: 02-RESEARCH.md claimed `submit_ingest_job` was callable from a sync handler but only verified against a standalone anyio script, not through FastAPI's threadpool. Blocking `copy_with_size_cap` is now pushed to a worker thread via `anyio.to_thread.run_sync` so the event loop stays free.
- **Plan 02-02 D-04 lifespan order:** `initialize_database()` → `reconcile_orphaned_uploads()` → `verify_completed_uploads()` → `sweep_stale_upload_files()` → `async with job_lifespan(app): yield`. All four DB/FS hooks run BEFORE `yield` so no API request can observe an un-reconciled state (literal PLAT-03 "before any API request is served" clause).
- **Plan 02-02 SQL choice:** chose `NOT IN (SELECT DISTINCT upload_id FROM variants)` over `LEFT JOIN ... WHERE v.upload_id IS NULL` for verify — both produce the same plan on DuckDB, but NOT IN keeps the COUNT SELECT byte-identical to the UPDATE WHERE, shrinking Phase 5's test-assertion surface.
- **Plan 02-02 log levels:** reconcile uses `logger.info` (routine housekeeping on every boot post-crash); verify uses `logger.warning` (non-zero count means data-integrity recovery — operator must notice). Both silent on `count == 0` (clean boots accumulate no noise).
- **Plan 02-02 new status value:** `'corrupted'` joins `queued | processing | completed | failed` in the `uploads.status` TEXT column — no schema change required because there was never a CHECK constraint. UI currently renders it as generic error; distinct error-card surfacing deferred to Phase 6 (optional).
- **Plan 03-01 D-01:** Picked snpEff 4-tier taxonomy (HIGH/MODERATE/LOW/MODIFIER) over the DefaultAnnotator cue set for `_IMPACT_FLAGS` — standard external vocabulary, well-known to genomics audience.
- **Plan 03-01 D-05:** Added the FIRST/LAST clarifying sentence to RULE 1 verbatim per RESEARCH.md research-recommended addition (T-03-02 delimiter-smuggling mitigation). The system-prompt RULE 1 now explicitly tells the model the FIRST `<variant>` opens and the LAST `</variant>` closes — defense against the JSON-doesn't-escape-`</variant>` smuggling vector.
- **Plan 03-01 D-08:** Locked the 5-key explain_variant return shape (`explanation, disclaimer, warnings, refusal, fallback`) NOW even though plan 03-01 only populates two of them — plan 03-02 widens the body without re-touching the signature.
- **Plan 03-01 D-10 stricter alternative:** The architectural-invariant test ships TWO assertions instead of one — `from app.core.database` (canonical) AND `import app.core.database` (bare). CONTEXT.md D-10 Claude's Discretion permits this stricter form; both pass under the current `ai.py`.
- **Plan 03-01 deviation pattern (Rule 1):** When a plan's mandated literal text contains the exact substring its own verify command asserts is absent, reword to satisfy both intents — preserve the human-readable purpose of the comment/docstring while keeping the substring assertion sound. Recorded twice in this plan: architectural-invariant comment (`ai.py`) and test docstring (`test_architectural_invariants.py`).
- **Plan 03-02 D-06:** `_FORBIDDEN_VERB_RE` covers 19 inflections across 4 verb roots (diagnose, prescribe, treat, cure) with `\b` word-boundary + `re.IGNORECASE`. Compiled once at module load. Verified against the 28-case suite from RESEARCH.md.
- **Plan 03-02 D-07:** `_REFUSAL_PHRASES` is a 14-phrase lowercase tuple matching common llama3/mistral/gemma refusal patterns. Substring match (no word-boundary) is intentional — covers "I can't" and "I cannot" both. Single `.lower()` on input, `any()` over the tuple with early exit.
- **Plan 03-02 D-09 dispatch order:** In `FindingCards`, the IIFE checks branches in this order: `!entry` → null, `typeof entry === "string"` → loading sentinel/error, `entry.refusal && entry.fallback` → fallback panel (CHECKED BEFORE warnings — refusal is the more prominent safety outcome), `entry.warnings.length > 0` → advisory banner, default → plain explanation. Refusal branch wraps the raw model text in `<details>` so REQ AI-06 (no silent hiding) is honored even on refusal.
- **Plan 03-02 D-12:** `/api/variants/{id}/explain` is now a pure pass-through — local variable renamed `explanation` → `result` to make the dict-not-string nature explicit; `return result` directly, no rebuild. The previous `return {"explanation": ..., "disclaimer": RESEARCH_DISCLAIMER}` rebuild that double-wrapped Plan 03-01's dict is gone.
- **Plan 03-02 logging policy:** `logger.warning("Forbidden-verb count=%d in LLM output", len(warnings))` fires on non-empty warnings; `logger.info("LLM refusal detected for variant explain")` fires on refusal. NEITHER logs the payload, variant_id, refusal phrase, or explanation text — genomic data is re-identifying (Pitfall 10).
- **Plan 03-02 two-commit Task 1 landing:** First executor agent hit usage limit after adding regex/phrases/helpers to `ai.py` but before extending `explain_variant`'s body. Orchestrator finished Task 1 inline (single edit + commit `fc46383`); no half-state was ever committed. Recovery pattern: when an executor runs out of budget mid-task, the orchestrator can complete the task inline without spawning a continuation agent — reliable when the remaining work is well-scoped and the orchestrator has already loaded the plan context.
- **Plan 04-01 — sse-starlette pin widened to `>=2,<4`:** No cp314 wheel for sse-starlette 2.x; pip installed 3.3.4. API is identical; pin widened to >=2,<4 to avoid broken installs on Python 3.14.
- **Plan 04-01 — Named SSE events require addEventListener not onmessage:** Backend emits `event: snapshot` / `event: progress` named events. Browser `onmessage` only fires for unnamed default events. Hook uses `addEventListener("snapshot", ...)` and `addEventListener("progress", ...)`.
- **Plan 04-01 — BlockingPortal outside TaskGroup:** Portal opened before TaskGroup so it outlives ingest threads winding down at shutdown. `events.set_portal(None)` after portal context exit makes `publish()` a safe no-op post-shutdown.
- **Plan 04-02 D-12:** density_summary DELETE+INSERT runs inside the same long-lived duckdb.connect() transaction as variants — ROLLBACK undoes both tables atomically; idempotent on retry (pairs with D-05 DELETE FROM variants).
- **Plan 04-02 D-11 lazy import:** `from app.api.events import publish` is lazy-imported inside `process_vcf_file` body — Truth Layer does not hard-depend on API layer at module import time.
- **Plan 04-02 — corrupted not published:** `corrupted` status is set by `verify_completed_uploads()` at startup before any SSE subscribers exist; no publish callsite needed in `process_vcf_file`.
- **Plan 04-02 — variant_density rewrite:** Response shape byte-identical (chrom, megabase_bin, count); no TS type changes. `upload_id=None` path SUMs across uploads; `upload_id=X` path filters. Both parametrized (T-04-02-01 mitigated).
- **Plan 04-03 D-16:** CORS removal is total — no env-var guard, no DEBUG mode. Same-origin production + Vite proxy in dev make CORS redundant; its presence masks proxy misconfigurations.
- **Plan 04-03 D-17:** NoStoreApiMiddleware registered via add_middleware (outermost) — covers 404s, error handlers, and SSE EventSourceResponse that bypass route-level dependencies.
- **Plan 04-03 D-18:** SpaStaticFiles uses `response.status_code == 200` guard before setting headers — avoids touching 404 redirect responses from StaticFiles html=True fallback.
- **Plan 04-03 polling:** AbortError from ctl.abort() treated identically to network failure — rejected allSettled entry whose prior state persists; no console.error needed.
- **Plan 05-01 — vitest run --passWithNoTests:** `vitest run` (v1.x) exits code 1 on empty test suite. Added `--passWithNoTests` to the npm test script so `make test` exits 0 before plans 05-02/05-03 land test files. Flag is removed from consideration once tests exist (it becomes a no-op).
- **Plan 05-01 — vitest config merged into vite.config.ts:** Import changed from `"vite"` to `"vitest/config"` per Pitfall 6 — keeps path resolution and plugin config in sync with the test runner; no separate `vitest.config.ts` file needed.
- **Plan 05-02 D-01/D-03:** ANNOTATORS dict defined before BaseAnnotator in annotators.py; string literal `"BaseAnnotator"` in type hints avoids forward-ref NameError. `@register("default")` applied to DefaultAnnotator at class definition — vcf_parser.py:61 `DefaultAnnotator()` call-site intentionally untouched.
- **Plan 05-02 D-02:** `register()` raises `ValueError("Annotator already registered: {name}")` on duplicate — fail-loud, no silent overwrite.
- **Plan 05-02 D-04:** `get_annotator()` raises `KeyError(f"Unknown annotator: {name!r}. Known: {known}")` — explicit over silent-None.
- **Plan 05-02 conftest.py isolation:** `importlib.reload()` in autouse fixture re-executes module-level `@register("default")` so each test starts with a clean one-entry registry (Pitfall 1 mitigation, T-05-05 threat).
- **Plan 05-03 mock namespace:** `app.api.routes.copy_with_size_cap` and `app.api.routes.get_variant` — routes.py uses `from app.core.X import Y` so mocks must target the bound name in `app.api.routes`, not the source module. Standard Python mock convention.
- **Plan 05-03 litellm mock path:** `litellm.completion` (package root) — `ai.py` does a lazy `import litellm` inside `explain_variant`'s body; patching the package-level name intercepts the call correctly.
- **Plan 05-03 DAL source inspection:** BEGIN/ROLLBACK assertions target `vcf_parser.py` (not `database.py`) — the ingest transaction is managed in `process_vcf_file`, not in the DAL module.
- **Plan 05-03 ESCALATE-5.1 bugs found:** INGEST-07 (multi-sample FORMAT silently dropped), INGEST-11 (QUAL=nan → float nan, QUAL=inf → float inf), PLAT-05 (health missing version/git_sha/started_at/build_id). All escalated via pytest.xfail — NOT fixed inline per D-07.
- **Plan 05.1-01 D-01:** _format/_samples folded into info_json blob under reserved keys; schema_meta.schema_version NOT bumped. _row_to_params shallow-copies info dict before injection.
- **Plan 05.1-01 D-02/D-03:** parse_vcf_line gains sample_names=None optional param; keys added only for len(columns)>=9; iter_vcf_records captures #CHROM columns[9:] for real sample names; 1-indexed f"sample_{i}" fallback when names absent.
- **Plan 05.1-01 file location:** _row_to_params lives in vcf_parser.py (not database.py) — plan interfaces header had mislabeled file; code actions were correct.
- **Plan 05.1-02 D-04:** parse_qual coerces nan/+inf/-inf to None via math.isfinite() after float() conversion; no counter or Diagnostics surfacing (Phase 6 scope per ROADMAP "(partial)").
- **Plan 05.1-02 D-09:** test_qual_nan_coerced and test_qual_inf_coerced xfail markers replaced with direct assertions; test_qual_neg_inf_coerced added as new dedicated test.
- **Plan 05.1-03 D-05/D-06:** New app/core/build_info.py: VERSION hardcoded "1.0.0"; GIT_SHA via subprocess.run list-form with timeout=2.0+fallback; STARTED_AT UTC ISO-8601 at import; BUILD_ID = version+sha7 or version+dev. Single logger.info on unknown-git-sha path only.
- **Plan 05.1-03 D-06 __init__.py:** app/__init__.py uses hardcoded __version__ = "1.0.0" (NOT imported from build_info) to avoid startup-side-effect chain; values kept mirrored manually.
- **Plan 05.1-03 D-07/D-09:** health() returns 6-field plain dict (no pydantic); test_health_metadata_shape ESCALATE-5.1 xfail replaced with direct assertions on all 6 fields. PLAT-05 fully closed.
- **Plan 05.1-04 D-10:** ROADMAP.md Phase 6 Requirements annotated with verbatim D-10 parentheticals for INGEST-07/11/PLAT-05. PLAT-05 removed from Phase 6 Distribution count (21→20) and Coverage table Phase 6 column; placed in Phase 5 column with *(5.1)* annotation. INGEST-07/11 stay Pending with sliver-closure notes. Phase 5.1 summary checkbox and progress table updated to Complete 2026-04-25.
- **Plan 06-01 D-01/D-02:** ALT classification taxonomy `_ALT_CLASS_PRIORITY = {symbolic: 5, breakend: 4, complex: 3, indel: 2, snv: 1}` — multi-allelic worst-class wins via `max()`. `_alt_class` and `_alt_span` join `_format`/`_samples` as reserved-underscore keys folded into `info_json` by `_row_to_params` (Phase 5.1 D-01 pattern). Span derived from `INFO/END - pos` for symbolic; `max(len(REF), len(ALT[0]))` fallback.
- **Plan 06-01 D-03:** New `parse_info_header(header_lines)` helper parses `##INFO=<ID=…,Type=…>` declarations into `dict[str, str]` registry; threaded into `parse_vcf_line(info_types=)`. New `_coerce_info_value(raw, type_decl)` applies Integer/Float/Flag/Character/String coercion with `math.isfinite` filter for non-finite floats (Phase 5.1 D-04 pattern reused).
- **Plan 06-01 D-05:** Two-track truncation detection in `iter_vcf_records` — `try/except (EOFError, OSError, zlib.error)` for stream corruption + `bytes_consumed < 0.99 * file_size` sentinel for clean-EOF on plain `.vcf` only (gzip skipped — decoded text byte count > on-disk byte count). Yields `{"__truncated__": True, "reason": ...}` sentinel; `process_vcf_file` raises `VCFParseError` to trigger ROLLBACK then swallows it (truncation is expected outcome, not programmer error) after marking failed with `next_steps="File appears truncated. Re-download and retry."`.
- **Plan 06-01 D-06 schema bump:** `ALTER TABLE uploads ADD COLUMN IF NOT EXISTS diagnostics_json TEXT DEFAULT '{}'` + `UPDATE schema_meta SET schema_version = 2 WHERE schema_version = 1` run AFTER the existing seed-or-refuse block in `initialize_database()`. Fresh DB: seeded at v1 → bumped to v2 same call. v2 DB: idempotent no-op via IF NOT EXISTS + WHERE filter. PLAT-01 refuse-to-start is unaffected (Phase 1 D-01 fires only on DuckDB-library MAJOR.MINOR mismatch, not app schema_version bumps).
- **Plan 06-01 D-06 counter persistence:** 8-key counter dict `(qual_numeric, qual_missing_dot, qual_nan_inf_coerced, qual_unparseable, info_unparseable, alt_symbolic, alt_breakend, alt_complex)` written via `con.execute("UPDATE uploads SET diagnostics_json = ?::JSON ...")` INSIDE the long-lived ingest transaction BEFORE `con.execute("COMMIT")` — atomic with variant insert / ROLLBACK (Phase 1 D-04 pattern reused). `alt_snv` and `alt_indel` NOT counted per Open Question 2 (implied by total - sum(others)).
- **Plan 06-01 _qual_raw passthrough:** `parse_vcf_line` writes raw QUAL string to `result["_qual_raw"]` so `process_vcf_file._bump_record_counters` can classify the disposition (numeric/missing-dot/nan-inf/unparseable) without changing `parse_qual`'s signature. Field is internal — `_row_to_params` does NOT fold it into `info_json` (no DB schema impact).
- **Plan 06-01 list_uploads/get_upload diagnostics field rename:** TEXT field `diagnostics_json` → dict field `diagnostics: dict[str, int]` via new `_parse_diagnostics_blob` helper. Empty/missing/malformed → `{}` (column default `'{}'` guarantees non-null Record<string, number> on TS side per RESEARCH Open Question 3). `/api/diagnostics` inherits the additive field automatically — no `routes.py` change needed; CLAUDE.md no-Pydantic rule preserved.
- **Plan 06-01 _safe_relative duplicates left in place:** Plan 06-03 D-14 owns the unification into `app/core/paths.py`. Both copies (vcf_parser.py:57-61, jobs.py:20-24) intentionally untouched here.
- **Plan 06-02 D-07 verbatim inline style attributes (not Tailwind):** disclaimer + Prometheus watermark relocated from `<footer>` (sticky bottom) to fixed-position root-layout overlays as siblings of `<main>`. Inline `style={{ position:"fixed", ..., pointerEvents:"none", zIndex:1000 }}` per CONTEXT D-07 verbatim CSS spec; jsdom-safe assertion via `style.pointerEvents` rather than Tailwind class string. Old `<footer className="sticky bottom-0 ...">` rendering removed entirely (DISCLAIMER constant at main.tsx:11 stays in scope).
- **Plan 06-02 D-08 sessionStorage key + try/catch wrap:** `helixarchive.sample-names-revealed` ("1" = revealed, "0" = masked, absent = masked). Both `getItem` and `setItem` wrapped in try/catch — degrades silently when Safari private mode throws (WebKit Bug 157010); in-memory state still flips even when persistence fails.
- **Plan 06-02 D-09 Toast in-house (no third-party dep):** `<Toast>` is ~38 LoC; `react-hot-toast`/`sonner`/`@radix-ui/react-toast` not added. `setTimeout` 8000ms cleanup on unmount; manual dismiss via lucide-react `<X>` icon (existing dep). `role="status"` + `aria-live="polite"` (NOT `role="alert"`) per WAI-ARIA 1.2 §status — non-blocking error toasts must not interrupt screen readers. `z-[1100]` above disclaimer's `zIndex:1000` per RESEARCH §6.
- **Plan 06-02 D-10 DiagnosticsView refactored to receive `health` prop:** App() owns the fetch and passes data down (presentational pattern, consistent with existing StatsStrip prop pattern). Build Metadata strip uses `health.git_sha.slice(0, 7)` for short-SHA. Per-upload Parser Counters table renders 6 dispositions (qual_numeric/qual_nan_inf_coerced/qual_unparseable/alt_symbolic/alt_breakend/alt_complex) — `qual_missing_dot` and `info_unparseable` from Plan 06-01's 8-key taxonomy are aggregate-only and not surfaced per-upload (minimal-V1 framing).
- **Plan 06-02 D-11 TS types simplified:** `UploadStatus.diagnostics: Record<string, number>` (non-nullable, NOT `| null`) per RESEARCH Open Question 3 — DuckDB column default `'{}'` guarantees no null on the wire. `Variant.info_json` refined from `unknown` to a structured shape with reserved-underscore keys. New `Health` type added for `/api/health` response (6 fields, mirrors PLAT-05 shape verbatim).
- **Plan 06-02 D-21 monolithic main.tsx preserved:** `App()` and `DiagnosticsView()` exported as named exports for test imports; module-bottom mount path gated on `document.getElementById("root") !== null` so test imports of `{ App }` / `{ DiagnosticsView }` do not trigger createRoot's "Target container is not a DOM element" error. No RootLayout.tsx extraction per CONVENTIONS.md §TS/React monolithic-main.tsx convention.
- **Plan 06-02 Toast/hook deliverables not yet wired into live error paths:** per CONTEXT D-09 the Toast component itself is the deliverable; live wiring (Toast surfaced on `useUploadProgress` error path; `useSampleNameMasking().displayName` consumed by FindingCards / sample-keyed render paths) is deferred to manual UAT during Plan 06-03's run-book step. VALIDATION.md treats `Toast.test.tsx` as the closure signal for UI-10.

### Pending Todos

None yet.

### Blockers/Concerns

- **Phase 1 research flag — DuckDB migration policy: RESOLVED 2026-04-23** via `/gsd-discuss-phase 1 --auto`. Decision D-01: refuse-to-start with export instructions on any `MAJOR.MINOR` mismatch; never auto-rename. D-03 seeds `schema_meta` on the existing legacy DB one time. See `.planning/phases/01-truth-layer-correctness/01-CONTEXT.md`.
- **Phase 5.1 candidate bugs (from 05-03 xfail audit):** INGEST-07 (multi-sample FORMAT), INGEST-11 (QUAL nan/inf coercion), PLAT-05 (health metadata). Consider `/gsd-insert-phase 5.1` before Phase 6 to fix these regressions against the test suite.

## Deferred Items

Items carried forward from prior work (catalogued at rebuild start):

| Category | Item | Status | Deferred At |
|----------|------|--------|-------------|
| AI | V2-AI-01 — persist explanations per `variant_id` | Deferred to v1.1 | 2026-04-23 |
| AI | V2-AI-02 — SSE-streamed explanation tokens | Deferred to v1.1 | 2026-04-23 |
| AI | V2-AI-03 — in-UI Ollama model picker | Deferred to v1.1 | 2026-04-23 |
| Query | V2-Q-01 — gene-symbol free-text search | Deferred to v1.1 | 2026-04-23 |
| Query | V2-Q-02 — CSV export of filtered variants | Deferred to v1.1 | 2026-04-23 |
| Query | V2-Q-03 — side-by-side upload comparison | Deferred to v1.1 | 2026-04-23 |
| Annotators | V2-ANN-01 — bundled ClinVar annotator | Deferred to v2 | 2026-04-23 |
| Annotators | V2-ANN-02 — bundled dbSNP annotator | Deferred to v2 | 2026-04-23 |
| Ops | V2-OPS-01 — "Delete all data" destructive action | Deferred to v1.1 | 2026-04-23 |
| Ops | V2-OPS-02 — first-launch research-only modal | Deferred to v1.1 | 2026-04-23 |

## Session Continuity

Last session: 2026-04-29T23:46:00Z
Stopped at: Plan 06-02 complete — ready for Plan 06-03 (Platform hygiene + deps + run-book)
Resume file: .planning/phases/06-scope-parity-closure/06-02-SUMMARY.md
Next action (autonomous): /gsd-plan-phase 6 plan 03 (auto-advance enabled per workflow._auto_chain_active=true).
