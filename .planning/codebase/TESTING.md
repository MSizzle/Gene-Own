# TESTING

Last updated: 2026-04-23

**There is no automated test suite in this repository.** No `tests/` directory, no `pytest`, no `vitest`, no `playwright`, no test config, no CI. This document describes (a) the manual verification pattern the code supports today, and (b) the recommended shape of a future test setup given the existing architecture.

---

## Current state

### Backend

- No `tests/` directory.
- No test dependencies in `requirements.txt`.
- No test runner configured.
- No `conftest.py` or fixtures.
- Coverage tooling: none.

Search confirmation: `find . -name "test_*.py" -o -name "*_test.py" -not -path "*/.venv/*"` returns nothing outside `.venv`.

### Frontend

- No tests under `app/web/`.
- No test runner configured in `package.json` (`scripts` only contains `dev`, `build`, `preview`).
- No test deps (`vitest`, `@testing-library/react`, `playwright`) installed.

### CI

- No `.github/`, no `.gitlab-ci.yml`, no CI config of any kind.
- The project is not currently a git repository (no `.git/` at repo root).

---

## How the code is verified today

1. **Manual run against `examples/sample.vcf`.** The fixture contains three records covering the deterministic high-impact logic:
   - `BRCA1` — `QUAL=99`, `FILTER=PASS`, `IMPACT=HIGH` → must be flagged high-impact.
   - `GENOWN_TEST` — `QUAL=12`, `FILTER=q10`, `IMPACT=LOW` → must NOT be flagged.
   - `CFTR` — `QUAL=64`, `FILTER=PASS`, `HIGH_IMPACT=true` → must be flagged (via INFO flag).

2. **Diagnostics endpoint** (`GET /api/diagnostics`) — doubles as a smoke test in the UI: renders Ollama connectivity, DuckDB stats, per-upload progress, and error cards.

3. **Presence of `app/data/helixarchive.duckdb` (~2.3 MB)** indicates the app has been run end-to-end locally at least once.

4. **Type-check at build time**: `tsc && vite build` (`app/web/package.json:7`) forces frontend type safety. `tsc --noEmit` is the de-facto frontend check.

### Manual smoke test (recommended before committing backend changes)

```bash
.venv/bin/python main.py &         # or: run in another terminal
sleep 1
curl -s http://127.0.0.1:3003/api/health | python -m json.tool
curl -s -F "file=@examples/sample.vcf" http://127.0.0.1:3003/api/uploads
sleep 2
curl -s http://127.0.0.1:3003/api/variants?limit=10 | python -m json.tool
curl -s http://127.0.0.1:3003/api/diagnostics | python -m json.tool
```

Expected after the ingest finishes:
- `/api/uploads` → 1 row, `status: "completed"`, `processed_variants: 3`, `high_impact_variants: 2`.
- `/api/variants` → 3 rows. Two flagged `is_high_impact: true` (BRCA1, CFTR).

---

## Recommended future test layout

When tests are added, they should mirror the existing module boundaries so each file has a clear owner.

### Proposed backend layout

```
tests/
├── conftest.py                  # tmp_path-backed DB_PATH override, sample VCF fixtures
├── unit/
│   ├── test_annotators.py       # DefaultAnnotator high-impact heuristics
│   ├── test_vcf_parser.py       # parse_vcf_line / parse_info / parse_filter edge cases
│   └── test_database.py         # schema init + insert/query round-trips (use in-memory DuckDB)
└── integration/
    ├── test_api_uploads.py      # POST /api/uploads with examples/sample.vcf
    ├── test_api_variants.py     # query filters, limit clamp, density aggregation
    └── test_api_diagnostics.py  # when Ollama is unreachable, endpoint still returns ok=False
```

Key testing tools to add to `requirements.txt`:

- `pytest>=8`
- `pytest-asyncio` (only if async tests are added)
- `httpx[cli]` already installed — can double as `TestClient` transport, but FastAPI's `TestClient` (from `fastapi.testclient`) is simpler.

### Override patterns

DuckDB path is a module-level constant (`app/core/config.py:8`). Unit/integration tests should redirect writes either by:

- `monkeypatch.setattr("app.core.config.DB_PATH", tmp_path / "test.duckdb")` **before** any import of `app.core.database`, or
- using DuckDB's `:memory:` identifier — requires a small refactor of `get_connection` to accept an override.

The second option is cleaner long-term. Consider making `DB_PATH` injectable via a `settings` object.

### Ollama mocking

`explain_variant` can be tested without Ollama by:

- Patching `app.core.ai.litellm.completion` with a `Mock` that returns the expected `{"choices": [{"message": {"content": "..."}}]}` shape.
- Patching `app.core.ai.ollama_status` to return `{"ok": False, "error": "test"}` for the offline-fallback path.

### Frontend tests

If frontend tests are added, Vitest + React Testing Library is the idiomatic fit for a Vite project. Priorities in order of value:

1. `Button` variants render expected classes.
2. `SymbolicDnaMap` produces the correct number of SVG `<circle>` nodes for a given density array (pure function of props).
3. `StatsStrip` computes the progress percentage correctly (edge: `total_variants = 0`).
4. E2E happy path (Playwright): upload → poll → see high-impact flag → request explanation (with Ollama mocked via MSW or a stub HTTP server).

---

## What the existing code does well for testability

- **Pure functions in `vcf_parser.py`** (`parse_vcf_line`, `parse_qual`, `parse_filter`, `parse_info`) — trivially unit-testable, no I/O.
- **`DefaultAnnotator` is stateless** and takes a dict in, returns a dict out — ideal for parametrised tests.
- **`build_variant_payload` in `ai.py`** is pure — easy to assert the exact fields that can leave the DB and reach the LLM (useful for a safety-contract test).
- **`rows_to_dicts`** is a narrow seam — easy to exercise against a fabricated cursor.

---

## What will be painful to test until refactored

- `DB_PATH` is resolved at import time from `config.py`. Pytest `tmp_path` overrides require either a module reload or indirection (make `DB_PATH` a callable or stash in a mutable settings object).
- `process_vcf_file` writes status rows via `update_upload_status` as a side effect — any integration test must either assert via a DB query or inject a fake status-writer.
- FastAPI handlers return plain `dict[str, Any]`. No pydantic models means snapshot/structure tests must be explicit per endpoint. (Or: add pydantic models and let the schema do the checking — a separate design decision.)
- Polling UI (`setInterval`) makes frontend tests flaky unless `vi.useFakeTimers()` is adopted early.

---

## Minimum bar before shipping a new feature (recommended)

Until a test suite exists, a reasonable checklist per change:

- [ ] `python -c "import app.core.vcf_parser, app.core.database, app.core.ai, app.api.routes"` still succeeds.
- [ ] App starts: `.venv/bin/python main.py` produces no errors in the first 2 seconds.
- [ ] `POST /api/uploads` with `examples/sample.vcf` still yields `status: completed` and 2 high-impact rows.
- [ ] `cd app/web && npm run build` still succeeds (covers `tsc` + `vite build`).
- [ ] Diagnostics endpoint still reports `ollama.ok: false` cleanly when Ollama is not running (critical for graceful degradation).
