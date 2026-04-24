# Phase 5: Pluggable Annotator Registry + Test Suite — Context

**Gathered:** 2026-04-24
**Status:** Ready for planning

<domain>
## Phase Boundary

Lock every hardening decision from Phases 1–4 behind automated tests, and add a name-addressable annotator registry so new annotators plug in without editing `routes.py` or `vcf_parser.py`.

**In scope:**
- pytest coverage for parser edge cases, DAL idempotency/rollback, API TestClient flows, annotator registry.
- vitest coverage for `cn`, click-to-filter wiring, finding card render + disabled state.
- Annotator registry (`@register("name")`, `get_annotator`, duplicate rejection).
- `requirements-dev.txt` split with pytest/pytest-anyio/optional ruff.
- Single-command test runner.

**Out of scope (belongs in other phases):**
- Bundled ClinVar / dbSNP annotators → V2-ANN-01/02.
- Fixing implementation bugs tests discover → ESCALATE to decimal phase 5.1 (keep Phase 5 as test-only).
- Architectural egress lint (SAFE-01) → Phase 6.
- Persistent disclaimer / watermark / sample masking → Phase 6.

</domain>

<decisions>
## Implementation Decisions

User said "I don't really understand this, but I trust your recommendations. Recommend what will be helpful and minimal as a V1." All decisions below are Claude's Discretion with minimal-V1 bias.

### Registry API shape

- **D-01:** Registry lives in existing `app/core/annotators.py` (no new file). Add a module-level `ANNOTATORS: dict[str, type[BaseAnnotator]] = {}`, a `register(name: str)` decorator, and a `get_annotator(name: str) -> BaseAnnotator` factory. Also register `DefaultAnnotator` via `@register("default")` so the existing vcf_parser call-site (`DefaultAnnotator()`) remains untouched for this phase — Phase 6/future can migrate the call-site to `get_annotator("default")` when needed.
- **D-02:** Duplicate registration raises `ValueError("Annotator already registered: {name}")` — REQ-TEST-04 "duplicate-name rejection" mandates fail-loud.
- **D-03:** Registration happens at module-import time via decorator side effect — no file scanning, no setuptools entry points (violates single-process/clean-install constraint from PROJECT.md).
- **D-04:** `get_annotator("unknown")` raises `KeyError` with a message listing known names — explicit over silent-None.

### Backend test organization

- **D-05:** One file per subject, mirroring existing Phase 1-3 file-per-subject convention:
  - `tests/test_parser_edge_cases.py` (REQ-TEST-01): symbolic ALT (`<DEL>`, `<INS>`, `<DUP>`, `<INV>`), breakend (`[chr:pos[`, `]chr:pos]`), multi-sample FORMAT, `QUAL={., nan, inf}`, flag-only INFO, truncated `.vcf.gz`.
  - `tests/test_dal.py` (REQ-TEST-02): idempotent ingest `DELETE WHERE upload_id`, rollback-leaves-zero-rows on failure, `get_variant` indexed-lookup correctness.
  - `tests/test_routes_api.py` (REQ-TEST-03): upload happy path, 413 size-limit, explain happy-path (mocked LiteLLM — no Ollama dependency), explain 404 unknown variant_id, health metadata shape (will drive PLAT-05 if missing fields surface).
  - `tests/test_annotators_registry.py` (REQ-TEST-04): `BaseAnnotator` contract (ABC + annotate signature), `DefaultAnnotator` round-trip, registry `register`/`get_annotator`/duplicate raise.
- **D-06:** Tests use stdlib + pytest + existing fixtures where possible. For 413/upload/explain flows, use `fastapi.testclient.TestClient`. Mock `litellm.completion` via `unittest.mock.patch` — no live Ollama.
- **D-07:** Tests that reveal implementation bugs in Phase 1-4 code → ESCALATE, do NOT fix inline. Open a decimal phase `5.1` via `/gsd-insert-phase 5.1` for each bug cluster. Rationale: keeps Phase 5 traceably test-only; bug fixes get their own planning + review.

### Frontend vitest setup

- **D-08:** Extract `FindingCards` (`app/web/src/main.tsx:366`) and `SymbolicDnaMap` (`app/web/src/main.tsx:~295`) into `app/web/src/components/FindingCards.tsx` and `app/web/src/components/SymbolicDnaMap.tsx`. One-time refactor — `main.tsx` becomes the composition root; component behavior is testable in isolation.
- **D-09:** Vitest config: `jsdom` environment (standard for React), `@testing-library/react` + `@testing-library/user-event`. Tests live at `app/web/src/**/*.test.tsx` co-located with components.
- **D-10:** Test files (REQ-TEST-05):
  - `app/web/src/lib/utils.test.ts` — `cn` merges + dedupes Tailwind classes.
  - `app/web/src/components/SymbolicDnaMap.test.tsx` — click-on-bin fires `onFocusedChromChange` with the correct chrom string; `focusedChrom` prop visibly highlights.
  - `app/web/src/components/FindingCards.test.tsx` — explain button is disabled while `explanations[id] === "Generating local summary..."`; ExplainResponse refusal branch renders the "Model declined" literal (integration of Phase 3 work).

### Single-command test runner

- **D-11:** Repo-root `Makefile` with a `test` target:
  ```makefile
  test:
  	.venv/bin/python -m pytest tests/ -v
  	cd app/web && npm run test
  ```
  And `app/web/package.json` gains `"test": "vitest run"` script. `make test` exits non-zero on either suite failure (make's default propagates).
- **D-12:** Phase 5 ships the `Makefile`, the `test` script, and updates README run-book to include `make test` after `make install` — but ACTUAL README append is part of DELV-05 (Phase 6), not Phase 5.

### Dev dependencies split

- **D-13:** `requirements-dev.txt` at repo root contains exactly:
  ```
  pytest>=8,<9
  pytest-anyio
  ruff>=0.5
  ```
  Runtime `requirements.txt` is NOT touched in this phase (that's DELV-02 in Phase 6).
- **D-14:** Frontend dev deps added to `app/web/package.json` devDependencies:
  ```
  "vitest": "^1.3.0",
  "@testing-library/react": "^14.1.0",
  "@testing-library/user-event": "^14.5.0",
  "@testing-library/jest-dom": "^6.4.0",
  "jsdom": "^24.0.0"
  ```

### Claude's Discretion

All D-01 through D-14 above were selected by Claude under the user's "trust your minimal-V1 recommendation" directive. Downstream planner has authority to:
- Reorder waves (registry before tests, or parallel).
- Adjust exact file names if it improves clarity.
- Add `conftest.py` shared fixtures if multiple test files need them.
- Pin different minor versions of vitest/testing-library if `npm install` surfaces peer-dep conflicts at plan time.

Downstream planner should NOT:
- Add a new annotator implementation (V2-ANN-01/02).
- Fix implementation bugs discovered during test writing (D-07: ESCALATE to 5.1).
- Touch production `requirements.txt` (Phase 6 / DELV-02 territory).
- Add Playwright / MSW / browser-mode vitest (out of scope per REQUIREMENTS.md OOS table).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Requirements + roadmap
- `.planning/REQUIREMENTS.md` §Test, §Delivery — TEST-01 through TEST-06, DELV-03 exact specs.
- `.planning/REQUIREMENTS.md` §Out of Scope — explicit rejection of Playwright / MSW / browser-mode vitest / pysam / vcfpy.
- `.planning/ROADMAP.md` §Phase 5 — goal, dependencies, success criteria.

### Conventions + research
- `.planning/codebase/CONVENTIONS.md` — logger pattern, no-decorative-docstring rule, PEP 604 types, `## Safety documentation` (Phase 3 append).
- `.planning/research/STACK.md` — pinned version policy; vitest/testing-library versions must align with Vite 5 + React 18 + TypeScript 5.3.
- `.planning/research/ARCHITECTURE.md` — single-process / clean-install constraints (no setuptools entry points; decorator-at-import is the registry pattern).

### Existing code (scout findings)
- `app/core/annotators.py` — 58 LoC; `BaseAnnotator` ABC + `DefaultAnnotator`. Target file for D-01 registry additions.
- `app/core/vcf_parser.py:58-84` — current annotator consumer (`annotator or DefaultAnnotator()`). Untouched by Phase 5 per D-01.
- `app/web/src/main.tsx:~295, :366` — inline `SymbolicDnaMap` and `FindingCards` to extract per D-08.
- `app/web/src/lib/utils.ts` — `cn` util, target of `utils.test.ts`.
- `app/web/src/types/api.ts` — `ExplainResponse` type used by FindingCards refusal tests.
- `tests/test_architectural_invariants.py` — reference style (stdlib-only, pathlib, substring asserts) for any source-level tests.
- `tests/test_01_02_upload.py` — reference style for TestClient usage and fixture patterns.

### Prior phase summaries (decision continuity)
- `.planning/phases/03-explanation-layer-hardening/03-01-SUMMARY.md` — exact `SYSTEM_PROMPT`, payload shape, architectural invariant comment.
- `.planning/phases/03-explanation-layer-hardening/03-02-SUMMARY.md` — `_FORBIDDEN_VERB_RE`, `_REFUSAL_PHRASES`, FindingCards three-way render (testing target for FindingCards.test.tsx).
- `.planning/phases/03-explanation-layer-hardening/03-VALIDATION.md` — Phase 3 Nyquist map; frontend UI-render gaps listed as manual-only, now closed by D-10 vitest plan.
- `.planning/phases/04-real-time-ux/` — Phase 4 polling + cache-control changes; DAL contract tests need to survive Phase 4 changes.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- **`BaseAnnotator` / `DefaultAnnotator`** (`app/core/annotators.py:5-58`): Complete ABC + default impl. Registry additions extend this file.
- **`tests/test_architectural_invariants.py`**: Establishes pathlib + substring-assertion convention for structural tests.
- **`tests/test_01_02_upload.py`**: Reference for TestClient + fixture patterns.
- **`cn` util** (`app/web/src/lib/utils.ts:4`): Three-line function, easiest vitest smoke.
- **`SymbolicDnaMap`** (inline in `main.tsx:~295`): Already receives `focusedChrom` + `onFocusedChromChange` props → click-to-filter wiring already exists, vitest just verifies.
- **`FindingCards`** (inline `main.tsx:366`): Three-way render (normal / advisory / refusal) from Phase 3 — test target for render branches + explain-button disabled state.
- **`.venv`** + `tests/__init__.py` + `conftest`-less pytest defaults: infrastructure is already warm.

### Established Patterns
- **File-per-subject tests**: All 10 existing test files name one module/behavior.
- **stdlib-preferred structural tests**: pathlib + substring beats subprocess + grep (see Phase 3 pathlib rationale).
- **Explicit over implicit**: Phase 1-3 choices (whitelist payloads, tuple-of-strings constants, decorator-at-import) — registry should match.
- **No silent failures**: Phase 3 made everything fail-loud (ValueError on duplicate, KeyError on missing). Registry follows.
- **Monolithic `main.tsx`**: Phases 1-4 kept components inline. D-08 breaks this pattern ONCE, localised to the two components that need isolated tests.

### Integration Points
- `app/core/annotators.py` gains registry; `vcf_parser.py:61` does NOT change in Phase 5 (stays `DefaultAnnotator()` direct).
- `app/web/src/main.tsx` loses `FindingCards` and `SymbolicDnaMap` function bodies (moved to components/), gains two imports.
- New repo-root `Makefile` + new `app/web/package.json` `test` script.
- New `requirements-dev.txt` at repo root (not inside `.venv`).
- `.gitignore`: confirm `coverage.xml` / `.pytest_cache/` / `node_modules/` already excluded (expected yes; auditor will verify).

</code_context>

<specifics>
## Specific Ideas

- `TestClient` from `fastapi.testclient` — already a transitive dep via fastapi; no new runtime import needed.
- Mock LiteLLM via `unittest.mock.patch("app.core.ai.litellm.completion", ...)` so explain tests run offline and pass in CI-like environments.
- For the gzip-truncation test (REQ-TEST-01 truncated `.vcf.gz`), use `pytest.fixture(tmp_path)` to create a real truncated gzip inline — don't commit binary fixtures.
- Vitest click-to-filter test uses `userEvent.click(screen.getByRole('button', { name: /chr 1/i }))` against the inline button per-chrom in SymbolicDnaMap.
- Keep the `make test` output uncolored / simple — CI readability > pretty.

</specifics>

<deferred>
## Deferred Ideas

- **Playwright / browser-mode vitest / MSW** — REQUIREMENTS.md §OOS explicitly excludes these.
- **Bundled ClinVar / dbSNP annotators** — V2-ANN-01/02.
- **Coverage reporting (pytest-cov, vitest coverage)** — nice to have, not required by TEST-01..06. Defer to Phase 6 polish or V2 if needed.
- **CI integration (GitHub Actions)** — delivery is single-command on user's machine (per PROJECT.md); CI is not a v1 requirement.
- **Ruff auto-fix as a pre-commit hook** — `ruff` lands in requirements-dev.txt but integration (hooks, editor config) is deferred. User runs it manually when they want.
- **Migrating `vcf_parser.py:61` to `get_annotator("default")`** — out of scope per D-01. Clean future migration once registry is proven.
- **Persistent disclaimer / Prometheus watermark / sample masking** — Phase 6 (UI-07, UI-08, UI-09).

</deferred>

---

*Phase: 05-pluggable-annotator-registry-test-suite*
*Context gathered: 2026-04-24*
