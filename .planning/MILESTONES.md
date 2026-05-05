# Milestones

Shipped versions of HelixArchive. Most-recent first.

---

## v1.0 — Brownfield Fidelity Rebuild

**Shipped:** 2026-05-05
**Phases:** 7 (1, 2, 3, 4, 5, 5.1, 6) | **Plans:** 22 | **Audit:** [v1.0-MILESTONE-AUDIT.md](./milestones/v1.0-MILESTONE-AUDIT.md)
**Archive:** [v1.0-ROADMAP.md](./milestones/v1.0-ROADMAP.md) · [v1.0-REQUIREMENTS.md](./milestones/v1.0-REQUIREMENTS.md)

### Delivered

A local-first, privacy-preserving VCF research dashboard. Single-process FastAPI serves the React SPA and processes VCF files deterministically into DuckDB; optional explanations come from a local Ollama LLM via LiteLLM. Nothing leaves the machine except calls to `localhost:11434`. Every gap between `genown_initial_scope.md` and the as-built code is closed: correctness, safety, scope-parity, and a verified clean-checkout run-book.

### Key Accomplishments

1. **Hardened Truth Layer** — indexed `get_variant` lookup, transactional ingest with `BEGIN`/`COMMIT`/`ROLLBACK`, idempotent re-ingest via `DELETE WHERE upload_id`, 2 GB upload cap with 413 + `.vcf.gz` hint, dual-track schema versioning that refuses to start on DuckDB MAJOR.MINOR mismatch.
2. **Background-Job Primitive** — lifespan-owned `anyio.create_task_group()` Job Manager replaces FastAPI `BackgroundTasks`; startup `reconcile_orphaned_uploads` + `verify_completed_uploads` ensure orphans from `kill -9` are always cleaned up before any API request is served.
3. **Explanation-Layer Hardening** — whitelisted JSON-serialized payload, `<variant>...</variant>` delimiter, system prompt RULE 1 explicit FIRST/LAST clarification (delimiter-smuggling defense), forbidden-verb scan + refusal detection with three-way UI render (advisory banner / fallback panel / plain), `app/core/ai.py` cannot import from `app/core/database.py` (architectural invariant test).
4. **Real-Time UX** — SSE progress endpoint with `BlockingPortal` bridge from sync ingest threads; materialized `density_summary` table populated atomically inside the ingest transaction; per-tick `AbortController` polling with `Promise.allSettled`; CORS middleware removed; `Cache-Control: no-store` on `/api/*` and `index.html`, immutable on hashed assets.
5. **Pluggable Annotator Registry + Test Suite** — `ANNOTATORS` dict + `@register("name")` decorator + duplicate-name rejection; 120 pytest + 29 vitest cases all green via single `make test` command.
6. **Scope-Parity Closure** — symbolic ALT classification, INFO header-driven typed coercion, flag-only INFO, `.vcf.gz` truncation sentinel, persistent disclaimer + Prometheus watermark overlays, sessionStorage-backed sample-name masking, in-house `<Toast>` primitive, dep pin discipline (no `pysam`/`vcfpy`/`class-variance-authority`/telemetry SDKs), `app/core/paths.py` unified `_safe_relative`, `EADDRINUSE` friendly fail, README §Run-book end-to-end.

### Stats

| Metric | Value |
|--------|-------|
| Phases | 7 (one urgent insertion: 5.1 ESCALATE-5.1 Bug Closure) |
| Plans | 22 |
| Files changed | 173 |
| Lines added | +47,766 |
| Backend Python LOC | 3,922 |
| Frontend TS/TSX LOC | 1,359 |
| Test LOC | 1,668 |
| Tests | 120 pytest + 29 vitest (all green) |
| Commits | 149 |
| Timeline | 12 days (2026-04-23 → 2026-05-05) |
| Requirements | 60/60 satisfied (58 fully + 2 partial-by-design) |

### Known Deferred Items at Close

**Live UI consumer wiring (UI-09 + UI-10) — accepted in `06-HUMAN-UAT.md` Tests 3 & 4:**
- `useSampleNameMasking()` hook — passes unit tests; not yet imported by any production component. v1.1 path: extend `FindingCards.tsx` to render per-sample summary using `displayName`.
- `<Toast>` component — passes unit tests; not yet wired into `useUploadProgress.onerror` or `App.refresh()` rejected fetch entries. v1.1 path: surface from both error sites.

**Pre-Nyquist phases (paperwork):**
- Phases 01, 02, 04 have no `VALIDATION.md`. Optional retroactive `/gsd-validate-phase {N}` if v1.1 wants paperwork closure.

**Third-party blocker — not HelixArchive code:**
- DELV-05 / 06-HUMAN-UAT Test 2: Ollama runner crashes at model load on Apple M5 + macOS 25 (`ggml_metal_library_init` static_assert failure on Metal4). HelixArchive surfaces a clean 503; backend behavior verified correct. Re-test after `brew upgrade ollama`.

### Deferred to V2

V2-AI-01..03 (persist explanations, SSE-streamed tokens, in-UI model picker) · V2-Q-01..03 (gene search, CSV export, side-by-side compare) · V2-ANN-01..02 (bundled ClinVar / dbSNP annotators) · V2-OPS-01..02 (delete-all-data, first-launch modal). See `.planning/PROJECT.md` for current backlog.

---

*This index lists every shipped milestone. New entries are added at the top by `/gsd-complete-milestone`.*
