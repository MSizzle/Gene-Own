# Stack Research — HelixArchive Fidelity Rebuild

**Domain:** Local-first VCF (Variant Call Format) research dashboard
**Researched:** 2026-04-23
**Confidence:** HIGH

Stack is **mandated** by `genown_initial_scope.md` §2 (FastAPI + DuckDB + LiteLLM → Ollama + React/Vite/TS/Tailwind/shadcn). This document does **not** re-litigate those choices; it pins precise 2026 versions, resolves the VCF-parser question that the scope doc deliberately left open, and answers the supporting-library + test-stack questions raised in the milestone context.

The overriding constraint is the **"clean venv → `pip install -r requirements.txt` → done"** rule from `.planning/PROJECT.md`. Any dependency that fails that test on a hobbyist's macOS or Linux laptop (no Xcode, no `build-essential`) is disqualified.

---

## TL;DR Recommendation

1. **VCF parser:** **Harden the hand-rolled parser.** Do **not** introduce `pysam` or `vcfpy`. See the decision matrix below — the blocker is the project's own Python 3.14 venv (`.planning/codebase/STACK.md:13`) and pysam has no cp314 wheels on PyPI. Adopting `vcfpy` transitively pulls pysam in and inherits the same problem.
2. **Pin DuckDB to `duckdb>=1.4,<2`** (LTS track — 1.4.4 LTS is current; 1.5.2 latest with cp314 wheels). Open **one connection per background ingest** and wrap the whole file in a single transaction (addresses the H2 rollback concern).
3. **Keep LiteLLM** but pin `litellm>=1.83,<2`. Use the `ollama_chat/<model>` prefix (not `ollama/<model>`) so LiteLLM hits Ollama's `/api/chat` endpoint, which is what `llama3` expects.
4. **Keep FastAPI `BackgroundTasks`** for the local single-user use case. Do **not** add Celery/ARQ/Redis — that breaks the single-command `python main.py` promise. The only upgrade worth making is moving the CPU-heavy parse loop into a `starlette.concurrency.run_in_threadpool` (or `asyncio.to_thread`) wrapper so it can't starve the event loop.
5. **Add a minimal test kit** now: `pytest` + `pytest-anyio` + FastAPI's `TestClient` on the backend, `vitest` (node env, no browser-mode) on the frontend. Defer Playwright to a later phase — the UI is mostly driven by the API, which `pytest` already covers.
6. **Skip pydantic migration for this milestone.** Adopting pydantic would be a 30-file refactor across untyped routes + hand-written TS types. Revisit only if response-shape drift actually bites.

---

## Recommended Stack — Pinned Versions

### Core Runtime

| Technology | Pin | Latest (2026-04-23) | Why this pin | Confidence |
|------------|-----|---------------------|--------------|------------|
| Python | `>=3.10,<3.15` | — | Scope §2 mandates 3.10+. Upper bound because **pysam has no cp314 wheels** (would force a source build). The repo's current `.venv` is 3.14.3, which is already over the pysam line but fine for everything else we're actually installing. | HIGH |
| FastAPI | `fastapi>=0.115,<1.0` | 0.136.1 | 0.115+ is where `BackgroundTasks` + `UploadFile` have stable behavior and pydantic-v2 is first-class. Don't pin to latest minor — FastAPI breaks at minor bumps occasionally. | HIGH |
| Uvicorn | `uvicorn[standard]>=0.30,<1.0` | 0.46.0 | `[standard]` pulls `httptools` + `uvloop` (uvloop unused on single-user localhost, but harmless). Current `>=0.27` in requirements.txt is fine; loosen to `>=0.30` to get the better shutdown semantics. | HIGH |
| DuckDB | `duckdb>=1.4,<2` | 1.5.2 | 1.4.x is the **LTS line** (1.4.4 LTS shipped Jan 2026). 1.5.2 has cp314 wheels on PyPI, confirmed. Pinning `>=1.4,<2` keeps us on supported releases and avoids the 1.5 breaking-change of dropping Python 3.9 (not a problem for us, but signals minor releases can break). | HIGH |
| LiteLLM | `litellm>=1.80,<2` | 1.83.12 | LiteLLM bumps versions almost daily; `>=1.80` pulls a stable Ollama adapter with the `ollama_chat/*` prefix. Pin `<2` because they've telegraphed a 2.0 with breaking changes to the completion signature. | MEDIUM (LiteLLM release cadence is chaotic — verify on install day) |
| httpx | `httpx>=0.27,<1.0` | 0.28.1 (1.0.dev3 is pre-release) | 0.27+ has the stable `ASGITransport` we need for the test suite. Avoid `httpx==1.0.dev*` — still pre-release as of April 2026. | HIGH |
| python-multipart | `python-multipart>=0.0.9` | — | FastAPI requires it for `UploadFile`. No reason to bump. | HIGH |

### Frontend (already in place — keep)

| Package | Pin | Why |
|---------|-----|-----|
| `react`, `react-dom` | `^18.2.0` (current) | React 19 is GA but shadcn/ui examples, tailwind-animate plugin, and existing `main.tsx` use 18 patterns. Not worth upgrading for a fidelity rebuild. |
| `vite` | `^5.x` (current) | Vite 6 is released but shadcn generators still target 5. Keep. |
| `typescript` | `^5.3` (current) | Strict mode is already on. No reason to bump. |
| `tailwindcss` | `^3.4` (current) | **Do NOT jump to Tailwind 4**. The shadcn generator output and the existing `tailwind.config.ts` are v3-shaped; v4 uses a different config model and would force a rewrite of every generated component. |
| `lucide-react` | `^0.468` (current) | Fine. |
| `class-variance-authority` | **remove** | Listed but unused (`CONCERNS.md:M7`). Drop it; shadcn's `Button` component can be added back with `cva` when it's actually used. |

### Dev / Test Additions

| Package | Pin | Purpose | Why |
|---------|-----|---------|-----|
| `pytest` | `pytest>=8,<9` | Python test runner | Still the only serious option. |
| `pytest-anyio` | `pytest-anyio>=0.0.0` (or `anyio[trio]>=4`) | Async test backend | FastAPI's own docs recommend `anyio` over `pytest-asyncio` for TestClient + `httpx.AsyncClient`. |
| `httpx` | (already core) | In-process API calls from tests | `TestClient` (sync) covers 90% of routes; `AsyncClient(transport=ASGITransport(app=app))` handles the async paths. |
| `ruff` | `ruff>=0.5` | Linter + formatter (replaces black + flake8 + isort) | One tool, no config debate. Optional but cheap. |
| `vitest` | `vitest>=2,<4` | Frontend unit runner | Shares Vite config; node env (not browser) keeps it pure-JS and dependency-light. |
| `@testing-library/react` | `^16` | Component rendering helpers | Standard with Vitest. |
| `jsdom` | `^25` | DOM shim for Vitest node env | Lighter than browser-mode Playwright, fine for this UI's complexity. |

**Explicitly deferred:** Playwright, browser-mode Vitest, MSW. The UI is a thin polling dashboard over the API; once API tests are solid, adding browser E2E is a later-phase decision.

---

## VCF Parser Decision — The Central Question

### Context

- Scope §3A says *"Use `pysam` or `vcfpy`"*.
- As-built code hand-rolls a VCF parser in `app/core/vcf_parser.py` (~30 lines, tab-split, first 8 columns, `.vcf.gz` supported via `gzip`). `.planning/codebase/STACK.md:45` flags this deviation; `CONCERNS.md:M3` lists the known gaps (symbolic ALTs, multi-sample dropped).
- The deviation was **deliberate** per `CONCERNS.md` "Intentional design choices": *"kept out to avoid C-extension build headaches on the target (hobbyist) audience."*

### Decision Matrix

| Criterion | `pysam` 0.23.3 | `vcfpy` 0.14.2 | Hand-rolled (hardened) |
|-----------|----------------|----------------|-------------------------|
| **Cold `pip install` on Python 3.14 (current `.venv`)** | **FAILS** — no cp314 wheels, falls back to source build, needs `gcc`/`make`/`zlib-dev` | **FAILS** — transitively requires pysam; same source-build path | PASSES — stdlib only |
| **Cold install on Python 3.10–3.13 macOS** | Works (arm64 + x86_64 wheels exist) | Works (wheels exist, pulls pysam wheel) | Works |
| **Cold install on Linux manylinux2_28** | Works | Works | Works |
| **Cold install on Alpine / musl** | Works (musllinux_1_2 wheels) | Works (pulls pysam musl wheel) | Works |
| **Cold install if user has no compiler toolchain** | Fails on 3.14, works on 3.10–3.13 | Fails on 3.14, works on 3.10–3.13 | Always works |
| **Symbolic ALT (`<DEL>`, `<INS>`, `<DUP>`) decoding** | Full HTSlib support | Full support, structured `Record` model | Current: stored verbatim. Hardened: explicit handling + annotator pass |
| **Multi-sample FORMAT columns** | Full | Full, typed `Call` objects | Current: dropped. Hardened: straightforward extension (columns 10+ → JSON) |
| **BCF (binary) support** | Yes | Yes (via pysam) | No — explicitly out of scope per `PROJECT.md` |
| **INFO/FORMAT type coercion (Integer, Float, Flag, Character, String)** | Full, per-field typed | Full, per-field typed | Current: strings only. Hardened: ~40 lines of type coercion against header's `##INFO=<...>` definitions |
| **QUAL / FILTER / header metadata** | Full | Full, structured header model | Current: partial. Hardened: trivial addition |
| **Memory profile on 10M-variant VCF** | Streaming via HTSlib | Streaming iterator | Streaming (line-by-line, already works) |
| **Dependency surface** | +1 dep, C-extension | +2 deps (vcfpy + pysam), C-extension | Zero new deps |
| **Wheel-size impact on `app/data/`, `.venv`** | ~7 MB per platform | +1 MB (tiny) on top of pysam | 0 bytes |
| **Risk if a future Python release drops before wheels catch up** | **RELIVE the 3.14 problem every ~12 months** (already happened with 3.12 per issue #1330) | Same, inherited | None |

### Recommendation: **Harden the hand-rolled parser**

**Why:**

1. **The scope's single mandatory constraint that forces this call is "clean `pip install` on a hobbyist machine."** Both `pysam` and `vcfpy` violate it on the project's current Python version. That's a full-stop blocker, not a tradeoff.
2. The repo's `.venv` is already 3.14.3. Telling the user to downgrade Python to get a dependency to install is exactly the friction the scope's hobbyist framing rules out.
3. This is a **historical recurring problem**, not a one-time gap: pysam issue #1330 (3.12), #1364 (3.14). Expect to hit it again at 3.15, 3.16. Adopting the dep means adopting the upgrade treadmill.
4. The gaps flagged in `CONCERNS.md:M3` (symbolic ALTs, multi-sample, INFO typing) are **~150 lines of additional parser code, not an architectural problem.** The cost of hardening is less than the cost of one failed hobbyist install.
5. Scope §3A says *"Use `pysam` or `vcfpy`"* — this is a **means-to-an-end** instruction (read VCF files correctly), not an acceptance criterion. Meeting the end-goal with stdlib is scope-aligned when stdlib suffices. Document the deviation in `PROJECT.md` → Key Decisions.
6. The one genuine feature the current parser lacks that the libs give for free — **BCF** — is explicitly out-of-scope (`PROJECT.md` → Out of Scope).

**What "hardened" means (roadmap input, not implementation):**

- Parse `##INFO=<...>`, `##FORMAT=<...>`, `##FILTER=<...>`, `##contig=<...>` header lines into a typed registry. Use it to coerce INFO values to the declared type (`Integer`, `Float`, `Flag`, `Character`, `String`).
- Handle symbolic ALT alleles (`<DEL>`, `<INS>`, `<DUP>`, `<INV>`, `<CNV>`, breakends) — store them verbatim in `alt`, flag `is_symbolic=True` so the annotator + UI can branch.
- Multi-sample: capture columns 10+ as a JSON `samples` column in DuckDB; expose per-sample GT/GQ/DP in finding cards for multi-sample files.
- QUAL parsing already tolerant (`.` → `None`); add a parse-warnings counter that surfaces in the Diagnostics tab.
- Each batch wrapped in a `BEGIN/COMMIT/ROLLBACK` (addresses `CONCERNS.md:H2`).
- Parser unit tests with canned inputs (`.vcf`, `.vcf.gz`, symbolic ALT, multi-sample, malformed line mid-stream).

**When to revisit this decision:**

- If BCF support becomes required (it's explicitly out-of-scope today).
- If the project's delivery model changes from `python main.py` to a packaged installer (e.g. PyInstaller, uv tool install) — at that point, C-extension deps are invisible to the end user and the argument flips toward `pysam`.
- If `pysam` starts shipping cp314/cp315 wheels day-one and maintains a rolling-wheel policy. (Watch [pysam issue #1364](https://github.com/pysam-developers/pysam/issues/1364).)

**Confidence: HIGH** — the install-failure mode is directly verifiable (check PyPI wheel matrix for cp314), and the feature-gap delta between hand-rolled and `vcfpy` is bounded and implementable in-scope.

---

## LiteLLM → Ollama Integration — Prescriptive Pattern

### Pin + call pattern

```python
# requirements.txt
litellm>=1.80,<2

# app/core/ai.py (shape only)
from litellm import completion

resp = completion(
    model="ollama_chat/llama3",          # NOTE: ollama_chat, not ollama
    messages=[
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",   "content": f"<variant>{json.dumps(payload)}</variant>"},
    ],
    api_base="http://localhost:11434",   # keep explicit; do NOT rely on env
    temperature=0.2,
    timeout=60,
)
```

### Key decisions

| Question | Answer | Rationale |
|----------|--------|-----------|
| `ollama/<model>` vs. `ollama_chat/<model>`? | **`ollama_chat/<model>`** | `ollama/*` hits `/api/generate` (legacy completion). `ollama_chat/*` hits `/api/chat`, which matches the `messages=[...]` shape we're sending and is what `llama3` and newer models expect. LiteLLM docs call this out explicitly. |
| `api_base` — env var or explicit? | **Explicit** | The current code already uses `os.getenv` for model name; keep `api_base` hard-pinned to `http://localhost:11434` in `config.py`. Loopback-only is a **safety constraint**, not a config knob. |
| `litellm.completion` vs. the `ollama` python client? | **Stay on `litellm`** | Scope §3B mandates it, and LiteLLM's abstraction is what keeps the door open for future provider swaps (e.g. `lmstudio/*`, `llamacpp/*`) without rewriting the call site. |
| `timeout` | **60s** | llama3 first-token latency on a cold CPU is 10–30s on a laptop. Current code sets no timeout; add one to prevent a hung Ollama from wedging the endpoint. |
| Lazy import of `litellm`? | **Keep** | `litellm` is a slow import (~500ms); the existing lazy-import pattern in `app/core/ai.py:29-49` is correct and should be preserved. |
| Prompt injection hardening | Wrap payload in a fixed delimiter, serialize as JSON (`json.dumps(..., ensure_ascii=True)`). | Addresses `CONCERNS.md:H4`. |

**Confidence: HIGH** on the interface (LiteLLM docs are explicit). **MEDIUM** on the version pin — LiteLLM bumps daily; verify on install day that `1.83.12` (or whatever is current) hasn't changed the completion signature.

---

## FastAPI BackgroundTasks vs. Alternatives

### The question

The milestone context asks whether `BackgroundTasks` is still the right primitive for a long-running streaming VCF ingest, or whether we should move to Celery / ARQ / anyio task groups / fastapi-utils.

### Answer: **Stay on `BackgroundTasks`, with one hardening change.**

| Option | Verdict | Reasoning |
|--------|---------|-----------|
| **FastAPI `BackgroundTasks`** (current) | **KEEP** | It's in-process, requires zero extra infra, survives `python main.py`. The real criticism ("blocks the event loop for long tasks") applies to *sync* work; our ingest is mostly I/O (DuckDB inserts + file reads) which releases the GIL. |
| `asyncio.create_task` | Not worth it | Same reach as `BackgroundTasks` but loses the FastAPI lifecycle hook. `BackgroundTasks` is a thin wrapper around this anyway. |
| `anyio` task groups | Overkill here | Task groups shine for *structured concurrency* (spawning children that cancel together). We have a single top-level task per upload; no children to manage. |
| `fastapi-utils` `@repeat_every` | Wrong shape | Designed for cron-like recurring tasks, not one-off per-request work. |
| ARQ (Redis-backed async queue) | **Reject** | Requires a Redis server. Breaks `python main.py` single-command delivery. Also breaks loopback-only (user would need to run two processes). |
| Celery | **Reject** | Same reasons as ARQ, worse. Also pulls in 5+ transitive deps. |
| RQ | **Reject** | Same Redis constraint. |
| **`starlette.concurrency.run_in_threadpool`** wrapper around the parse loop | **ADD** | The one gap: current parser is sync Python in an async context. Wrapping `process_vcf_file` in `run_in_threadpool` (or calling it via `asyncio.to_thread`) ensures the event loop stays responsive during a multi-minute parse on a 10M-variant file. Zero new deps. |

**Roadmap input:** In the background-task route handler, replace the direct call with `await run_in_threadpool(process_vcf_file, upload_id, path)`. Document this in `CONVENTIONS.md`.

**Confidence: HIGH.**

---

## DuckDB — Streaming Ingest + Concurrent Reads

### Key 1.4/1.5 gotchas relevant to this project

| Concern | Recommendation |
|---------|----------------|
| **Single writer, many readers** in embedded mode | DuckDB allows multiple read connections but one writer per file. For HelixArchive (one ingest background task at a time; multiple polling read queries) this is fine. Pattern: open one dedicated connection inside `process_vcf_file`, use `con.cursor()` for read queries from the polling routes. The `app/core/database.py` module currently opens a fresh connection per call — this actually works on DuckDB 1.4+ because of its improved concurrency story, but it's wasteful. |
| **Concurrency deadlocks under FastAPI stress** (cited in a DuckDB GitHub discussion) | Not a problem here — we have one user, one ingest at a time. But: don't share a single `con` across threads without a lock. DuckDB connections are **not** thread-safe; use `con.cursor()` for per-thread handles. |
| **Transactional ingest** | DuckDB supports BEGIN/COMMIT/ROLLBACK on a connection. Wrap `process_vcf_file` in an explicit transaction so a mid-stream parse error rolls the whole file back (fixes `CONCERNS.md:H2`). Don't rely on batch-level commits. |
| **Python 3.14** | DuckDB 1.5.2 ships cp314 wheels; confirmed on PyPI. Unlike pysam, this is not a blocker. |
| **Schema migrations** | DuckDB has `ALTER TABLE` for simple changes. For this project, the agreed fix for `CONCERNS.md:M1` is a `schema_meta(version INT)` table + a clear "move DB aside" error on mismatch. Don't introduce Alembic — overkill. |

**Pin:** `duckdb>=1.4,<2`. 1.4.4 is current LTS; 1.5.2 is latest. Either works. Prefer **`>=1.4.4`** to stay on the LTS track with its longer support window.

**Confidence: HIGH.**

---

## Testing Stack — Minimum Viable

### Backend

```python
# requirements-dev.txt (new file)
pytest>=8,<9
pytest-anyio       # or: anyio[trio]>=4 for test backend
httpx>=0.27,<1     # already in core, listed for clarity
```

**Minimum test set** (feeds the `Active → minimal test suite` item in `PROJECT.md`):

1. `tests/test_vcf_parser.py` — parse canned `.vcf` fixtures (simple, gzip, symbolic ALT, multi-sample, malformed mid-stream). Assert row counts + specific field coercion.
2. `tests/test_database.py` — schema creation idempotency, `get_variant(variant_id)` lookup (the new function that fixes `CONCERNS.md:H1`), transactional rollback on ingest failure.
3. `tests/test_api.py` — `TestClient`-based: `GET /api/health`, `POST /api/uploads` with a tiny fixture, `GET /api/variants`, `GET /api/variants/{id}/explain` (mock `explain_variant` to avoid Ollama dep in tests).
4. `tests/test_annotators.py` — `DefaultAnnotator` returns expected INFO fields; `BaseAnnotator` contract enforced.

**Deliberately out of scope:** Ollama integration tests (requires external process), performance tests, multi-worker concurrency tests.

### Frontend

```json
// app/web/package.json → devDependencies
"vitest": "^2.1.0",
"@testing-library/react": "^16.0.0",
"@testing-library/jest-dom": "^6.5.0",
"jsdom": "^25.0.0"
```

**Minimum test set:**

1. `src/__tests__/utils.test.ts` — the `cn` helper from `lib/utils.ts` (one test, literally three lines, but it lights up the whole pipeline).
2. `src/__tests__/DensityMap.test.tsx` — renders with empty bins, renders with sample bins, highlights the bin with the highest count.
3. `src/__tests__/FindingCard.test.tsx` — renders variant fields, click-to-explain posts to mocked `/api/variants/{id}/explain`.

**Deliberately out of scope for this milestone:** Playwright, browser-mode Vitest, MSW. Every additional tool competes for the "minimal safety net" framing of this milestone — once API-level coverage is good, the UI is a thin projection and the bulk of bugs will surface there.

**Confidence: HIGH.**

---

## Pydantic Adoption — Cost/Benefit

**Recommendation: defer.**

| Argument for adopting pydantic | Argument against |
|--------------------------------|------------------|
| Response-shape drift is a documented risk (`CONCERNS.md:L4`) | Current TS types (`app/web/src/types/api.ts`) are ~40 lines; drift is **visible** in the UI immediately because the app is single-user. Not silent. |
| OpenAPI + codegen removes the hand-maintained TS types | Codegen introduces a build-time step (`npm run generate-api`) — a new failure mode in the "clean checkout → `python main.py`" promise. |
| pydantic gives automatic 422 validation on inputs | Only input we take is `UploadFile` + two query params (`limit`, `offset`). Validating those manually is a 4-line change. |
| Future-proof for ClinVar/SNPedia annotators | Those are explicitly out-of-scope per `PROJECT.md`. |

**When to revisit:** the moment a second client (CLI, another UI) needs to consume the API, or the moment a field rename breaks the frontend silently. Until then, the plain-dict responses match the app's complexity.

If adopted later, the path is: `pydantic>=2.10,<3` + `pydantic-settings>=2.5` (replaces the `os.getenv` pattern in `config.py`) + a `npm run generate-api` step using `openapi-typescript` against FastAPI's `/openapi.json`. Not a one-line change — budget ~1 day.

**Confidence: HIGH** on the deferral. **MEDIUM** on the future migration path (`openapi-typescript` vs. `@hey-api/openapi-ts` — both work in April 2026; pick the one with the smaller config surface).

---

## Updated `requirements.txt` (Prescriptive)

```
# Core — already present, version bumps only
fastapi>=0.115,<1.0
uvicorn[standard]>=0.30,<1.0
duckdb>=1.4,<2
httpx>=0.27,<1.0
litellm>=1.80,<2
python-multipart>=0.0.9
```

**No additions to core.** The intentional choice is to keep the install surface identical to today's `requirements.txt` — just with tighter upper bounds and the LTS-track DuckDB.

## New `requirements-dev.txt`

```
pytest>=8,<9
pytest-anyio
ruff>=0.5           # optional but trivial to add
```

## `app/web/package.json` changes

- **Remove:** `class-variance-authority` (unused; `CONCERNS.md:M7`).
- **Add (devDependencies):** `vitest ^2.1`, `@testing-library/react ^16`, `@testing-library/jest-dom ^6.5`, `jsdom ^25`.
- **Keep everything else** at current pins (React 18, Vite 5, Tailwind 3).

---

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| `pysam` | No cp314 wheels on PyPI (blocked for this project's venv); C-extension build fails on compiler-less hobbyist machines; ~7 MB per platform | Hand-rolled parser (hardened per roadmap) |
| `vcfpy` | Transitively depends on `pysam` — inherits every install problem without adding independent wheels | Hand-rolled parser |
| `PyVCF` / `pyvcf3` | Unmaintained since ~2021; known bugs parsing modern VCFv4.3 headers; not a real option in 2026 | Hand-rolled parser |
| `sqlalchemy` | Overkill for 2 tables; DuckDB has its own Python API | DuckDB's `duckdb.connect(...)` + parameterized SQL |
| `alembic` | Overkill for 2 tables; user is expected to wipe the DB file on schema-breaking changes | Lightweight `schema_meta` version table |
| `celery`, `rq`, `arq` | Require external broker (Redis) → breaks loopback-only + single-command delivery | FastAPI `BackgroundTasks` + `run_in_threadpool` |
| `ollama` python client (direct) | Scope §3B mandates LiteLLM; direct client loses provider-swap portability | `litellm.completion` with `ollama_chat/*` prefix |
| `react-query` / `swr` | Would replace the 3-second polling loop with a more robust fetch pattern, but adds a dependency + state-management shift for marginal gain on a single-user tool | Native `fetch` + `AbortController` + `setInterval` (current approach, hardened) |
| `redux`, `zustand`, `jotai` | No shared state problem here | React `useState` + `useEffect` (current) |
| `tailwindcss@4` | v4 has a new config model; the existing `tailwind.config.ts` and every shadcn-generated component target v3 | Tailwind 3.4.x |
| `playwright` (in this milestone) | Adds a 150 MB browser install + a second CI lane for a UI that's 95% covered by API tests | `vitest` + jsdom |
| `pydantic` (in this milestone) | 30-file refactor + build-time codegen step for drift protection that the single-user UI surfaces immediately anyway | Plain dicts, revisit later |

---

## Stack Patterns by Variant

**If the user is on Python 3.10–3.13 with a working compiler toolchain:**
- The `pysam` install *would* succeed from wheels. Recommendation still stands (hardened parser) — consistency across supported Python versions trumps opportunistic wheel availability.

**If the user wants BCF support:**
- Recommendation flips to `pysam`. But: document the install-toolchain requirement explicitly in the README and drop Python 3.14 from supported versions.

**If the project moves to a packaged installer (PyInstaller, `uv tool install`, Docker):**
- Recommendation flips to `pysam`. Wheels are fetched once at build time; end users never run `pip install`. This is a future-milestone question.

**If multi-sample VCFs become the primary workload:**
- Recommendation still stands — multi-sample is ~40 lines of additional code in the hand-rolled parser. The parser scales with clear cases, not with library surface area.

---

## Version Compatibility

| Package A | Compatible With | Notes |
|-----------|-----------------|-------|
| `fastapi>=0.115` | `pydantic>=2.10` | If/when pydantic is adopted, FastAPI 0.115+ targets v2. Don't mix v1. |
| `duckdb>=1.4` | Python 3.10–3.14 | 1.5.x dropped Python 3.9. 1.4.x still supports 3.9. Not relevant to us but worth knowing if a user downgrades their venv. |
| `litellm>=1.80` | `httpx>=0.27` | LiteLLM uses httpx internally; conflicts possible with `httpx==1.0.dev*`. Pin `httpx<1.0`. |
| `vitest^2` | `vite^5` | Vitest 2 and 3 both work with Vite 5; Vitest 3 is current but 2 is a safer pin for a codebase we're not actively maintaining CI for. |
| `pytest^8` | `python>=3.10` | Matches scope requirement. |

---

## Sources

- [pysam PyPI page](https://pypi.org/project/pysam/) — confirmed 0.23.3 is latest, wheels for cp38–cp313, no cp314 (HIGH confidence)
- [pysam issue #1364 — Python 3.14 wheel support](https://github.com/pysam-developers/pysam/issues/1364) — open issue confirming 3.14 is not yet supported (HIGH)
- [pysam issue #1330 — 3.12 build-wheel failures](https://github.com/pysam-developers/pysam/issues/1330) — historical evidence that the wheel-lag problem recurs at each Python release (HIGH)
- [vcfpy PyPI page](https://pypi.org/project/vcfpy/) — 0.14.2 released Oct 2025, supports Python 3.10–3.13 (HIGH)
- [vcfpy installation docs](https://vcfpy.readthedocs.io/en/stable/installation.html) — confirms pysam hard dependency (HIGH)
- [vcfpy PyPI dependency metadata + Snyk advisor](https://snyk.io/advisor/python/vcfpy) — confirmed `pysam>=0.10.0` is a declared install_requires (HIGH)
- [DuckDB PyPI page](https://pypi.org/project/duckdb/) — 1.5.2 latest (April 13, 2026), cp314 wheels present (HIGH)
- [DuckDB 1.5.0 release notes](https://duckdb.org/2026/03/09/announcing-duckdb-150) — dropped Python 3.9, confirmed LTS cadence (HIGH)
- [DuckDB 1.4.4 LTS release notes](https://duckdb.org/2026/01/26/announcing-duckdb-144) — 1.4.x LTS line details (HIGH)
- [DuckDB concurrency discussion #13719](https://github.com/duckdb/duckdb/discussions/13719) — FastAPI + DuckDB concurrency caveats (MEDIUM — forum post, applicable to our single-user case)
- [LiteLLM PyPI page](https://pypi.org/project/litellm/) — 1.83.12 current as of April 23, 2026 (HIGH)
- [LiteLLM Ollama docs](https://docs.litellm.ai/docs/providers/ollama) — confirms `ollama_chat/*` prefix for `/api/chat` routing, `api_base` parameter shape (HIGH)
- [FastAPI PyPI page](https://pypi.org/project/fastapi/) — 0.136.1 current (HIGH)
- [FastAPI BackgroundTasks docs](https://fastapi.tiangolo.com/tutorial/background-tasks/) — scope and limitations (HIGH)
- [FastAPI async tests docs](https://fastapi.tiangolo.com/advanced/async-tests/) — confirms `anyio` + `httpx.AsyncClient(transport=ASGITransport(app))` as the official async test pattern (HIGH)
- [Uvicorn PyPI page](https://pypi.org/project/uvicorn/) — 0.46.0 current (HIGH)
- [httpx PyPI page](https://pypi.org/project/httpx/) — 0.28.1 latest stable, 1.0 still in dev (HIGH)
- [pydantic PyPI page](https://pypi.org/project/pydantic/) — 2.13.3 latest (HIGH)
- Codebase map at `.planning/codebase/STACK.md`, `.planning/codebase/CONCERNS.md` — as-built state and known gaps (HIGH — first-party)
- `genown_initial_scope.md` — authoritative scope (HIGH)

---

*Stack research for: local-first VCF research dashboard (HelixArchive fidelity rebuild)*
*Researched: 2026-04-23*
