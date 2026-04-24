---
phase: 05-pluggable-annotator-registry-test-suite
plan: "02"
subsystem: annotator-registry
tags: [annotators, registry, pytest, tdd, test-isolation]
dependency_graph:
  requires:
    - 05-01 (pytest infrastructure — requirements-dev.txt, Makefile)
  provides:
    - app/core/annotators.py: ANNOTATORS dict + register decorator + get_annotator factory
    - tests/test_annotators_registry.py: 7 TEST-04 tests
    - tests/conftest.py: autouse registry-reset fixture
  affects:
    - 05-03 (frontend vitest — unblocked; conftest.py pattern established)
    - 05-04 (any remaining backend tests — conftest.py isolation available)
    - vcf_parser.py: NOT affected (DefaultAnnotator() call-site preserved)
tech_stack:
  added: []
  patterns:
    - "Decorator-at-import registry (D-03): @register('name') applied to DefaultAnnotator at class definition site"
    - "Fail-loud duplicate rejection (D-02): ValueError on second @register with same name"
    - "Explicit KeyError with known-names listing (D-04): get_annotator raises on unknown name"
    - "conftest.py importlib.reload() pattern for registry isolation (Pitfall 1 mitigation)"
    - "TDD RED/GREEN cycle: failing test committed before implementation"
key_files:
  created:
    - tests/test_annotators_registry.py
    - tests/conftest.py
  modified:
    - app/core/annotators.py
decisions:
  - "ANNOTATORS dict defined before BaseAnnotator to avoid forward-ref issues; string literal 'BaseAnnotator' in type hints"
  - "importlib.reload() in conftest autouse fixture: clears module cache so @register side-effects from one test don't persist to the next"
  - "vcf_parser.py:61 DefaultAnnotator() call-site intentionally untouched — D-01 constraint honored"
  - "TDD RED phase committed separately (1de4320) before GREEN implementation (1e50775) — gate compliance verifiable in git log"
metrics:
  duration: "~2 min"
  completed: "2026-04-24"
  tasks_completed: 2
  files_created: 2
  files_modified: 1
requirements_satisfied:
  - TEST-04
---

# Phase 05 Plan 02: Annotator Registry + TEST-04 Suite Summary

Single-sentence: Name-addressable annotator registry wired into `app/core/annotators.py` with fail-loud duplicate detection and a 7-test pytest suite isolated by an `importlib.reload()` autouse fixture.

## What Was Built

### app/core/annotators.py (extended)

Three additions prepended before `BaseAnnotator`:

- **`ANNOTATORS: dict[str, type["BaseAnnotator"]] = {}`** — module-level registry dict (D-01).
- **`register(name: str)`** — decorator factory; raises `ValueError("Annotator already registered: {name}")` on duplicate (D-02). Applied to `DefaultAnnotator` via `@register("default")` (D-03).
- **`get_annotator(name: str) -> BaseAnnotator`** — factory that instantiates by name; raises `KeyError(f"Unknown annotator: {name!r}. Known: {known}")` listing all registered names on failure (D-04).

`DefaultAnnotator` class body and all `BaseAnnotator` code are byte-identical to pre-plan state. `vcf_parser.py:61` (`annotator = annotator or DefaultAnnotator()`) is untouched.

### tests/conftest.py (new)

`reset_annotator_registry` fixture with `autouse=True` — runs before every test in the suite:
1. Calls `ANNOTATORS.clear()` to purge any entries from prior tests.
2. Calls `importlib.reload(_ann_module)` to re-execute module-level code (re-registering `DefaultAnnotator` via `@register("default")` and resetting the dict to a clean one-entry state).
3. Yields (test runs).
4. Calls `ANNOTATORS.clear()` again on teardown.

This prevents cross-test contamination from ad-hoc `@register` calls inside test functions (Pitfall 1 from 05-RESEARCH.md; T-05-05 threat mitigation).

### tests/test_annotators_registry.py (new — 7 tests, all pass)

| Test | Behavior Covered |
|------|-----------------|
| `test_annotators_module_defines_registry` | Source-level assertion: ANNOTATORS dict + register + get_annotator present |
| `test_base_annotator_is_abstract` | `BaseAnnotator()` raises `TypeError` |
| `test_default_annotator_roundtrip` | `DefaultAnnotator().annotate()` returns gene/impact/is_high_impact |
| `test_register_adds_class_to_annotators` | `@register("test_reg_add")` mutates `ANNOTATORS` dict |
| `test_get_annotator_returns_instance` | `get_annotator("default")` returns `BaseAnnotator` instance |
| `test_duplicate_registration_raises` | Second `@register("dup_test")` raises `ValueError` matching message |
| `test_get_annotator_unknown_raises_key_error_with_message` | `get_annotator("no_such_...")` raises `KeyError` matching "Unknown annotator" |

## TDD Gate Compliance

| Gate | Commit | Message |
|------|--------|---------|
| RED (test) | 1de4320 | `test(05-02): add failing tests for annotator registry (TDD RED)` |
| GREEN (feat) | 1e50775 | `feat(05-02): extend annotators.py with pluggable registry (TDD GREEN)` |
| REFACTOR | — | Not needed — implementation was clean on first pass |

## Verification Results

All plan-level verification gates passed:

1. `.venv/bin/python -m pytest tests/test_annotators_registry.py -v` → 7 passed
2. `grep "ANNOTATORS: dict" app/core/annotators.py` → match
3. `grep "@register" app/core/annotators.py` → `@register("default")` on DefaultAnnotator
4. `grep "DefaultAnnotator()" app/core/vcf_parser.py` → original call-site present (untouched)
5. `grep "autouse=True" tests/conftest.py` → match
6. Full suite: 80 tests, 0 failures, 0 regressions

## Deviations from Plan

None — plan executed exactly as written. All code blocks from the plan's `<action>` sections are present verbatim. No Phase 1-4 bugs were discovered during test execution (no `pytest.xfail` escalations needed).

## Known Stubs

None.

## Threat Flags

No new network endpoints, auth paths, file access patterns, or schema changes introduced. All STRIDE mitigations from the plan's threat register are implemented:

| Threat | Mitigation | Test |
|--------|-----------|------|
| T-05-01: duplicate name silently overwrites | `register()` raises `ValueError` | `test_duplicate_registration_raises` |
| T-05-05: registry state leaks between tests | `conftest.py` autouse clear+reload | all 7 tests |
| T-05-06: `get_annotator` returns None silently | raises `KeyError` with known-names message | `test_get_annotator_unknown_raises_key_error_with_message` |

## Self-Check: PASSED

| Item | Status |
|------|--------|
| app/core/annotators.py | FOUND |
| tests/test_annotators_registry.py | FOUND |
| tests/conftest.py | FOUND |
| commit 1de4320 (TDD RED) | FOUND |
| commit 1e50775 (TDD GREEN) | FOUND |
| commit c682bf1 (Task 2) | FOUND |
