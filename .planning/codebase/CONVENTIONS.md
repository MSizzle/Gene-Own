# CONVENTIONS

Last updated: 2026-04-23

No linters, formatters, or type-checkers are configured in the repo. The conventions below are what the existing code actually does — follow these when extending.

---

## Python

### Style & formatting (observed)

- **Four-space indentation**, no tabs.
- **Double-quoted strings** throughout (`"processing"`, `"llama3"`). Single quotes would be out of place.
- **Line length** is typically ≤ 100 chars. A few inline SQL strings run longer — acceptable.
- **Two blank lines between top-level definitions** (PEP 8) — followed consistently across `app/core/*`.
- **One module-level docstring per package** (`app/__init__.py`, `app/core/__init__.py`, `app/api/__init__.py`) stating the package's role in one sentence.
- **No per-function docstrings** except the class docstrings in `annotators.py`. Don't add decorative docstrings; match the existing minimalism.

### Imports

- **Standard library first, then third-party, then local** with blank lines between groups.
- **Local imports use absolute paths** rooted at the `app` package: `from app.core.ai import explain_variant`. No relative imports.
- **Lazy imports** are used where a dependency may be absent. See `app/core/ai.py:29-31` (`import litellm` inside `explain_variant`) and `app/core/ai.py:74` (`import httpx` inside `ollama_status`). This pattern exists so the API keeps working if an optional dep is missing — preserve it when adding LLM/HTTP calls.

### Typing

- **PEP 604 union syntax**: `str | None`, `dict[str, Any] | None`, `list[str]`. No `Optional[...]` or `Union[...]`.
- **Generic builtins**: `dict[str, Any]`, `list[dict[str, Any]]` (Python 3.9+ style). No `typing.Dict`/`typing.List`.
- **Function signatures typed consistently**; return types always annotated, including `-> None`.
- Keyword-only arguments are used where ambiguity is possible — note the `*` in `update_upload_status` (`app/core/database.py:83-92`) and `query_variants` (`app/core/database.py:185-190`). Use the same pattern for helpers with several optional flags.

### Naming

- `snake_case` for functions, variables, modules.
- `PascalCase` for classes (`BaseAnnotator`, `DefaultAnnotator`, `VCFParseError`).
- `UPPER_SNAKE` for module-level constants (`DEFAULT_OLLAMA_MODEL`, `SYSTEM_PROMPT`, `RESEARCH_DISCLAIMER`).
- **Private helpers** use a leading underscore (`DefaultAnnotator._first_value`, `._is_high_impact`). Don't export them.

### Error handling

- **Raise narrow custom exceptions for domain errors**. Example: `VCFParseError` in `app/core/vcf_parser.py:10-11`.
- **Re-raise with `from`** to preserve causality: `raise RuntimeError(...) from exc` (`app/core/ai.py:30-31`, `app/core/vcf_parser.py:105`).
- **Catch broadly only at orchestration boundaries**. `process_vcf_file` catches `Exception` but only to persist a `failed` upload row and re-raise (`app/core/vcf_parser.py:61-73`). Don't swallow exceptions elsewhere.
- **Map exceptions to HTTP at the API layer**, not inside core modules:
  - `HTTPException(400, ...)` for bad request (missing/invalid filename) — `app/api/routes.py:36-38`.
  - `HTTPException(404, ...)` for missing resource — `app/api/routes.py:60-61`, `:88-89`.
  - `HTTPException(503, str(exc))` for LLM failure — `app/api/routes.py:93-95`.
- **`ollama_status()` never raises** — it returns `{ok: False, error: str(exc)}` so the diagnostics endpoint always succeeds (`app/core/ai.py:72-93`). Follow this pattern for any "liveness probe" helper.

### Database patterns

- **One connection per call** via `get_connection()` context manager — don't hold connections across requests.
- **Parameterised SQL only** (`?` placeholders). Never string-format user input into SQL. The dynamic `UPDATE` in `app/core/database.py:83-118` assembles **column names** from a fixed whitelist, never from user input.
- **Reads return `list[dict[str, Any]]`** via `rows_to_dicts(con)` (`app/core/database.py:10-12`). Use this helper — don't reinvent the row-dict mapping.
- **JSON columns** are stored as `JSON` and cast inline with `?::JSON` (`app/core/database.py:147-153`). Serialize with `json.dumps(..., sort_keys=True)` for stable comparison.

### Configuration

- **Centralize in `app/core/config.py`**. Never hardcode paths, URLs, or model names in feature code.
- **Reach env vars through `os.getenv("NAME", default)`**. No dotenv loader. Current only override: `HELIXARCHIVE_OLLAMA_MODEL`.

### FastAPI usage

- **Return plain `dict[str, Any]`** — no pydantic models in this codebase. Keys are snake_case.
- **Use `BackgroundTasks`** for jobs that outlive the request but fit in-process (current: VCF ingest).
- **Defensive input bounds**: `limit = min(max(limit, 1), 500)` (`app/api/routes.py:74-77`). Apply the same pattern to any new paginated endpoint.

---

## TypeScript / React

### File layout

- **`main.tsx` is intentionally monolithic** — all feature components live there. Extract into new files only when the component is reused in multiple places (the existing `Button` is the only extracted primitive).
- **Shared helpers** go under `src/lib/` (e.g. `utils.ts`).
- **API types** live in `src/types/api.ts` and mirror FastAPI JSON shapes. When you change a backend endpoint, update this file in the same commit.

### Style

- **Double-quoted strings**, 2-space indentation, trailing commas where multi-line.
- **Semicolons** at statement ends.
- **Function components as plain `function`** declarations at module scope (`function App() { … }`); no arrow-function aliasing.

### React patterns

- **Hooks**: `React.useState`, `React.useEffect`, `React.useCallback`. Imports from the `React` default namespace rather than named destructures (e.g. `React.useState`, not `import { useState }`). Match this style.
- **State lives in the root `App`** and is passed down as props. No context, no state library.
- **Polling via `setInterval`** with cleanup in `useEffect` return (`main.tsx:40-44`). 3-second cadence is the project default.
- **Fetches use the global `fetch`** with same-origin relative paths (`/api/...`). No axios, no SWR.

### Styling

- **Tailwind utility classes inline on JSX**, plus a handful of custom classes in `styles.css` (`.tab-button`, `.metric`, `.metric-label`).
- **Theme tokens** are HSL CSS variables declared in `styles.css` and referenced via `tailwind.config.ts`. Change the palette in one place.
- **Use the `cn(...)` helper** (`app/web/src/lib/utils.ts`) when composing conditional class strings. Don't hand-merge class lists.
- **shadcn-style variants** via plain TS literal unions (see `Button` at `app/web/src/components/ui/button.tsx`). `class-variance-authority` is installed but unused — keep the simpler literal-union pattern for now.

### Accessibility conventions

- **Icons get `aria-hidden`** because adjacent text carries meaning (`main.tsx:83`, `:93`, `:97`, `:99`, `:299`).
- **The file input is `sr-only` inside a `<label>`** so the visible element is clickable but the input is accessible (`main.tsx:94`).
- **SVG has `role="img"` + `aria-label`** for non-decorative content (`main.tsx:235`).

### Error surfacing

- Fetch failures are not retried. For the "explain" POST, failure is shown inline in the card via the `explanations` map (`main.tsx:64-72`). For polling fetches, failures silently leave state unchanged — acceptable for a local tool.

---

## API & Data Contracts

- **API paths are `/api/<resource>`** and return JSON with a top-level key matching the resource (`{uploads: [...]}`, `{variants: [...]}`, `{density: [...]}`, etc.).
- **Error responses** use FastAPI's standard `{detail: "..."}` body with a matching status code.
- **Disclaimer** is attached to `/api/health` and `/api/variants/<id>/explain` responses as a top-level `disclaimer` field.
- **Status enums** are free-form strings: `"queued" | "processing" | "completed" | "failed"` (defined by the TS type at `app/web/src/types/api.ts:4`). Keep the set narrow — a new status requires updates in both Python and TS.

---

## Commit & workflow hygiene (observed)

- No git history in this working tree (**the project is not a git repo** — `git status` would fail from the project root).
- `.gitignore` already excludes runtime artifacts. Don't commit `.duckdb`, `.duckdb.wal`, `uploads/`, `dist/`, or `node_modules/`.
- The Prometheus branding watermark required by the user's global CLAUDE.md is **not yet present** in `main.tsx` — noted in CONCERNS.md.

---

## Things to avoid

- **Do not introduce pydantic models** without a migration plan — endpoints currently rely on plain dicts and client-side TS types.
- **Do not add an ORM.** The DAL is small and hand-rolled; an ORM would fight DuckDB's analytic idioms (e.g. `floor(pos / 1000000)`).
- **Do not add cloud dependencies.** The local-only invariant is a product requirement. If a future phase genuinely needs it, surface it as an explicit decision in PLAN.md rather than silently adding a client library.
- **Do not introduce `async def` in `app/core/*`.** DuckDB and LiteLLM are synchronous. FastAPI handlers can stay `def` — FastAPI will run them in a threadpool.
- **Do not skip the VCF streaming pattern** (`iter_vcf_records` + `batch_size`). Loading the whole file into memory breaks the large-file guarantee.

---

## Safety documentation

- **Temperature is a reproducibility knob, not a safety knob.** Low temperature makes the model more deterministic-within-weights; it does not reduce hallucination rate meaningfully (66% → 66.5% per *Impact of Temperature on Clinical LLM Output*, PMC 2025 — https://pmc.ncbi.nlm.nih.gov/articles/PMC11731902/). Safety comes from prompt engineering, payload allow-lists, delimiter enforcement, and output filtering. A code-review comment like "lowered temp to 0 for safety" is a code-smell — flag it in review.
- **The LLM prompt payload is a security boundary.** `app/core/ai.py::build_variant_payload` returns exactly the fields enumerated in REQ AI-01 (`chrom, pos, ref, alt, gene, consequence, qual, filter, impact_flags`). Any additional field requires a REQ amendment, not a code change.
- **The `<variant>…</variant>` delimiters are advisory, not cryptographic.** JSON does not escape `<` or `>`, so a malicious INFO value CAN embed a fake `</variant>` tag. The system prompt's RULE 1 instructs the model to treat the FIRST `<variant>` as open and the LAST `</variant>` as close; defense-in-depth is the output-verb filter (`_scan_for_forbidden_verbs`, plan 03-02) and refusal fallback (`_detect_refusal`, plan 03-02) in `app/core/ai.py`, not the delimiters themselves.
