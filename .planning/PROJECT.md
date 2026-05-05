# HelixArchive

## Current State

**Shipped:** v1.0 — Brownfield Fidelity Rebuild (2026-05-05)

The v1.0 milestone closed every gap between `genown_initial_scope.md` and the as-built code: a hardened Truth Layer (indexed variant lookup, transactional ingest with rollback, schema versioning), a lifespan-owned anyio Job Manager replacing FastAPI BackgroundTasks, an injection-hardened Explanation Layer (whitelisted+delimited LLM payload, forbidden-verb scan, refusal fallback), real-time UX (SSE progress, materialized density cache, AbortController polling), a pluggable annotator registry, and a comprehensive test suite (120 pytest + 29 vitest, all green). 60/60 v1 requirements satisfied (58 fully + 2 partial-by-design via accepted UAT deferral). Single-process `python main.py` startup verified end-to-end. See [MILESTONES.md](./MILESTONES.md) and [milestones/v1.0-ROADMAP.md](./milestones/v1.0-ROADMAP.md) for full v1.0 detail.

## Next Milestone Goals

Kick off the next milestone with `/gsd-new-milestone`. Likely v1.1 candidates:

- **Live UI consumer wiring (UI-09, UI-10)** — wire `useSampleNameMasking()` into `FindingCards.tsx` and surface `<Toast>` from `useUploadProgress.onerror` + `App.refresh()` rejected fetches. Components + tests already ship.
- **V2-AI-01:** persist explanations per `variant_id` so users can revisit/copy without re-calling Ollama.
- **V2-Q-01:** gene-symbol free-text search with `INFO/GENE` fallback semantics.
- **V2-OPS-01:** "Delete all data" destructive action with optional DB export.
- Optional paperwork closure: retroactive `VALIDATION.md` for Phases 1, 2, 4.
- Phase 5 REVIEW.md non-blocking items (test-mock paths, devDep classification, a11y nits).

The v2 backlog (V2-AI-01..03, V2-Q-01..03, V2-ANN-01..02, V2-OPS-01..02) is preserved at the bottom of this document and in [milestones/v1.0-REQUIREMENTS.md](./milestones/v1.0-REQUIREMENTS.md) §v2 Requirements.

---

## What This Is

HelixArchive is a local-first, privacy-preserving VCF (Variant Call Format) research dashboard for hobbyists and self-researchers. It parses genomic variant files deterministically into DuckDB, then optionally generates research-only explanations via a local Ollama LLM — all inside a single FastAPI process that also serves the built React frontend. Nothing leaves the machine except calls to `localhost:11434`.

## Core Value

**Deterministic, high-fidelity VCF parsing and reporting first; LLM explanation is additive and never authoritative.** If the AI layer fails, the truth layer (ingest, query, visualization, diagnostics) must still work end-to-end.

Validated through v1.0 — the truth layer remained correct and useful even when the Ollama runner crashed at model load (06-HUMAN-UAT.md Test 2). Backend returned a clean 503; the rest of the app worked.

## Requirements

### Validated

<!-- v1.0 closed every fidelity-rebuild requirement. Pre-existing scaffolding kept. -->

**v1.0 — Brownfield Fidelity Rebuild (2026-05-05):**

- ✓ Indexed `get_variant` lookup; deterministically ordered, clamped `query_variants` pagination — v1.0 (Phase 1)
- ✓ Transactional ingest: single long-lived DuckDB connection, `BEGIN`/`COMMIT`/`ROLLBACK`, idempotent `DELETE WHERE upload_id` — v1.0 (Phase 1)
- ✓ 2 GB upload cap with HTTP 413 + `.vcf.gz` hint — v1.0 (Phase 1)
- ✓ Dual-track schema versioning: `schema_meta` table, refuse-to-start on DuckDB MAJOR.MINOR mismatch — v1.0 (Phase 1)
- ✓ Lifespan-owned `anyio.create_task_group()` Job Manager replaces FastAPI `BackgroundTasks` — v1.0 (Phase 2)
- ✓ Startup `reconcile_orphaned_uploads` + `verify_completed_uploads → corrupted` reconciliation — v1.0 (Phase 2)
- ✓ Raw upload deleted on `completed`; TTL sweep for `failed` — v1.0 (Phase 2)
- ✓ Whitelisted+delimited LLM payload, RULE 1 system prompt with FIRST/LAST clarification, forbidden-verb scan, refusal-detection fallback — v1.0 (Phase 3)
- ✓ Correct LiteLLM Ollama integration: `ollama_chat/{model}` prefix + `api_base` + `timeout=60` — v1.0 (Phase 3)
- ✓ `app/core/ai.py` cannot import from `app/core/database.py` (architectural invariant test) — v1.0 (Phase 3)
- ✓ SSE progress endpoint with `BlockingPortal` bridge from sync ingest threads — v1.0 (Phase 4)
- ✓ Materialized `density_summary` table populated atomically inside ingest transaction; `upload_id`-scoped — v1.0 (Phase 4)
- ✓ AbortController + `Promise.allSettled` polling hardening — v1.0 (Phase 4)
- ✓ CORS middleware removed; `Cache-Control: no-store` on `/api/*` and `index.html`, immutable on hashed assets — v1.0 (Phase 4)
- ✓ Click-to-filter symbolic DNA map — v1.0 (Phase 4)
- ✓ Pluggable annotator registry (`@register("name")` decorator + `get_annotator` lookup + duplicate-name rejection) — v1.0 (Phase 5)
- ✓ Backend pytest + frontend vitest test suites; `make test` runs both (120 + 29 cases, all green) — v1.0 (Phase 5)
- ✓ Multi-sample FORMAT capture, QUAL nan/inf coercion, 6-field `/api/health` — v1.0 (Phase 5.1)
- ✓ Symbolic ALT classification, INFO header-driven typed coercion, flag-only INFO, `.vcf.gz` truncation sentinel, 8-key parser counter — v1.0 (Phase 6)
- ✓ Persistent disclaimer + Prometheus watermark fixed-position overlays — v1.0 (Phase 6)
- ✓ Sample-name masking hook (sessionStorage-backed, Safari-private-mode-safe) — v1.0 (Phase 6, hook ships; live consumer wiring deferred)
- ✓ In-house `<Toast>` primitive — v1.0 (Phase 6, component ships; live consumer wiring deferred)
- ✓ Diagnostics tab extension: Build Metadata strip + Parser Counters per-upload table — v1.0 (Phase 6)
- ✓ `app/core/paths.py` unified `_safe_relative`; no-print backend lint; egress + telemetry banlist invariants; `EADDRINUSE` friendly fail — v1.0 (Phase 6)
- ✓ requirements.txt pin discipline (no `pysam`/`vcfpy`/`class-variance-authority`); requirements-dev.txt for pytest/ruff — v1.0 (Phase 6)
- ✓ `scripts/verify-clean-install.sh` clean-checkout install→build→start verification (with 15s `/api/health` poll-loop) — v1.0 (Phase 6)
- ✓ README §Run-book — end-to-end UAT walkthrough — v1.0 (Phase 6)

**Pre-v1.0 scaffolding (preserved as-is in the rebuild):**

- ✓ Single-process FastAPI entry (`python main.py`) binding 127.0.0.1:3003
- ✓ FastAPI serves the built React SPA at the same origin
- ✓ Pluggable annotator interface (`BaseAnnotator` + `DefaultAnnotator`)
- ✓ Variant query API with high-impact filter and pagination
- ✓ Loopback-only binding; no outbound calls except to local Ollama

### Active

The active requirements list resets at each milestone close. Next-milestone goals are listed under [Next Milestone Goals](#next-milestone-goals) above; `/gsd-new-milestone` will translate them into a concrete v1.1 requirements set.

### Out of Scope

- **`pysam` / `vcfpy` adoption** — `pysam` has no cp314 wheel; `vcfpy` transitively depends on `pysam`. Violates the "no compiler toolchain" install invariant. Hand-rolled hardened parser is the v1.0 outcome.
- **BCF (binary VCF) ingest** — explicitly excluded by `genown_initial_scope.md`. `pysam` is the only reasonable path and it's ruled out.
- **ClinVar / dbSNP / SNPedia live annotation** — conflicts with the loopback-only network constraint. Bundled offline datasets deferred to v2 (V2-ANN-01/02).
- **Any auth, multi-user, or tenant model** — conflicts with local-only safety constraint.
- **Clinical / diagnostic claims, polygenic risk scores, pathogenicity adjudication** — hard-blocked by the research/education-only safety constraint.
- **Cloud LLM fallback** — conflicts with loopback-only constraint. Local Ollama is the only explanation path.
- **Real / anatomical chromosome rendering** — scope mandates the DNA map be symbolic and non-literal.
- **Docker packaging or installer bundles** — single-command `python main.py` is the delivery target.
- **External egress of any kind other than `localhost:11434`** — hard constraint from safety model.
- **Telemetry, Sentry, analytics, remote error reporting** — genomic data is re-identifying (30–80 SNPs are uniquely identifying); 12-entry banlist test enforces.

## Context

- **v1.0 shipped 2026-05-05** as a brownfield fidelity rebuild. The architectural scaffolding (Truth Layer vs. Explanation Layer, DuckDB DAL, single-process FastAPI + SPA mount, BaseAnnotator ABC) was scope-aligned at rebuild start; the milestone delivered correctness, safety, and scope-parity closure on top.
- **Codebase size** (post-v1.0): 3,922 LOC backend Python, 1,359 LOC frontend TS/TSX, 1,668 LOC tests across 120 pytest + 29 vitest cases (all green).
- A full codebase map exists at `.planning/codebase/` (STACK, ARCHITECTURE, STRUCTURE, CONVENTIONS, INTEGRATIONS, TESTING, CONCERNS) from 2026-04-23 — predates v1.0 implementation; refresh recommended early in v1.1.
- Target audience remains hobbyists; every dependency choice still must survive "clean checkout, `pip install -r requirements.txt`, done" without a compiler toolchain.
- **Known v1.0 close debt** (paperwork only — see `MILESTONES.md` and `milestones/v1.0-MILESTONE-AUDIT.md`):
  - UI-09 / UI-10 components ship with passing unit tests but are not yet imported by any production component (intentional v1 deferral, accepted in `06-HUMAN-UAT.md`).
  - Phases 01, 02, 04 have no `VALIDATION.md` (predate the Nyquist convention).
  - Phase 5 REVIEW.md non-blocking items: cosmetic test-mock paths, `@vitejs/plugin-react`/`vite` mis-classified under `dependencies`, minor a11y nits.

## Constraints

- **Tech stack** — FastAPI (Python 3.10+; .venv runs 3.14.3), DuckDB, LiteLLM, Ollama (localhost:11434), React 18 + Vite 5 + TypeScript 5.3 + Tailwind 3.4 + shadcn/ui primitives + lucide-react.
- **Pinned versions** (post-v1.0): `fastapi>=0.115,<1.0`, `uvicorn[standard]>=0.30,<1.0`, `duckdb>=1.4,<2`, `litellm>=1.80,<2`, `httpx>=0.27,<1.0`, `python-multipart>=0.0.9`, `sse-starlette>=2,<4`. **Not installed:** `pysam`, `vcfpy`.
- **Dev tooling:** `pytest>=8,<9`, `pytest-anyio`, `ruff>=0.5` in `requirements-dev.txt` only (never mixed into runtime).
- **Delivery** — single-command startup: `python main.py`. FastAPI serves `app/web/dist` as static files at `/`.
- **Network** — loopback only. No outbound HTTP except to `http://localhost:11434` (Ollama). Enforced by anchored-regex lint test.
- **Safety** — persistent "For Research and Educational Use Only. Not for Clinical or Diagnostic Use." disclaimer overlay; LLM system prompts forbid medical diagnosis and demand evidence-based summaries.
- **Installability** — pure-pip install must succeed without compiler toolchain.
- **Branding** — Prometheus watermark in the bottom-right of every view (global Prometheus rule).
- **File layout** — `main.py` at the root; `app/api/`, `app/core/`, `app/web/`, `app/data/` per scope §4.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Layered monolith with a hard boundary between Truth Layer (VCF/DuckDB) and Explanation Layer (LiteLLM/Ollama) | Scope-mandated separation. Keeps deterministic correctness independent of the LLM. | ✓ Good — preserved as-is through v1.0; AI-08 architectural invariant test enforces |
| DuckDB (embedded analytical) over SQLite | High-speed aggregate queries over millions of variant rows. | ✓ Good — materialized `density_summary` makes 3s polling viable |
| Hand-rolled VCF parser instead of `pysam` / `vcfpy` | Keep `pip install` friction low for hobbyist audience (no C-extension builds). | ✓ **Decided — hardened hand-rolled parser** (v1.0 outcome). `pysam` cp314 wheel absent; `vcfpy` transitively requires `pysam`. Out of Scope confirmed. |
| 3-second polling for read-aggregates + SSE for live ingest | Simple, stateless polling for steady-state queries; SSE only where in-flight progress matters. | ✓ Good — v1.0 SSE pipeline + density materialization closed the latency/re-aggregation concern |
| Plain `dict[str, Any]` responses instead of pydantic models | Fast iteration; hand-maintained TS contracts on the client compensate. | ✓ Good — no drift pain through 60-REQ delivery; revisit if v1.1 surface area grows |
| Brownfield fidelity rebuild (vs. ground-up rewrite) | Architectural scaffolding is already scope-aligned; most gaps are correctness + safety, not structure. | ✓ Validated — v1.0 close confirmed every concern was addressable on top of existing scaffolding |
| `temperature=0.2` is a reproducibility knob, not a safety knob | Prompt engineering does the safety work; documented in CONVENTIONS.md and inline in `ai.py`. | ✓ Good — RULE 1-4 system prompt + forbidden-verb scan + refusal detection close the safety surface |
| `<variant>...</variant>` delimiter + JSON payload + 9-field whitelist + 500-char cap | Defense-in-depth against prompt injection. RULE 1 explicit FIRST/LAST clarification mitigates delimiter smuggling. | ✓ Good — Phase 3 hardening shipped; no injection escape known |
| DuckDB migration policy: refuse-to-start on MAJOR.MINOR mismatch | Auto-rename loses data silently. MAJOR.MINOR-only compare keeps patch bumps compatible. | ✓ Good — single documented `print()` exception in `main.py` for refuse-to-start visibility |
| Persisted explanations deferred to V2-AI-01 | Preserves "Explanation layer never writes" architectural invariant. | — Pending (V2-AI-01) — revisit in v1.1 if value compels |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state
5. Move all shipped Active requirements to Validated with version stamp
6. Empty Active; let `/gsd-new-milestone` repopulate from next-milestone goals

---
*Last updated: 2026-05-05 after v1.0 milestone close*
