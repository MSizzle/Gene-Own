# Roadmap: HelixArchive

## Milestones

- ✅ **v1.0 Brownfield Fidelity Rebuild** — Phases 1–6 + 5.1 *(inserted)* (shipped 2026-05-05) — see [milestones/v1.0-ROADMAP.md](./milestones/v1.0-ROADMAP.md) and [milestones/v1.0-MILESTONE-AUDIT.md](./milestones/v1.0-MILESTONE-AUDIT.md)
- 📋 **v1.1 Next** — TBD (start with `/gsd-new-milestone`)

## Phases

<details>
<summary>✅ v1.0 Brownfield Fidelity Rebuild (Phases 1–6 + 5.1) — SHIPPED 2026-05-05</summary>

- [x] **Phase 1: Truth-Layer Correctness** — Indexed variant lookup, transactional ingest with rollback, upload size limit, dual-track schema versioning. (4 plans, completed 2026-04-24)
- [x] **Phase 2: Background-Job Primitive** — Lifespan-owned `anyio` Job Manager replaces `BackgroundTasks`; startup reconciliation of orphaned uploads; raw-upload cleanup on terminal status. (2 plans, completed 2026-04-24)
- [x] **Phase 3: Explanation-Layer Hardening** — Injection-hardened LLM payload (whitelist + `<variant>` delimiter + JSON), fortified system prompt, refusal/forbidden-verb UX, correct LiteLLM Ollama integration. (2 plans, completed 2026-04-24)
- [x] **Phase 4: Real-Time UX** — SSE progress endpoint, materialized density cache with `upload_id` scoping, polling hardening with `AbortController`, CORS middleware removed, cache-control hygiene. (3 plans, completed 2026-04-24)
- [x] **Phase 5: Pluggable Annotator Registry + Test Suite** — Module-level `ANNOTATORS` registry with `@register` decorator; pytest + vitest suites covering everything landed in Phases 1–4. (4 plans, completed 2026-04-24)
- [x] **Phase 5.1: ESCALATE-5.1 Bug Closure** *(INSERTED)* — Closed 4 Phase 1-4 bugs surfaced by Phase 5 tests: INGEST-07 (multi-sample FORMAT), INGEST-11 (QUAL nan/+inf coercion), PLAT-05 (`/api/health` metadata). Flipped `pytest.xfail` markers to passing tests. (4 plans, completed 2026-04-25)
- [x] **Phase 6: Scope-Parity Closure** — Broader VCF record support, Prometheus watermark, persistent disclaimer, sample-name masking, Diagnostics surfaces, `/api/health` metadata, structured logging, pinned deps without `pysam`/`vcfpy`, verified clean-checkout run-book. (3 plans, completed 2026-04-29)

**Audit:** 60/60 satisfied (58 fully + 2 partial-by-design via accepted UAT deferral). 120 pytest + 29 vitest tests green. See [milestones/v1.0-ROADMAP.md](./milestones/v1.0-ROADMAP.md) for full phase detail.

</details>

### 📋 v1.1 (Planned)

Next milestone — kick off with `/gsd-new-milestone`. Likely v1.1 candidates from the v2 backlog and v1 deferred items:

- **UI-09 / UI-10 live wiring** — surface `useSampleNameMasking()` in `FindingCards.tsx`; surface `<Toast>` from `useUploadProgress.onerror` and `App.refresh()` rejected fetches.
- **V2-AI-01:** persist explanations per `variant_id`.
- **V2-Q-01:** gene-symbol free-text search with `INFO/GENE` fallback.
- **V2-OPS-01:** "Delete all data" destructive action with optional DB export.
- Retroactive `VALIDATION.md` for Phases 1, 2, 4 (paperwork closure).
- Phase 5 REVIEW.md non-blocking items (test-mock paths, devDep classification, a11y nits).

## Progress

| Phase | Milestone | Plans | Status | Completed |
|-------|-----------|-------|--------|-----------|
| 1. Truth-Layer Correctness | v1.0 | 4/4 | Complete | 2026-04-24 |
| 2. Background-Job Primitive | v1.0 | 2/2 | Complete | 2026-04-24 |
| 3. Explanation-Layer Hardening | v1.0 | 2/2 | Complete | 2026-04-24 |
| 4. Real-Time UX | v1.0 | 3/3 | Complete | 2026-04-24 |
| 5. Annotator Registry + Tests | v1.0 | 4/4 | Complete | 2026-04-24 |
| 5.1. ESCALATE Bug Closure *(INSERTED)* | v1.0 | 4/4 | Complete | 2026-04-25 |
| 6. Scope-Parity Closure | v1.0 | 3/3 | Complete | 2026-04-29 |

---

*Roadmap reorganized 2026-05-05 by `/gsd-complete-milestone v1.0`. Full v1.0 phase detail archived in `milestones/v1.0-ROADMAP.md`. Original 6-phase plan + decision log preserved there.*
