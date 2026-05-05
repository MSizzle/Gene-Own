# Project Retrospective

*A living document updated after each milestone. Lessons feed forward into future planning.*

## Milestone: v1.0 — Brownfield Fidelity Rebuild

**Shipped:** 2026-05-05
**Phases:** 7 (1, 2, 3, 4, 5, 5.1 inserted, 6) | **Plans:** 22 | **Tests:** 120 pytest + 29 vitest (all green)

### What Was Built

- **Hardened Truth Layer** — indexed `get_variant`, transactional ingest with `BEGIN`/`COMMIT`/`ROLLBACK`, 2 GB upload cap, dual-track schema versioning that refuses to start on DuckDB MAJOR.MINOR mismatch.
- **Background-Job Primitive** — lifespan-owned `anyio.create_task_group()` Job Manager replacing FastAPI `BackgroundTasks`; orphan reconciliation on every boot.
- **Explanation-Layer Hardening** — whitelisted+delimited LLM payload, system prompt with explicit FIRST/LAST delimiter clarification, forbidden-verb scan, refusal fallback, `ai.py ↔ database.py` architectural invariant test.
- **Real-Time UX** — SSE progress with `BlockingPortal` bridge, materialized `density_summary` table populated atomically inside ingest transaction, `Promise.allSettled` + per-tick `AbortController` polling, CORS removed, `Cache-Control` hygiene.
- **Pluggable Annotator Registry + Test Suite** — `@register("name")` decorator + duplicate rejection; single `make test` runs both pytest + vitest.
- **Scope-Parity Closure** — symbolic ALT classification, INFO header-driven typed coercion, flag-only INFO, `.vcf.gz` truncation sentinel, persistent disclaimer + Prometheus watermark overlays, sample-name masking hook, in-house `<Toast>`, dep pin discipline, paths.py unification, EADDRINUSE friendly fail, README §Run-book.

### What Worked

- **Non-negotiable phase ordering paid off.** Truth correctness before explanation hardening before real-time UX before tests caught issues at the right level. Phase 5 tests surfaced 4 latent Phase 1-4 bugs as `pytest.xfail` markers — exactly the test-first discovery pattern the ordering was designed for. Phase 5.1 *inserted* on the spot to close them; flipping `xfail` to passing made closure verifiable.
- **Architectural-invariant tests as living guardrails.** AI-08 (no `ai.py → database.py`), SAFE-01 (egress banlist), SAFE-03 (telemetry banlist), PLAT-06 (no print) — each is a single test that pins a load-bearing rule. Cheap to write, catches future drift in CI.
- **Plan-level decisions logged in STATE.md as they happen** (D-01..D-21 across phases). When Plan 06-03 needed to re-derive why `_safe_relative` was duplicated rather than imported in Plan 02-01, it took one read instead of an archaeology dig.
- **Doc refresh as a separate, explicit step at milestone close.** The audit returned `tech_debt` (paperwork-only) instead of `gaps_found` because we caught 23 stale REQUIREMENTS.md checkboxes via cross-reference. A single doc-only commit cleaned them up, then close was clean.
- **UAT distinguishing user-blockers from third-party blockers.** 06-HUMAN-UAT.md Test 2 hit an Ollama Metal4 bug; `result: blocked, blocked_by: third-party` made it obvious this wasn't a HelixArchive defect (clean 503 returned). No closure pause needed.
- **Recovery from mid-task executor budget exhaustion.** Plan 03-02 Task 1 ran the executor agent out of usage after regex/phrases/helpers landed but before `explain_variant` body was extended. Orchestrator finished the task inline (single edit + commit `fc46383`) — no half-state was ever committed. Pattern: when a continuation is well-scoped, finish in the orchestrator, not via spawning another agent.

### What Was Inefficient

- **REQUIREMENTS.md trace table drifted silently.** Phase summaries marked REQs complete in their frontmatter, but the canonical trace table at the bottom of REQUIREMENTS.md wasn't updated as plans landed. By close, 23 of 60 trace rows showed `Pending` despite code + tests + commits proving closure. **Fix forward:** treat the trace-table update as a mandatory step at plan-summary write time, not at milestone close.
- **VALIDATION.md frontmatter flags weren't flipped after Wave 0 landed.** Phase 5 + Phase 6 both shipped Wave 0 tests but kept `nyquist_compliant: false` / `wave_0_complete: false` for weeks. Same drift class as the trace table. **Fix forward:** verifier or summary-writer flips the flag when Wave 0 is verifiably green.
- **Phases 01, 02, 04 have no `VALIDATION.md`.** They predate the Nyquist convention. Optional retroactive `/gsd-validate-phase` is paperwork only, but the inconsistency forces every audit to special-case "missing vs stale" classification.
- **`scripts/verify-clean-install.sh` shipped with `sleep 2`** instead of a poll-loop. Cold-start lifespan exceeds 2s on a fresh venv; UAT Test 1 caught it but only after we tried to ship. **Fix forward:** any "wait for HTTP server to bind" should be a poll-loop, never a fixed sleep — file it as a project convention.
- **UI-09 / UI-10 hooks/components ship without consumers.** Plan 06-02 chose to deliver the primitive (with passing unit tests) and defer live wiring to manual UAT. The user accepted this in UAT, but the 2 partial-by-design REQs are awkward to explain at close. **Fix forward:** if a primitive ships without a consumer, label the REQ explicitly `partial-deferred-by-plan-scope` in REQUIREMENTS.md from the moment the plan declares the deferral, not at audit time.

### Patterns Established

- **Phase 5.1-style decimal insertions for test-driven escalations.** When a test suite surfaces bugs in earlier phases, insert a `.1` phase that converts each `xfail` into a passing assertion via the underlying fix. Keeps audit trail intact (xfail reason strings carry context) without polluting the source phase's history.
- **`<details>`-collapsed phase blocks in ROADMAP.md per shipped milestone** keeps ROADMAP.md constant-size as the project ages. Full detail lives in `milestones/v{X.Y}-ROADMAP.md`.
- **Two-source verification per critical invariant: a grep + a runnable test.** Both are committed; the grep documents intent at PR-review time, the test enforces at CI time.
- **`_safe_relative` duplication then unification** — accept short-term duplication when crossing layer boundaries, then unify in a later closure phase. Don't import upward across the layer.
- **Single long-lived DuckDB connection for ingest** — the only intentional exception to the "use `get_connection()` context manager" rule, because `BEGIN`/`COMMIT` must wrap the entire file.
- **`temperature` is a reproducibility knob, not a safety knob** — load this distinction directly into the codebase via inline comment + CONVENTIONS.md note. Future PRs can't accidentally argue for higher temp on a "let it be more creative" basis.

### Key Lessons

1. **Truth before explanation, always.** Hardening the LLM prompt while `/explain` returns 404 for most of the DB is a safety bug fix on a functionally broken feature. Always verify the truth path is sound before spending effort on the AI path.
2. **Test suites discover bugs the verifier missed.** Phase 5 tests surfaced 4 ESCALATE-5.1 bugs that earlier phases' verification reports had marked PASS. The implication isn't that verification is wrong — it's that test coverage is a different layer of evidence and you need both.
3. **Paperwork drift is the silent close-blocker.** Plans land, code ships, tests pass — but the canonical trace table doesn't move. By the time you try to close the milestone, the audit has to re-derive truth from source. Treat checkbox + frontmatter updates as part of plan delivery, not optional housekeeping.
4. **Defense-in-depth, not single-layer.** Prompt injection prevention isn't just the system prompt; it's whitelist + JSON encoding + delimiter + system prompt + 500-char cap + forbidden-verb scan + refusal fallback. Each layer is one mitigation; together they're the safety envelope.
5. **Single-process delivery is a constraint that pays compound interest.** No Docker, no worker queue, no cloud LLM, no telemetry — every shortcut would have shipped, and every shortcut would have leaked the genomic-data-is-re-identifying constraint. The constraint forced the architecture.
6. **Distinguish "deferred-by-plan-scope" from "missing"** in audit framing. UI-09 and UI-10 components shipped with passing tests but without live consumers — that's a plan-scope choice, not a defect. Audit categories should distinguish these from genuine gaps so close routing is clean.

### Cost Observations

- Model mix: predominantly Opus 4.7 (1M context) for orchestration, plan/discuss/verify; Sonnet 4.6 for executors. Used aggressively in long-context mode for cross-phase synthesis (audit aggregator + integration checker ran in parallel against ~20 verification + summary docs).
- Sessions: ~12 work days, multiple sessions per day; phase-level autonomous chains via `--auto`.
- Notable: dual-agent parallel audit (gsd-integration-checker + general-purpose verification aggregator running concurrently) cut audit phase from estimated ~30 min sequential to ~5 min wall-clock. The two reports converged on the same headline finding (60/60 satisfied, 2 partial-by-design, 0 unsatisfied) which is itself a triangulation confidence signal.

---

## Cross-Milestone Trends

### Process Evolution

| Milestone | Sessions | Phases | Plans | Key Change |
|-----------|----------|--------|-------|------------|
| v1.0 | ~12 days | 7 (one inserted) | 22 | Brownfield rebuild pattern; non-negotiable phase ordering; Phase 5.1 ESCALATE pattern for test-driven bug escalations |

### Cumulative Quality

| Milestone | pytest | vitest | Total Tests | Architectural Invariant Lints | Zero-Dep Additions |
|-----------|--------|--------|-------------|-------------------------------|--------------------|
| v1.0 | 120 | 29 | 149 | 4 (AI-08, SAFE-01, SAFE-03, PLAT-06) | 0 (kept dep count flat: removed `class-variance-authority`, added `sse-starlette`) |

### REQ Closure Discipline

| Milestone | REQs Total | Satisfied | Partial-by-Design | Unsatisfied | Trace Drift at Close |
|-----------|-----------|-----------|-------------------|-------------|----------------------|
| v1.0 | 60 | 58 | 2 (UI-09, UI-10) | 0 | 23 stale rows (closed via doc-refresh commit before milestone close) |

---

*This document is updated by `/gsd-complete-milestone`. New entries land at the top; cross-milestone trends update in place.*
