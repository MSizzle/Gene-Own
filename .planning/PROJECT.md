# HelixArchive

## What This Is

HelixArchive is a local-first, privacy-preserving VCF (Variant Call Format) research dashboard for hobbyists and self-researchers. It parses genomic variant files deterministically into DuckDB, then optionally generates research-only explanations via a local Ollama LLM — all inside a single FastAPI process that also serves the built React frontend. Nothing leaves the machine except calls to `localhost:11434`.

## Core Value

**Deterministic, high-fidelity VCF parsing and reporting first; LLM explanation is additive and never authoritative.** If the AI layer fails, the truth layer (ingest, query, visualization, diagnostics) must still work end-to-end.

## Requirements

### Validated

<!-- Brownfield: inferred from existing code and confirmed working. See .planning/codebase/ARCHITECTURE.md. -->

- ✓ Single-process FastAPI entry (`python main.py`) binding 127.0.0.1:3003 — existing
- ✓ FastAPI serves the built React SPA at the same origin — existing
- ✓ Streaming VCF / `.vcf.gz` ingest into DuckDB as a FastAPI `BackgroundTask` — existing
- ✓ Pluggable annotator interface (`BaseAnnotator` + `DefaultAnnotator`) — existing
- ✓ Variant query API with high-impact filter and pagination — existing
- ✓ LiteLLM → local Ollama integration with research-only system prompt (default `llama3`) — existing
- ✓ Ollama connection probe at `GET /api/tags` with 2.5s timeout — existing
- ✓ Symbolic (non-literal) DNA density map in the React UI — existing
- ✓ Diagnostics tab surfacing Ollama status, upload progress, DuckDB stats — existing
- ✓ Persistent "Research and Educational Use Only" disclaimer footer — existing
- ✓ Loopback-only binding; no outbound calls except to local Ollama — existing

### Active

<!-- Fidelity rebuild: close gaps between scope doc and as-built code; harden known issues. -->

- [ ] Formal fidelity audit of as-built code vs. `genown_initial_scope.md` (produce gap list)
- [ ] Decision + implementation for VCF parser strategy: `pysam`/`vcfpy` vs. hardened hand-rolled parser (scope asks for `pysam`/`vcfpy`; current code hand-rolls)
- [ ] Broader VCF record support (symbolic ALTs, multi-sample columns) OR explicit documented subset in the upload UI
- [ ] Fix `/api/variants/<id>/explain` — replace O(500) in-memory scan with indexed `SELECT … WHERE variant_id = ?` lookup
- [ ] Transactional ingest with rollback: on parse failure, remove partial rows (or wrap the whole file in one transaction)
- [ ] Upload size limit with an explicit 413 response and `.vcf.gz` hint
- [ ] Harden LLM prompting against injection: JSON-serialized payload, fixed `<variant>…</variant>` delimiters, system-prompt instruction to treat the delimited content as data
- [ ] Prometheus branding watermark in the bottom-right of the React UI (global Prometheus standard)
- [ ] Schema versioning with explicit mismatch behavior (either ALTER path or clear "move DB aside" error)
- [ ] On startup, reconcile stale `queued` / `processing` uploads to `failed` with a human-readable `next_steps`
- [ ] UI polling hardening: `AbortController` on each refresh, skip state replacement on fetch error
- [ ] Cache/materialize `variant_density` so `/api/density` polling does not re-aggregate every 3s
- [ ] Uploads directory cleanup after `completed` / `failed` (authoritative copy lives in DuckDB)
- [ ] Minimal test suite covering VCF parser edge cases, annotator logic, DuckDB DAL, and the hardened explain endpoint
- [ ] Verified end-to-end run-book: clean checkout → install → `python main.py` → ingest `examples/sample.vcf` → view density map → explain a variant → diagnostics tab

### Out of Scope

- **ClinVar / SNPedia live annotation** — future work; architecture already supports it via `BaseAnnotator`, but it requires either an external API (breaks no-egress rule) or a bundled reference dataset (not in v1 scope).
- **Any cloud / multi-user / auth** — scope mandates local-only. Conflicts with core safety constraint.
- **Clinical or diagnostic claims** — explicit safety constraint in the scope. LLM prompts and UI copy must stay research/educational.
- **BCF (binary VCF)** — out of scope per original spec; user can `.vcf.gz`-convert upstream.
- **Real / anatomical chromosome rendering** — scope mandates the DNA map be symbolic and non-literal.
- **Docker packaging or installer bundles** — single-command `python main.py` is the delivery target for v1.
- **External egress of any kind other than `localhost:11434`** — hard constraint from safety model.

## Context

- **Brownfield**: the codebase was previously generated via Codex and Monty is uncertain of its fidelity to `genown_initial_scope.md`. This milestone is a fidelity rebuild, not a greenfield build.
- A full codebase map already exists at `.planning/codebase/` (STACK, ARCHITECTURE, STRUCTURE, CONVENTIONS, INTEGRATIONS, TESTING, CONCERNS) from 2026-04-23. `CONCERNS.md` catalogs four High-severity and eight Medium-severity issues that seed most of the Active requirements above.
- The architectural scaffolding (Truth Layer vs. Explanation Layer, DuckDB DAL, background ingest, SPA mount) is in place and scope-aligned. The work is mostly **correctness, safety, and scope-parity closure** — not re-architecting.
- No automated tests exist today (`TESTING.md` notes zero test runner installed). Adding a minimal safety net is part of the milestone.
- Target audience is hobbyists; every dependency choice must survive "clean checkout, `pip install -r requirements.txt`, done" on a hobbyist machine (no C-compiler expectation).

## Constraints

- **Tech stack** — FastAPI (Python 3.10+), DuckDB, LiteLLM, Ollama (localhost:11434), React + Vite + TypeScript + Tailwind + shadcn/ui — all mandated by `genown_initial_scope.md` §2.
- **Delivery** — single-command startup: `python main.py`. FastAPI must serve `app/web/dist` as static files at `/`.
- **Network** — loopback only. No outbound HTTP except to `http://localhost:11434` (Ollama).
- **Safety** — persistent "For Research and Educational Use Only. Not for Clinical or Diagnostic Use." disclaimer in the UI; LLM system prompts must forbid medical diagnosis and demand evidence-based summaries.
- **Installability** — pure-pip install must succeed without compiler toolchain; this is the live tension behind the `pysam`/`vcfpy` decision.
- **Branding** — every web UI deployed under Prometheus must carry a subtle "Prometheus" watermark in the bottom-right (global rule from `~/.claude/CLAUDE.md`).
- **File layout** — `main.py` at the root; `app/api/`, `app/core/`, `app/web/`, `app/data/` per scope §4.

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Layered monolith with a hard boundary between Truth Layer (VCF/DuckDB) and Explanation Layer (LiteLLM/Ollama) | Scope-mandated separation. Keeps deterministic correctness independent of the LLM. | ✓ Good — preserved as-is in the rebuild |
| DuckDB (embedded analytical) over SQLite | High-speed aggregate queries over millions of variant rows. | ✓ Good |
| Hand-rolled VCF parser instead of `pysam` / `vcfpy` (as-built) | Keep `pip install` friction low for hobbyist audience (no C-extension builds). | ⚠️ Revisit — actively re-evaluated in this milestone; scope asks for `pysam`/`vcfpy` |
| 3-second polling for uploads / variants / density (vs. SSE / WebSockets) | Simple, stateless, works fine for a local single-user tool. | — Pending — revisit only if latency or re-aggregation cost forces it |
| Plain `dict[str, Any]` responses instead of pydantic models | Fast iteration; hand-maintained TS contracts on the client compensate. | ⚠️ Revisit — may swap to pydantic + OpenAPI → TS codegen if drift becomes painful |
| Brownfield fidelity rebuild (vs. ground-up rewrite) | Architectural scaffolding is already scope-aligned; most gaps are correctness + safety, not structure. | — Pending — validated when the fidelity audit lands |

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

---
*Last updated: 2026-04-23 after initialization*
