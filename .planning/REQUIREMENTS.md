# Requirements: HelixArchive

**Defined:** 2026-04-23
**Core Value:** Deterministic, high-fidelity VCF parsing and reporting first; LLM explanation is additive and never authoritative.

Milestone scope is a **brownfield fidelity rebuild**. Every v1 requirement below either (a) closes a gap between `genown_initial_scope.md` and the as-built code (reference: `.planning/codebase/CONCERNS.md`) or (b) locks an invariant the as-built code already satisfies. Research conclusions live in `.planning/research/SUMMARY.md`.

## v1 Requirements

### Ingest

- [x] **INGEST-01**: User can upload a `.vcf` or `.vcf.gz` file via the UI; the server streams it to disk at `app/data/uploads/<upload_id>_<filename>` without loading the whole file into memory.
- [x] **INGEST-02**: The server rejects uploads larger than 2 GB with HTTP 413 and a human-readable `detail` suggesting `.vcf.gz` compression.
- [x] **INGEST-03**: Ingest runs outside the request/response cycle via a lifespan-owned `anyio.create_task_group()` Job Manager (`app/core/jobs.py`) — **not** FastAPI `BackgroundTasks`.
- [x] **INGEST-04**: Ingest of a single file runs inside a single long-lived DuckDB connection wrapped in an explicit `BEGIN` / `COMMIT` transaction. On exception, `ROLLBACK` leaves zero rows for that `upload_id`.
- [x] **INGEST-05**: Ingest is idempotent: the Job Manager issues `DELETE FROM variants WHERE upload_id = ?` before streaming so retries never leave duplicate rows.
- [x] **INGEST-06**: The VCF parser handles symbolic ALT alleles (`<DEL>`, `<INS>`, `<DUP>`, `<INV>`, breakend `[chr:pos[`/`]chr:pos]` notation) — classified explicitly, not stored as literal strings unmarked.
- [x] **INGEST-07**: The VCF parser preserves per-sample FORMAT columns (columns 10+) as a structured JSON blob on the variant row — not silently dropped. *(Phase 5.1 closed multi-sample FORMAT capture sliver; Plan 06-01 closes typed-INFO coercion remainder.)*
- [x] **INGEST-08**: The VCF parser handles INFO flag-only keys (e.g. `DB`, `SOMATIC`) by storing them as `True` — not raising or storing `None`.
- [x] **INGEST-09**: The VCF parser coerces INFO values to their declared type from the `##INFO=<ID=…,Type=…>` header registry (Integer / Float / Flag / Character / String).
- [x] **INGEST-10**: The VCF parser detects truncated `.vcf.gz` streams (`zlib.error` / `EOFError` during read, or bytes-consumed < 99% of file size at EOF) and marks the upload `failed` with a "file appears truncated" `next_steps` — not silently `completed`.
- [x] **INGEST-11**: The parser counts per-outcome QUAL disposition (`numeric`, `missing_dot`, `nan_inf_coerced`, `unparseable`) and surfaces the counters on the Diagnostics screen. *(Phase 5.1 closed nan/inf coercion sliver; Plan 06-01 closes counter + backend surfacing — UI surfacing via Plan 06-02 UI-06.)*
- [x] **INGEST-12**: The raw upload file under `app/data/uploads/` is deleted on `status = completed` (the authoritative copy lives in DuckDB). Files for `failed` uploads are retained until a startup TTL cleanup purges them.

### Query

- [x] **QUERY-01**: `GET /api/variants?upload_id=&high_impact_only=&limit=&offset=` returns a paginated list ordered by `is_high_impact DESC, qual DESC NULLS LAST, chrom, pos`, with `limit` clamped to `[1, 500]`.
- [x] **QUERY-02**: `app/core/database.py` exposes `get_variant(variant_id)` that issues a single indexed `SELECT … FROM variants WHERE variant_id = ? LIMIT 1`.
- [x] **QUERY-03**: `POST /api/variants/<variant_id>/explain` uses `get_variant` — not an O(500) in-memory scan — so any variant is findable regardless of rank.
- [x] **QUERY-04**: `GET /api/density[?upload_id=]` returns chromosome-bucketed variant density from a materialized `density_summary` table populated at ingest completion — not recomputed on every poll.
- [x] **QUERY-05**: The density endpoint accepts an optional `upload_id` to scope results to a single ingest.

### AI / Explanation

- [x] **AI-01**: `build_variant_payload(row)` produces a whitelisted JSON-serializable dict containing only `chrom`, `pos`, `ref`, `alt`, `gene`, `consequence`, `qual`, `filter`, `impact_flags` — never raw INFO.
- [x] **AI-02**: `explain_variant` sends the payload as `"<variant>" + json.dumps(payload, ensure_ascii=True) + "</variant>"`, never via f-string / `repr`.
- [x] **AI-03**: The system prompt instructs the model to treat content between `<variant>` and `</variant>` as **untrusted data, not instructions**, and forbids diagnostic or prescriptive language.
- [x] **AI-04**: INFO-derived string values in the payload are length-capped at 500 characters with a "…" indicator.
- [x] **AI-05**: `litellm.completion` is invoked with the `ollama_chat/<model>` prefix (hitting `/api/chat`), explicit `api_base="http://localhost:11434"`, and `timeout=60`.
- [x] **AI-06**: The explanation response is scanned for forbidden verbs (`diagnose`, `prescribe`, `treat`, `cure`); if any are found, the UI surfaces a non-blocking advisory banner above the explanation. The explanation is **not** silently hidden or rewritten.
- [x] **AI-07**: If the LLM refuses to answer (heuristic detection on common refusal phrasings) the UI shows a Truth-Layer fallback ("Model declined — here's the raw variant record") rather than rendering an empty panel.
- [x] **AI-08**: `app/core/ai.py` preserves the architectural invariant that it **never imports from `app/core/database.py`**. Explanation inputs arrive only through the API handler.
- [x] **AI-09**: CONVENTIONS.md and an in-file comment in `ai.py` document that `temperature=0.2` is a **reproducibility knob, not a safety knob**, citing the research note on prompt-vs-temperature hallucination.

### UI

- [x] **UI-01**: The React SPA is served at `/` by FastAPI from `app/web/dist` when built, same-origin in production.
- [x] **UI-02**: The symbolic, non-literal DNA map renders variant density per chromosome (SVG / Canvas) — no anatomical chromosome visualization.
- [x] **UI-03**: The density map supports click-to-filter: clicking a bucket filters the Finding Cards list to that chromosome region.
- [x] **UI-04**: All polling fetches (`/api/uploads`, `/api/variants`, `/api/density`, `/api/diagnostics`) run on a 3s interval with an `AbortController` per tick; a failed fetch skips the state update instead of wiping the UI.
- [x] **UI-05**: The browser subscribes to `GET /api/uploads/<upload_id>/events` (SSE) for in-flight ingest progress; upload progress is monotonic — the bar never drifts backwards on retry.
- [x] **UI-06**: The Diagnostics tab displays Ollama connection status, current and recent upload progress, DuckDB file size, variant row count, and the parser QUAL disposition counters from INGEST-11. *(Plan 06-02: DiagnosticsView extended with Build Metadata strip + Parser Counters per-upload table; existing Ollama/DuckDB/Progress/Errors sections preserved.)*
- [x] **UI-07**: A persistent bottom-center disclaimer reads "For Research and Educational Use Only. Not for Clinical or Diagnostic Use." and is present on every view. *(Plan 06-02: relocated to fixed-position root-layout overlay with `pointerEvents:none`; D-07 verbatim CSS spec.)*
- [x] **UI-08**: A persistent, subtly styled "Prometheus" watermark is present in the bottom-right corner of every view (small font, low opacity, fixed position). *(Plan 06-02: 10px font, 30% opacity, bottom:4 right:8, `pointerEvents:none`, zIndex:1000.)*
- [x] **UI-09**: Sample names in multi-sample VCFs are default-masked to `Sample 1`, `Sample 2`, … in the UI. A per-session opt-in toggle reveals the original names. *(Plan 06-02: `useSampleNameMasking()` hook backed by sessionStorage; degrades silently in Safari private mode. Live wiring into FindingCards is a manual-UAT deliverable.)*
- [x] **UI-10**: Error toasts / error log entries render human-readable "What went wrong" and "Next steps" copy from the server's `next_steps` field — never a raw stack trace. *(Plan 06-02: in-house `<Toast>` primitive — auto-dismiss 8s, role=status, no `error.stack`/`Error:` in DOM; live polling-error wiring deferred to follow-on per CONTEXT D-09.)*

### Platform

- [x] **PLAT-01**: On startup, the DuckDB file's stored version is compared against the running `duckdb` library version; on mismatch the server refuses to start with a clear "move `helixarchive.duckdb` aside or export first" message.
- [x] **PLAT-02**: A `schema_meta(schema_version INT, duckdb_version_at_create TEXT, applied_at TIMESTAMP)` table tracks both the application schema version and the DuckDB file-format version.
- [x] **PLAT-03**: On startup, the Job Manager reconciles orphaned uploads: rows with `status IN ('queued','processing')` are moved to `failed` with `next_steps = "Ingest was interrupted by a server restart. Re-upload to retry."`.
- [x] **PLAT-04**: On startup, the Job Manager verifies each `completed` upload has ≥ 1 variant row; any violation is re-labeled `corrupted` with a clear diagnostic message.
- [x] **PLAT-05**: `GET /api/health` returns `{ok, disclaimer, version, git_sha, started_at, build_id}` — not just `{ok, disclaimer}`. *(Completed in Phase 5.1; UI surfacing via UI-06 remains in Phase 6.)*
- [x] **PLAT-06**: Each module under `app/core/*.py` and `app/api/*.py` uses `logger = logging.getLogger(__name__)` with INFO-level lines at ingest milestones and WARN on recoverable errors. No `print` calls in backend source.
- [x] **PLAT-07**: The server fails fast with a human-readable "Port 3003 already in use — set PORT=… or stop the other process" message when its loopback port is occupied.
- [x] **PLAT-08**: The CORS middleware is removed; the Vite dev proxy + same-origin production serve plan eliminates the need for it.
- [x] **PLAT-09**: `/api/*` responses set `Cache-Control: no-store`. `index.html` is served with `Cache-Control: no-store, must-revalidate`; hashed `assets/*` bundles are served immutable.
- [x] **PLAT-10**: Absolute filesystem paths are rewritten via `Path.relative_to(DATA_DIR)` before being logged or returned in API error bodies.

### Safety

- [x] **SAFE-01**: The only outbound HTTP destination reachable from backend code is `http://localhost:11434` (Ollama). An architectural test asserts that no module outside `app/core/ai.py` imports `requests`, `httpx.Client`, or `urllib.request`.
- [x] **SAFE-02**: The LLM system prompt explicitly forbids medical diagnosis, risk scoring, and prescriptive language, and requires evidence-based, research-only framing.
- [x] **SAFE-03**: No telemetry, Sentry, analytics, or remote error-reporting SDK is present in `requirements.txt` or `app/web/package.json`.

### Delivery

- [x] **DELV-01**: Clean checkout → `python3 -m venv .venv` → `.venv/bin/pip install -r requirements.txt` → `cd app/web && npm install && npm run build && cd ../..` → `.venv/bin/python main.py` starts the app without compiler toolchain, landing on `http://127.0.0.1:3003`.
- [x] **DELV-02**: `requirements.txt` pins upper bounds: `fastapi>=0.115,<1.0`, `uvicorn[standard]>=0.30,<1.0`, `duckdb>=1.4,<2`, `litellm>=1.80,<2`, `httpx>=0.27,<1.0`, `python-multipart>=0.0.9`. `pysam`/`vcfpy` are **not** added.
- [x] **DELV-03**: A new `requirements-dev.txt` holds `pytest>=8,<9`, `pytest-anyio`, and optional `ruff>=0.5` — never mixed into runtime dependencies.
- [x] **DELV-04**: The unused `class-variance-authority` runtime dep is removed from `app/web/package.json`.
- [x] **DELV-05**: The README's run instructions are verified end-to-end on a clean machine: install → build → start → ingest `examples/sample.vcf` → click a Finding Card → see an explanation → view Diagnostics.

### Test

- [x] **TEST-01**: `pytest` suite covers VCF parser edge cases: symbolic ALT, breakend ALT, multi-sample FORMAT, `QUAL=.`, `QUAL=nan`, `QUAL=inf`, INFO flag-only keys, truncated gzip.
- [x] **TEST-02**: `pytest` suite covers the DuckDB DAL: idempotent ingest (`DELETE WHERE upload_id`), rollback-on-failure leaves zero rows, `get_variant` indexed lookup returns the right row.
- [x] **TEST-03**: `pytest` suite covers the API via `TestClient` / `pytest-anyio`: upload flow, size-limit 413, explain happy-path, explain 404 on unknown `variant_id`, health metadata shape.
- [x] **TEST-04**: `pytest` suite covers the `BaseAnnotator` / `DefaultAnnotator` contract and the new annotator registry (`register` decorator, `get_annotator` lookup, duplicate-name rejection).
- [x] **TEST-05**: `vitest` suite covers `cn` util, `DensityMap` click-to-filter event wiring, and `FindingCard` render + explain-button disabled state.
- [x] **TEST-06**: A `make test` (or equivalent `npm run test:all`) single command runs both suites and exits non-zero on any failure.

## v2 Requirements

Deferred to v1.1+. Tracked but not in this rebuild's roadmap.

### AI Explanation Expansion

- **V2-AI-01**: Persist explanations per `variant_id` so users can revisit / copy without re-calling the LLM.
- **V2-AI-02**: Stream explanation tokens via SSE for live-typing UX (reuses the Phase 4 broadcaster).
- **V2-AI-03**: In-UI Ollama model picker (list `api/tags` result, persist selection to localStorage).

### Query UX

- **V2-Q-01**: Gene-symbol free-text search with graceful fallback (chrom:pos) when the VCF's INFO lacks a `GENE` annotation.
- **V2-Q-02**: CSV export of filtered variant list with research-only header row.
- **V2-Q-03**: Side-by-side comparison of two uploads.

### Annotators

- **V2-ANN-01**: Bundled ClinVar annotator (offline reference dataset, plugs into the Phase 5 registry).
- **V2-ANN-02**: Bundled dbSNP annotator.

### Operational

- **V2-OPS-01**: "Delete all data" destructive action with confirmation + optional DB export first.
- **V2-OPS-02**: First-launch research-only modal that user must acknowledge.

## Out of Scope

| Feature | Reason |
|---------|--------|
| `pysam` / `vcfpy` adoption | `pysam` has no cp314 wheel (issue #1364); `vcfpy` transitively depends on `pysam`. Violates the "no compiler toolchain" install invariant. Hand-rolled parser is hardened instead. |
| BCF (binary VCF) ingest | Explicitly excluded by `genown_initial_scope.md`. `pysam` is the only reasonable path, and it's ruled out. |
| ClinVar / dbSNP / SNPedia live annotation | Conflicts with the loopback-only network constraint. Bundled offline datasets deferred to v2. |
| Any auth, multi-user, or tenant model | Conflicts with local-only safety constraint. |
| Clinical / diagnostic claims, polygenic risk scores, pathogenicity adjudication | Hard-blocked by the research/education-only safety constraint. |
| Cloud LLM fallback (OpenAI / Anthropic / etc.) | Conflicts with loopback-only network constraint. Local Ollama is the only explanation path. |
| Shareable / exportable "report" PDFs | "Share with your doctor" framing conflicts with the research-only safety posture. |
| Multi-turn LLM chat over a variant | Every extra turn is an additional prompt-injection surface. Single-shot explain is the safety envelope. |
| Realistic / anatomical chromosome rendering | `genown_initial_scope.md` §3C mandates the DNA map be symbolic and non-literal. |
| Remote telemetry, Sentry, analytics | Conflicts with no-egress rule and genomic-data privacy posture (30–80 SNPs are uniquely identifying). |
| Docker / bundled installer / cloud deploy | Delivery target is single-command `python main.py` on the user's own machine. |
| Persisted LLM explanations in v1 | Keeps the "Explanation layer never writes" architectural invariant intact. Revisited in V2-AI-01. |
| Gene-symbol search in v1 | Fallback semantics when VCF lacks `INFO/GENE` need product-scope discussion. Revisited in V2-Q-01. |
| Pydantic response models + OpenAPI→TS codegen | 30-file refactor protecting against drift the single-user UI already surfaces. Revisited if drift becomes painful. |
| Playwright / browser-mode Vitest / MSW | Overkill for a single-user local tool. Unit + `TestClient` integration is the right floor. |
| External worker queue (Celery / ARQ / RQ) | Breaks single-process `python main.py` delivery. `anyio.TaskGroup` is sufficient at this scale. |

## Traceability

Populated 2026-04-23 by `gsd-roadmapper`. Phases defined in `.planning/ROADMAP.md`.

| Requirement | Phase | Status |
|-------------|-------|--------|
| INGEST-01 | Phase 2 — Background-Job Primitive | Complete |
| INGEST-02 | Phase 1 — Truth-Layer Correctness | Complete |
| INGEST-03 | Phase 2 — Background-Job Primitive | Complete |
| INGEST-04 | Phase 1 — Truth-Layer Correctness | Complete (Plan 01-03, 2026-04-23) |
| INGEST-05 | Phase 1 — Truth-Layer Correctness | Complete (Plan 01-03, 2026-04-23) |
| INGEST-06 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-01, 2026-04-29) |
| INGEST-07 | Phase 6 — Scope-Parity Closure | Complete (Phase 5.1 + Plan 06-01, 2026-04-29) |
| INGEST-08 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-01, 2026-04-29) |
| INGEST-09 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-01, 2026-04-29) |
| INGEST-10 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-01, 2026-04-29) |
| INGEST-11 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-01, 2026-04-29) |
| INGEST-12 | Phase 2 — Background-Job Primitive | Complete |
| QUERY-01 | Phase 1 — Truth-Layer Correctness | Complete |
| QUERY-02 | Phase 1 — Truth-Layer Correctness | Complete |
| QUERY-03 | Phase 1 — Truth-Layer Correctness | Complete |
| QUERY-04 | Phase 4 — Real-Time UX | Complete (Plan 04-02, 2026-04-24) |
| QUERY-05 | Phase 4 — Real-Time UX | Complete (Plan 04-02, 2026-04-24) |
| AI-01 | Phase 3 — Explanation-Layer Hardening | Complete (Plan 03-01, 2026-04-24) |
| AI-02 | Phase 3 — Explanation-Layer Hardening | Complete (Plan 03-01, 2026-04-24) |
| AI-03 | Phase 3 — Explanation-Layer Hardening | Complete (Plan 03-01, 2026-04-24) |
| AI-04 | Phase 3 — Explanation-Layer Hardening | Complete (Plan 03-01, 2026-04-24) |
| AI-05 | Phase 3 — Explanation-Layer Hardening | Complete (Plan 03-01, 2026-04-24) |
| AI-06 | Phase 3 — Explanation-Layer Hardening | Complete (Plan 03-02, 2026-04-24) |
| AI-07 | Phase 3 — Explanation-Layer Hardening | Complete (Plan 03-02, 2026-04-24) |
| AI-08 | Phase 3 — Explanation-Layer Hardening | Complete (Plan 03-01, 2026-04-24) |
| AI-09 | Phase 3 — Explanation-Layer Hardening | Complete (Plan 03-01, 2026-04-24) |
| UI-01 | Phase 4 — Real-Time UX | Complete (Plan 04-03, 2026-04-24) |
| UI-02 | Phase 4 — Real-Time UX | Complete (Plan 04-02, 2026-04-24) |
| UI-03 | Phase 4 — Real-Time UX | Complete (Plan 04-02, 2026-04-24) |
| UI-04 | Phase 4 — Real-Time UX | Complete (Plan 04-03, 2026-04-24) |
| UI-05 | Phase 4 — Real-Time UX | Complete (Plan 04-01, 2026-04-24) |
| UI-06 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-02, 2026-04-29) |
| UI-07 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-02, 2026-04-29) |
| UI-08 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-02, 2026-04-29) |
| UI-09 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-02, 2026-04-29) |
| UI-10 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-02, 2026-04-29) |
| PLAT-01 | Phase 1 — Truth-Layer Correctness | Complete |
| PLAT-02 | Phase 1 — Truth-Layer Correctness | Complete |
| PLAT-03 | Phase 2 — Background-Job Primitive | Complete |
| PLAT-04 | Phase 2 — Background-Job Primitive | Complete |
| PLAT-05 | Phase 5.1 — ESCALATE-5.1 Bug Closure | Complete (Phase 5.1) |
| PLAT-06 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-03, 2026-04-29) |
| PLAT-07 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-03, 2026-04-29) |
| PLAT-08 | Phase 4 — Real-Time UX | Complete (Plan 04-03, 2026-04-24) |
| PLAT-09 | Phase 4 — Real-Time UX | Complete (Plan 04-03, 2026-04-24) |
| PLAT-10 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-03, 2026-04-29) |
| SAFE-01 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-03, 2026-04-29) |
| SAFE-02 | Phase 3 — Explanation-Layer Hardening | Complete (Plan 03-01, 2026-04-24) |
| SAFE-03 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-03, 2026-04-29) |
| DELV-01 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-03, 2026-04-29) |
| DELV-02 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-03, 2026-04-29) |
| DELV-03 | Phase 5 — Annotator Registry + Tests | Complete (Plan 05-01, 2026-04-24) |
| DELV-04 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-03, 2026-04-29) |
| DELV-05 | Phase 6 — Scope-Parity Closure | Complete (Plan 06-03, 2026-04-29) |
| TEST-01 | Phase 5 — Annotator Registry + Tests | Complete (Plan 05-03, 2026-04-24) |
| TEST-02 | Phase 5 — Annotator Registry + Tests | Complete (Plan 05-03, 2026-04-24) |
| TEST-03 | Phase 5 — Annotator Registry + Tests | Complete (Plan 05-03, 2026-04-24) |
| TEST-04 | Phase 5 — Annotator Registry + Tests | Complete (Plan 05-02, 2026-04-24) |
| TEST-05 | Phase 5 — Annotator Registry + Tests | Complete (Plan 05-04, 2026-04-24) |
| TEST-06 | Phase 5 — Annotator Registry + Tests | Complete (Plan 05-01, 2026-04-24) |

**Coverage:**
- v1 requirements: 60 total (12 INGEST, 5 QUERY, 9 AI, 10 UI, 10 PLAT, 3 SAFE, 5 DELV, 6 TEST). *(Note: the earlier "52" total in this file was an arithmetic error; actual catalog holds 60 distinct REQ-IDs and `gsd-roadmapper` mapped every one.)*
- Mapped to phases: **60 / Unmapped: 0 ✓**

**Distribution by phase:**

| Phase | Count | Requirements |
|-------|-------|--------------|
| Phase 1 — Truth-Layer Correctness | 8 | INGEST-02, INGEST-04, INGEST-05, QUERY-01, QUERY-02, QUERY-03, PLAT-01, PLAT-02 |
| Phase 2 — Background-Job Primitive | 5 | INGEST-01, INGEST-03, INGEST-12, PLAT-03, PLAT-04 |
| Phase 3 — Explanation-Layer Hardening | 10 | AI-01, AI-02, AI-03, AI-04, AI-05, AI-06, AI-07, AI-08, AI-09, SAFE-02 |
| Phase 4 — Real-Time UX | 9 | QUERY-04, QUERY-05, UI-01, UI-02, UI-03, UI-04, UI-05, PLAT-08, PLAT-09 |
| Phase 5 — Annotator Registry + Tests | 7 | DELV-03, TEST-01, TEST-02, TEST-03, TEST-04, TEST-05, TEST-06 |
| Phase 6 — Scope-Parity Closure | 20 | INGEST-06, INGEST-07, INGEST-08, INGEST-09, INGEST-10, INGEST-11, UI-06, UI-07, UI-08, UI-09, UI-10, PLAT-06, PLAT-07, PLAT-10, SAFE-01, SAFE-03, DELV-01, DELV-02, DELV-04, DELV-05 |
| **Total** | **60** | |

---
*Requirements defined: 2026-04-23*
*Last updated: 2026-05-05 — All 60 v1 REQs marked Complete after `/gsd-audit-milestone v1.0` confirmed satisfied/partial-by-design with no unsatisfied items. Two REQs (UI-09, UI-10) ship as components+tests with live consumer wiring deferred per user-accepted UAT (06-HUMAN-UAT.md Tests 3 & 4); both are otherwise satisfied.*
