# Phase 5: Pluggable Annotator Registry + Test Suite — Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in 05-CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-04-24
**Phase:** 05-pluggable-annotator-registry-test-suite
**Areas discussed:** (consolidated — user deferred to recommendations)

---

## Gray Areas Surfaced

| Option | Description | Selected |
|--------|-------------|----------|
| Registry API shape | Where `@register` lives, duplicate behavior, discovery mechanism | ✓ (D-01..D-04) |
| Test organization + scope | One file per subject vs per REQ category; bug-fix policy | ✓ (D-05..D-07) |
| vitest setup + component extraction | Extract components vs test inline; jsdom vs happy-dom | ✓ (D-08..D-10) |
| Single-command test runner | Makefile vs npm script vs shell | ✓ (D-11..D-12) |

**User's choice:** "I don't really understand this, but I trust your recommendations. Recommend what will be helpful and minimal as a V1."

**Notes:** All four gray areas resolved via Claude's Discretion under a minimal-V1 bias. Trigger: user signalled trust + preference for terse recommendation over decision-fatigue questions. Saved as persistent feedback memory so future gsd-discuss-phase invocations bias toward consolidated recommendations on pure implementation mechanics.

---

## Claude's Discretion

- D-01: Registry added to existing `app/core/annotators.py` (not a new file).
- D-02: Duplicate names raise `ValueError` (fail-loud per REQ-TEST-04).
- D-03: Decorator-at-import registration (no file scanning).
- D-04: `get_annotator("unknown")` raises `KeyError` with known-names list.
- D-05: One test file per subject (parser_edge_cases, dal, routes_api, annotators_registry).
- D-06: pytest + TestClient + mock litellm.completion — offline-capable.
- D-07: Tests that reveal implementation bugs → ESCALATE, open decimal phase 5.1.
- D-08: Extract `FindingCards` and `SymbolicDnaMap` to `app/web/src/components/`.
- D-09: Vitest + jsdom + `@testing-library/react` + `@testing-library/user-event`.
- D-10: Three vitest test files (utils, SymbolicDnaMap, FindingCards).
- D-11: Repo-root `Makefile` with `make test` target.
- D-12: `app/web/package.json` gains `"test": "vitest run"`.
- D-13: `requirements-dev.txt` with pytest, pytest-anyio, ruff.
- D-14: Frontend devDeps additions for vitest + testing-library stack.

## Deferred Ideas

- Playwright / browser-mode vitest / MSW (OOS).
- Bundled ClinVar / dbSNP annotators (V2-ANN-01/02).
- Coverage reporting (defer to Phase 6 polish or V2).
- CI integration / GitHub Actions (not a v1 delivery target).
- Ruff pre-commit hook integration (defer; manual for now).
- Migrating `vcf_parser.py:61` to `get_annotator("default")` (Phase 6+).
