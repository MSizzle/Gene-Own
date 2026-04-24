# HelixArchive — Claude Code guide

<!-- GSD:project-start source:.planning/PROJECT.md -->
## Project

HelixArchive is a local-first, privacy-preserving VCF (Variant Call Format) research dashboard for hobbyists and self-researchers. Single FastAPI process serves the built React SPA and processes VCF files deterministically into DuckDB; optional explanations come from a local Ollama LLM via LiteLLM. Nothing leaves the machine except calls to `localhost:11434`.

**Core value:** Deterministic, high-fidelity VCF parsing and reporting first; LLM explanation is additive and never authoritative.

**Current milestone:** Brownfield fidelity rebuild. See `.planning/PROJECT.md` for full context, `.planning/REQUIREMENTS.md` for v1 requirements, `.planning/ROADMAP.md` for phase structure.
<!-- GSD:project-end -->

<!-- GSD:stack-start source:.planning/codebase/STACK.md -->
## Technology Stack

- **Backend:** Python 3.10+ (.venv runs 3.14.3), FastAPI, Uvicorn, DuckDB, LiteLLM → local Ollama, httpx
- **Frontend:** React 18, Vite 5, TypeScript 5.3, Tailwind 3.4, shadcn/ui primitives, lucide-react
- **Delivery:** Single process. `python main.py` serves `/api/*` + mounts built SPA at `/` on `127.0.0.1:3003`.
- **Local AI:** Ollama on `localhost:11434` (default model `llama3`). No cloud LLM fallback ever.
- **Pinned versions** (per `.planning/research/STACK.md`): `fastapi>=0.115,<1.0`, `duckdb>=1.4,<2`, `litellm>=1.80,<2`, `httpx>=0.27,<1.0`.
- **Not installed and NOT going in:** `pysam`, `vcfpy` — no cp314 wheels; violates the "clean pip install without compiler" constraint. Hand-rolled VCF parser is the strategy.
- **Dev tooling (new):** `pytest>=8,<9`, `pytest-anyio`, `vitest`, `@testing-library/react`, `jsdom`.
<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:.planning/codebase/CONVENTIONS.md -->
## Conventions

- **Truth Layer vs. Explanation Layer are a hard boundary.** `app/core/ai.py` MUST NOT import from `app/core/database.py`. Explanation inputs arrive through the API handler only.
- **No egress.** Only `app/core/ai.py` may import `httpx` / `requests` / `urllib.request`, and only for `http://localhost:11434`. An architectural test enforces this.
- **No telemetry, analytics, Sentry, or remote error reporting.** Ever. Genomic data is re-identifying (30–80 SNPs are enough).
- **Safety copy is non-negotiable.** Persistent footer: "For Research and Educational Use Only. Not for Clinical or Diagnostic Use." LLM system prompt forbids diagnostic / prescriptive language.
- **Temperature is a reproducibility knob, not a safety knob.** Prompt engineering does the safety work.
- **No `pydantic` response models in v1** — plain `dict[str, Any]` returns, TS types hand-maintained in `app/web/src/types/api.ts`.
- **DuckDB transactions:** ingest of one file runs inside a single long-lived connection wrapped in explicit `BEGIN` / `COMMIT`. Idempotent re-ingest via `DELETE WHERE upload_id = ?`.
- **Background work:** lifespan-owned `anyio.create_task_group()` Job Manager (`app/core/jobs.py`) — NOT FastAPI `BackgroundTasks`.
- **Progress streaming:** SSE on `/api/uploads/<id>/events`. Read-aggregates (`/api/variants`, `/api/density`, `/api/diagnostics`) stay on 3s polling with `AbortController`.
- **Logging:** `logger = logging.getLogger(__name__)` per module. No `print`. Rewrite absolute paths via `Path.relative_to(DATA_DIR)` before logging.
- **Prometheus watermark** required in bottom-right of every view (global Prometheus rule).
- **Comments:** avoid decorative docstrings. See `.planning/codebase/CONVENTIONS.md` for the full style guide from the existing code.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:.planning/codebase/ARCHITECTURE.md -->
## Architecture

Layered monolith, single process, local-only.

```
Browser (React SPA)  ──fetch──►  FastAPI (/api/*)
                                    │
                 ┌──────────────────┼──────────────────┐
                 ▼                  ▼                  ▼
          Truth Layer         Job Manager        Explanation Layer
          vcf_parser.py       jobs.py            ai.py
          annotators.py       (anyio.TaskGroup)  (LiteLLM → Ollama)
          database.py (DAL)   (SSE broadcaster)
                 │
                 ▼
          DuckDB file
          app/data/helixarchive.duckdb
          app/data/uploads/ (raw ingest buffers, deleted on completed)
```

Full map: `.planning/codebase/ARCHITECTURE.md`. Structural verdicts for this rebuild: `.planning/research/ARCHITECTURE.md`.

**Key invariants:**
- `/api/*` is registered before the SPA static mount — protect with a test when touching `main.py`.
- Raw upload files live in `app/data/uploads/`; canonical data lives in `app/data/helixarchive.duckdb`. Separate lifecycles.
- Pluggable annotators go through the `ANNOTATORS` registry + `@register("name")` decorator (Phase 5). NOT setuptools entry points.
<!-- GSD:architecture-end -->

<!-- GSD:workflow-start -->
## GSD Workflow

Active planning directory: `.planning/`. Mode: YOLO. Granularity: coarse. Research / plan-check / verifier all enabled. Model profile: balanced.

**Key files (read before touching code):**
- `.planning/PROJECT.md` — project context, core value, constraints
- `.planning/REQUIREMENTS.md` — 60 v1 REQ-IDs (INGEST / QUERY / AI / UI / PLAT / SAFE / DELV / TEST) with traceability
- `.planning/ROADMAP.md` — 6-phase structure, non-negotiable ordering
- `.planning/research/SUMMARY.md` — research synthesis with prescriptive verdicts
- `.planning/codebase/CONCERNS.md` — severity catalog driving P1 work

**Phase ordering is non-negotiable** (truth-first, explanation-second, polish-last):
1. Truth-Layer Correctness
2. Background-Job Primitive
3. Explanation-Layer Hardening
4. Real-Time UX (SSE + Density Cache)
5. Annotator Registry + Tests
6. Scope-Parity Closure

**Next step:** `/gsd-plan-phase 1` (remember to resolve the DuckDB migration-policy research flag during planning).

**Unresolved research flags:**
- Phase 1 — DuckDB migration policy (refuse-with-export vs. auto-rename-`.bak-<ts>`). Open.
- Phase 3 — explanation persistence. Resolved: deferred to V2-AI-01.
- Phase 6 — gene-symbol search. Resolved: deferred to V2-Q-01.
<!-- GSD:workflow-end -->
