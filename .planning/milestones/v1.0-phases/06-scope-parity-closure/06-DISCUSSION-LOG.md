# Phase 6: Scope-Parity Closure — Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in `06-CONTEXT.md` — this log preserves the gray-area exploration that produced them.

**Date:** 2026-04-25
**Phase:** 06-scope-parity-closure
**Mode:** `--auto` (Claude selected the recommended minimal-V1 default for every gray area; no interactive AskUserQuestion calls)
**Areas discussed:** A. VCF parser hardening · B. UI polish · C. Platform hygiene · D. Architectural lint + deps · E. Run-book

---

## Auto-mode rationale

The user invoked `/gsd-discuss-phase 6 --auto`. Per the documented user-feedback memory ("Trust recommendations on technical decisions — On gray-area tech choices, user defers to Claude's recommendation; bias toward minimal V1 defaults"), every gray area was resolved with the **first / recommended option** under a minimal-V1 lens. The user is the founder/visionary; Claude is the builder. CONTEXT.md captures the locked decisions for downstream agents (researcher, planner). This log preserves the alternatives that were considered but not selected.

The phase is large by REQ count (20 REQs) but each REQ is finishing-touch closure — not exploratory design. Most gray areas reduce to "extend the existing pattern from Phase N" vs "introduce a new pattern". Recommended defaults consistently chose the former.

---

## A. VCF parser hardening

### A1 — Symbolic ALT classification storage shape

| Option | Description | Selected |
|--------|-------------|----------|
| Fold under reserved keys in `info_json` (`_alt_class`, `_alt_span`) | Reuses Phase 5.1 D-01 pattern. No DB schema change. | ✓ |
| New first-class columns on `variants` (`alt_class TEXT`, `alt_span INTEGER`) | Cleaner queries; bumps `schema_version` and triggers ALTER TABLE on existing DBs. | |
| Side table (`variant_classifications` keyed on variant_id) | Most normalized; introduces JOIN tax on every read. | |

**Selected:** Fold-into-info_json (D-01 / D-02).
**Rationale:** Phase 5.1 D-01 set the precedent for reserved-key fold (`_format` / `_samples`). Schema bump for one classification field would force migration on every existing DB; the JSON blob is already free-form. Side table is over-engineering for single-user-scale.

### A2 — INFO header registry approach

| Option | Description | Selected |
|--------|-------------|----------|
| Parse `##INFO=<...>` once at start of ingest, pass dict to `parse_vcf_line` | Optional parameter (`info_types=None`), per-upload registry. Phase 5.1 D-03 sample-names pattern. | ✓ |
| Hardcoded `INFO_TYPE_REGISTRY` global | Simpler; doesn't honor VCF's per-file type declarations. | |
| Type inference from first-N-rows | Fragile; first row may not represent the column. | |

**Selected:** Per-upload header parse (D-03).
**Rationale:** VCFv4.3 header `##INFO=<ID=…,Type=…>` declarations are authoritative; honoring them is the spec-compliant choice. Phase 5.1 already established the optional-parameter pattern for `parse_vcf_line`.

### A3 — Truncated-gzip detection

| Option | Description | Selected |
|--------|-------------|----------|
| Two-track: try/except (EOFError, OSError, zlib.error) + bytes-consumed <99% | Pitfalls.md verbatim mitigation. | ✓ |
| Try/except only | Misses cases where stdlib doesn't raise on trailer mismatch. | |
| Bytes-consumed only | Loses the Pythonic exception-driven path. | |

**Selected:** Two-track detection (D-05).
**Rationale:** PITFALLS.md Pitfall 3 calls out that Python `gzip` does not always raise on trailer mismatch. Combining both tracks closes the failure surface entirely.

### A4 — Counter accumulator persistence

| Option | Description | Selected |
|--------|-------------|----------|
| New `diagnostics_json TEXT` column on `uploads`; ALTER TABLE; schema_version 1→2 | Persistent; survives restarts; `recent_uploads[].diagnostics` joins cleanly. | ✓ |
| Transient in-memory `dict[upload_id, Counter]` recomputed on Diagnostics fetch | No schema change; recomputation cost on every poll. | |
| Per-row diagnostics persistence (one row in `variant_diagnostics` per parser event) | Fine-grained; massive row count for large VCFs. | |

**Selected:** Persistent column + schema_version 1→2 (D-06).
**Rationale:** Schema_version bump within the same DuckDB MAJOR.MINOR does NOT trigger PLAT-01 refuse-to-start (Phase 1 D-01 is library-version-only). One column ALTER on legacy DBs is negligible. Per-row persistence is over-engineering for what the UI needs (aggregate counters).

### A5 — INGEST-11 counter taxonomy

| Option | Description | Selected |
|--------|-------------|----------|
| Single Counter dict with namespaced keys (qual_*, info_*, alt_*) | Flat key space; easy JSON serialization; 8 keys total. | ✓ |
| Nested `{ qual: {...}, alt: {...} }` | Cleaner namespaces; more JSON nesting in `info_json`. | |
| Separate counters per category | More fragmentation; multiple JOINs to display. | |

**Selected:** Flat Counter with namespaced keys (D-06).
**Rationale:** Counter is a stdlib type that JSON-serializes cleanly. Eight keys is a small enough surface to keep flat; nesting buys nothing at this scale.

---

## B. UI polish

### B1 — Disclaimer + watermark placement

| Option | Description | Selected |
|--------|-------------|----------|
| Root layout in `main.tsx` (fixed-position overlay) | Renders once; applies to all views automatically. | ✓ |
| Per-view component (every page imports `<Disclaimer />` and `<Watermark />`) | Explicit; risk of forgetting on a new view. | |
| Inject via Vite plugin / postBuild script | Build-time magic; brittle to debug. | |

**Selected:** Root layout overlay (D-07).
**Rationale:** UI-07 + UI-08 both say "every view"; a single render path satisfies both REQs with the least code surface. `pointer-events: none` ensures no click-stealing. Existing `DISCLAIMER` constant (`main.tsx:11`) is reused.

### B2 — Sample-name masking persistence

| Option | Description | Selected |
|--------|-------------|----------|
| `sessionStorage` (per-tab, cleared on close) | Privacy-conservative for re-identifying genomic data. | ✓ |
| `localStorage` (persists across sessions) | More convenient; reveals on next tab open by anyone. | |
| In-memory only (resets on every page load) | Most conservative; daily-friction tax on the user. | |

**Selected:** sessionStorage (D-08).
**Rationale:** PROJECT.md §Constraints — "30–80 SNPs are uniquely identifying". Per-tab clearing is the right granularity; localStorage defeats the masking purpose if a different person opens the user's browser. In-memory is too aggressive — the user toggles every refresh.

### B3 — Sample-name reveal friction

| Option | Description | Selected |
|--------|-------------|----------|
| Single-click link with hover tooltip | Friction comes from visibility + tooltip warning. | ✓ |
| Confirmation modal ("Are you sure?") | Belt-and-suspenders; modal fatigue. | |
| Two-step (link → modal → confirmed reveal) | Maximally cautious; user-hostile for solo-machine use. | |

**Selected:** Click + tooltip (D-08).
**Rationale:** Single-user local app — modal friction is overkill. Visible "(masked)" + tooltip warning is sufficient nudge.

### B4 — Error toast pattern

| Option | Description | Selected |
|--------|-------------|----------|
| New in-house `<Toast>` in `components/ui/` (≤100 LoC) | No new dep; matches Phase 5 component-extraction pattern. | ✓ |
| `react-hot-toast` library (~3 KB gz) | Battle-tested; one more runtime dep. | |
| `sonner` library (~5 KB gz) | Modern; one more runtime dep. | |
| Inline `<div>` per page (no shared component) | Duplication tax. | |

**Selected:** In-house Toast (D-09).
**Rationale:** Single-user dashboard with 2-3 toast use cases. New dep budget is very tight (DELV-04 is removing CVA — adding a toast lib trades one for another). In-house at ~100 LoC is acceptable. Planner has discretion to flip if implementation balloons (D-09 Claude's Discretion).

### B5 — Diagnostics tab layout

| Option | Description | Selected |
|--------|-------------|----------|
| Extend existing `DiagnosticsView` with sectioned blocks (Build / Per-upload / Ollama) | Single tab, scrollable; matches existing minimal-UI ethos. | ✓ |
| Split into 3 sub-tabs (Build / Parser / AI) | More taxonomy; more UI scaffolding. | |
| Collapsible accordion sections | Animation library tax; not a v1 need. | |

**Selected:** Extend single view (D-10).
**Rationale:** PROJECT.md "minimal UI preferred" + Phase 2 prior decision. Sectioned blocks in one scrollable view is sufficient for a hobbyist dashboard.

---

## C. Platform hygiene

### C1 — `print()` enforcement

| Option | Description | Selected |
|--------|-------------|----------|
| Source-grep test in `test_architectural_invariants.py`; main.py exempted | pathlib + regex; matches Phase 3 D-10 precedent. | ✓ |
| AST walk to identify `Call(name='print')` | Correct but over-engineered. | |
| Pre-commit hook (ruff `T20` rule) | Tooling lock-in; fails open if hook is bypassed. | |

**Selected:** Source-grep test (D-12).
**Rationale:** pathlib + regex is the project precedent (test_ai_does_not_import_database, test_architectural_invariants.py). AST is overkill for 4 files of source. Pre-commit is bypass-able and not in scope for v1.

### C2 — Port-collision detection

| Option | Description | Selected |
|--------|-------------|----------|
| Catch `OSError(EADDRINUSE)` at uvicorn.run; print + sys.exit(1) | Authoritative signal; no race condition. | ✓ |
| Pre-bind probe via `socket.socket().bind(...)` then close + run | Race condition (TOCTOU between probe and uvicorn bind). | |
| `lsof -i :3003` subprocess check | Adds subprocess + shell dep; same race. | |

**Selected:** Catch OSError (D-13).
**Rationale:** Pre-bind probes are racy. Catch-on-bind is correct and minimal.

### C3 — `_safe_relative` unification location

| Option | Description | Selected |
|--------|-------------|----------|
| New `app/core/paths.py` (single-purpose helper module) | Clean import surface; one helper, one home. | ✓ |
| `app/core/utils.py` (junk-drawer module) | Becomes a kitchen sink over time. | |
| Inline in `app/core/config.py` (where DATA_DIR lives) | Crowds config.py with logic. | |

**Selected:** New `paths.py` (D-14).
**Rationale:** No `utils.py` exists; introducing it as a junk drawer is a worse precedent than a single-purpose `paths.py`. Closes Plan 02-01 Pitfall 10 ("`_safe_relative` is duplicated… Phase 6 PLAT-10 will unify") with audit-trail confirmation.

---

## D. Architectural lint + deps

### D1 — SAFE-01 egress lint scope

| Option | Description | Selected |
|--------|-------------|----------|
| Source-grep test asserting `import requests` / `httpx.Client` / `urllib.request` only in `app/core/ai.py` | pathlib + regex; matches D-12 precedent. | ✓ |
| AST-based import-graph analysis | Precise but heavy; over-engineered for 9 modules. | |
| Runtime egress monkeypatch in tests | Catches at runtime; silent on dead-code imports. | |

**Selected:** Source-grep (D-15).
**Rationale:** Same precedent as D-12; project convention is pathlib + regex source-level invariants.

### D2 — `httpx.AsyncClient` vs `httpx.Client` in lint

| Option | Description | Selected |
|--------|-------------|----------|
| Permit `httpx.AsyncClient` in ai.py only; ban `httpx.Client` everywhere | LiteLLM uses async; sync httpx is unused. | ✓ |
| Ban both in ai.py too; force sync via stdlib | Breaks LiteLLM internals. | |
| Permit both everywhere (no lint) | Defeats SAFE-01 entirely. | |

**Selected:** AsyncClient in ai.py only (D-15).
**Rationale:** LiteLLM is the only known async-client consumer; sync httpx.Client has no use case in the project.

### D3 — Telemetry banlist scope

| Option | Description | Selected |
|--------|-------------|----------|
| Hardcoded banlist of known telemetry SDKs | Short list; rarely changes. | ✓ |
| Allowlist of known-safe deps + reject everything else | Massive list; high maintenance. | |
| Manual review on every dep change | Bypass-able; not enforceable. | |

**Selected:** Hardcoded banlist (D-16).
**Rationale:** Same logic as project's choice not to maintain an LLM-model allowlist. Banlist is small, surgical, and easy to extend when a new SDK becomes a concern.

### D4 — `requirements.txt` rewrite

| Option | Description | Selected |
|--------|-------------|----------|
| Rewrite verbatim per REQUIREMENTS.md DELV-02 spec | Matches the locked contract; preserves existing sse-starlette pin. | ✓ |
| Generate via `pip freeze` | Captures transitive deps; brittle across Python minor versions. | |
| Use `pip-tools` (`pip-compile`) | Adds tooling; .in/.txt split overhead. | |

**Selected:** Verbatim rewrite (D-17).
**Rationale:** REQUIREMENTS.md DELV-02 is the contract; matching it exactly is the cleanest path. pip-tools is over-engineering for a single-machine project.

### D5 — `class-variance-authority` removal

| Option | Description | Selected |
|--------|-------------|----------|
| Delete from package.json + run `npm install` | One-line dep change; no source impact (verified zero imports). | ✓ |
| Leave installed-but-unused | Wastes install footprint; closes CONCERNS M7 only. | |
| Replace with manual `class:` switch (preemptive) | Solves a non-problem. | |

**Selected:** Delete (D-18).
**Rationale:** Scout confirmed zero imports of CVA / cva / VariantProps in `app/web/src/`. Removal is one line + lockfile regeneration.

---

## E. Run-book

### E1 — DELV-01 verification mechanism

| Option | Description | Selected |
|--------|-------------|----------|
| Shell script `scripts/verify-clean-install.sh` OR Makefile target | Scripted; reproducible; planner picks form. | ✓ |
| Manual run-book in README only | Rots; manual verification is unreliable. | |
| GitHub Actions workflow | Single-machine project; CI not in v1 scope. | |

**Selected:** Scripted (D-19).
**Rationale:** Manual verification rots. Scripted captures the contract; Makefile vs script is a cosmetic preference left to the planner.

### E2 — DELV-05 README run-book closure

| Option | Description | Selected |
|--------|-------------|----------|
| README update + manual UAT via `/gsd-verify-work 6` | Captures the run-book; user validates on their actual machine. | ✓ |
| Playwright E2E (browser automation) | REQUIREMENTS.md OOS table — explicitly excluded. | |
| Vitest browser-mode | REQUIREMENTS.md OOS table — explicitly excluded. | |

**Selected:** README + manual UAT (D-20).
**Rationale:** Browser automation is in OOS. Manual UAT via `/gsd-verify-work 6` is the v1 closure path for end-to-end validation.

---

## Plan Structure

### F1 — Plan count and grouping

| Option | Description | Selected |
|--------|-------------|----------|
| 3 plans by domain layer (Truth Layer · UI · Platform/deps/run-book) | ROADMAP target; natural cohesion within each layer. | ✓ |
| 4 plans (split platform hygiene from deps/run-book) | Artificial split — both are source-level cross-cutting. | |
| 5+ plans (one per area-cluster) | Over-fragmented; each plan would be tiny. | |
| 1 plan with 5 task waves | Loses atomic-commit isolation per layer. | |

**Selected:** 3 plans (D-21).
**Rationale:** Truth-Layer counter persistence (Plan 06-01) must precede UI surfacing (Plan 06-02); UI must be in place before run-book verification (Plan 06-03). Three plans is the natural granularity matching ROADMAP's target.

---

## Claude's Discretion

Captured in CONTEXT.md `<decisions>` §Claude's Discretion. Summary of areas where downstream planner has authority to flip a decision:

1. **D-06 schema_version bump** — Planner may keep counter as transient-memory if ALTER TABLE friction surfaces.
2. **D-09 in-house Toast** — Planner may adopt a tiny library (`react-hot-toast` ~3 KB) IF in-house implementation costs >100 LoC.
3. **D-21 plan count** — Planner may collapse to 2 or expand to 4 if dependency analysis suggests otherwise.
4. **D-19 script vs Makefile target** — Cosmetic preference.
5. **D-01/D-02 reserved key names** — Adjust if existing `info_json` convention conflicts (Phase 5.1 already used `_format` / `_samples`; this phase extends with `_alt_class` / `_alt_span` for consistency).

## Deferred Ideas

Captured in CONTEXT.md `<deferred>` section. Highlights:

- **V2-Q-01** (gene-symbol search) — explicit ROADMAP §Phase 6 deferral.
- **V2-AI-01** (persistent explanations) — preserves Explanation-Layer-never-writes invariant.
- **CI / GitHub Actions** — single-machine delivery; not v1.
- **Pydantic + OpenAPI→TS codegen** — REQUIREMENTS.md OOS.
- **AST-walk source lints** — over-engineered for the project's lint surface.
- **Span-driven density rendering for symbolic ALTs** — D-02 stores span; UI consumption is future work.

---

*Mode: `--auto` (no interactive AskUserQuestion calls)*
*Generated: 2026-04-25*
*See `06-CONTEXT.md` for the canonical decisions consumed by downstream agents.*
