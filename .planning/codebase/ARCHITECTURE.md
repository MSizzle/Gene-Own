# ARCHITECTURE

Last updated: 2026-04-23

HelixArchive is a single-process, local-only web app built around a deliberate separation between a **Truth Layer** (deterministic VCF parsing + DuckDB storage) and an **Explanation Layer** (local Ollama LLM via LiteLLM). The FastAPI process serves both the JSON API and the pre-built React SPA.

---

## High-Level Pattern

**Layered monolith, single process, local-only.**

```
┌────────────────────────────────────────────────────────────┐
│                      Browser (React SPA)                    │
│   app/web/src/main.tsx  →  fetch("/api/...")                │
└───────────────────────────────▲────────────────────────────┘
                                │ HTTP (same-origin in prod,
                                │        Vite proxy in dev)
┌───────────────────────────────┴────────────────────────────┐
│                   FastAPI app (main.py)                     │
│   ┌───────────────────────────────────────────────────┐    │
│   │ API layer      app/api/routes.py                  │    │
│   │   - request validation (FastAPI + typing)         │    │
│   │   - schedules BackgroundTasks                     │    │
│   │   - returns dict → JSON                           │    │
│   └───────────────┬───────────────────┬───────────────┘    │
│                   │                   │                    │
│   ┌───────────────▼───────────────┐  ┌▼──────────────────┐ │
│   │ Truth Layer                   │  │ Explanation Layer │ │
│   │  vcf_parser.py  (streaming)   │  │  ai.py            │ │
│   │  annotators.py  (pluggable)   │  │  build_payload    │ │
│   │  database.py    (DuckDB DAL)  │  │  litellm → Ollama │ │
│   └───────────────┬───────────────┘  └──────────┬────────┘ │
│                   │                             │          │
│   ┌───────────────▼────────────────────┐  ┌─────▼────────┐ │
│   │   DuckDB file                      │  │ httpx        │ │
│   │   app/data/helixarchive.duckdb     │  │ GET /api/tags│ │
│   └────────────────────────────────────┘  └─────┬────────┘ │
│                                                 │          │
│         app/data/uploads/<id>_<file>.vcf        │          │
└─────────────────────────────────────────────────┼──────────┘
                                                  │
                                        Ollama (localhost:11434)
```

Static SPA assets are mounted at `/` when `app/web/dist` exists, so the browser and the API share the same origin in production (`main.py:41-42`).

---

## Layers & Boundaries

### 1. Entry point — `main.py`

- `create_app()` builds the `FastAPI` instance with a `lifespan` context manager that calls `initialize_database()` on startup (`main.py:17-21`).
- Registers CORS for the Vite dev server only (`main.py:31-37`).
- Mounts the JSON router under `/api` (`main.py:39`).
- Mounts the built React bundle at `/` with `html=True` so unknown routes fall through to `index.html` (SPA-friendly) (`main.py:41-42`).
- `uvicorn.run("main:app", host="127.0.0.1", port=3003)` in the `__main__` block — loopback only, no reload.

### 2. API layer — `app/api/routes.py`

Thin FastAPI handlers. Each handler:

- Validates using FastAPI's native typing/injection (no pydantic models are defined — endpoints return `dict[str, Any]`).
- Delegates to `app.core.*` helpers for real work.
- Raises `HTTPException` with human-readable `detail` for known errors (404, 400, 503).
- Pins `limit` to `[1, 500]` defensively (`app/api/routes.py:75`).
- Adds every upload job to `BackgroundTasks` so the HTTP response returns immediately while `process_vcf_file` runs (`app/api/routes.py:48`).

### 3. Truth Layer — `app/core/{vcf_parser,annotators,database}.py`

- **`vcf_parser.process_vcf_file`** orchestrates ingest: iterate records → annotate → batch-insert (default 1000 rows) → update job status (`app/core/vcf_parser.py:14-73`). On exception, marks the upload `failed` with a human-readable `next_steps` string and re-raises.
- **`vcf_parser.iter_vcf_records`** streams the file line-by-line, using `gzip.open` for `.vcf.gz` (`app/core/vcf_parser.py:76-93`). Enforces presence of the `#CHROM` header before any record. The whole file is never loaded into memory.
- **`annotators.BaseAnnotator` / `DefaultAnnotator`** provides a pluggable annotation interface per the scope. The default implementation computes `is_high_impact` from a combination of INFO keys, PASS filter + high QUAL, and explicit `HIGH_IMPACT` flags (`app/core/annotators.py:41-58`).
- **`database`** is the data-access layer. Every function opens its own short-lived connection (`get_connection` context manager, `app/core/database.py:15-22`). No ORM. Queries are written inline as parameterised SQL strings.

### 4. Explanation Layer — `app/core/ai.py`

- `explain_variant(variant, model)` — converts a variant row to a compact payload via `build_variant_payload` and calls `litellm.completion(model="ollama/<name>", api_base=…)` with a strict system prompt and temperature 0.2.
- `ollama_status()` — probes `GET /api/tags` with a 2.5s timeout and returns either `{ok: True, models: [...]}` or `{ok: False, error: "..."}`.
- `select_ollama_model` / `select_model_from_names` — best-effort model pick (exact → `llama3*`/`llama*` prefix → first available).

Importantly, this layer **does not mutate state**. It reads one variant dict, returns a string explanation. All side effects happen in the Truth Layer.

### 5. Frontend — `app/web/src/main.tsx`

A single-file React app (~375 lines) with `App`, `Overview`, `StatsStrip`, `Metric`, `SymbolicDnaMap`, `FindingCards`, and `DiagnosticsView`. State is local to `App` (tabs, uploads, variants, density, diagnostics, selected upload, uploading, explanations). Polling refresh: `setInterval(refresh, 3000)` (`main.tsx:42`).

The `SymbolicDnaMap` component renders a hand-drawn SVG of variant density per chromosome (non-literal visualization, as required by the spec) (`main.tsx:221-262`).

---

## Request Flows

### A. VCF ingest (background)

1. Browser submits `POST /api/uploads` (multipart/form-data).
2. `routes.upload_vcf` validates extension, creates `upload_id = uuid4()`, writes the file to `app/data/uploads/<upload_id>_<name>` via `shutil.copyfileobj`.
3. Inserts an `uploads` row with status `queued` (`create_upload`).
4. Enqueues `process_vcf_file(upload_id, destination)` as a FastAPI `BackgroundTask`.
5. Response returns immediately with `{upload_id, filename, status: "queued"}`.
6. `process_vcf_file` updates status → `processing`, streams the VCF, annotates, batch-inserts 1000 rows at a time, updates progress counters. On EOF, status → `completed`. On exception, status → `failed` with error/next-steps.
7. The browser polls `/api/uploads` every 3s and observes the state transitions.

### B. Variant query (interactive)

1. Browser polls `GET /api/variants?upload_id=…&high_impact_only=false&limit=80`.
2. `routes.variants` calls `query_variants`, which issues a single DuckDB query and orders by `is_high_impact DESC, qual DESC NULLS LAST, chrom, pos` (`app/core/database.py:185-213`).
3. Returns `{variants: [...]}`.

### C. Local AI explanation

1. Browser submits `POST /api/variants/<id>/explain`.
2. `routes.explain` loads up to 500 variants and finds the matching `variant_id` (see CONCERNS.md for scaling issue).
3. Calls `explain_variant(row)` — LiteLLM → Ollama chat.
4. Returns `{explanation, disclaimer}`.

### D. Diagnostics

1. `GET /api/diagnostics` aggregates: `ollama_status()`, `storage_stats()`, `list_uploads()`, and derives `errors[]` from uploads with status `failed`.
2. Browser renders Ollama badge, DuckDB size/counts, per-upload progress bars, and error cards with "What went wrong" + "Next steps".

---

## Key Abstractions

| Abstraction | Purpose | Where |
| --- | --- | --- |
| `BaseAnnotator` ABC | Plug in richer annotation sources (future ClinVar/SNPedia) without touching the parser. | `app/core/annotators.py:5-11` |
| `get_connection()` | Single place to manage DuckDB connection lifecycle; also lazily creates `app/data/` dirs. | `app/core/database.py:15-22` |
| `rows_to_dicts(con)` | Shared helper to turn any DuckDB cursor into `list[dict]`. | `app/core/database.py:10-12` |
| `build_variant_payload(variant)` | Whitelists exactly which fields can leave the DB and reach the LLM. | `app/core/ai.py:15-24` |
| `iter_vcf_records(file_path)` | Streaming generator — decouples file format concerns from DB insertion. | `app/core/vcf_parser.py:76-93` |
| `update_upload_status(...)` | Dynamically assembles `UPDATE uploads SET …` based on kwargs supplied — the one mutation path for upload state. | `app/core/database.py:83-118` |

---

## Cross-cutting Concerns

- **Disclaimer propagation.** `RESEARCH_DISCLAIMER` is defined once in `app/core/config.py` and surfaced in (a) the AI system prompt (`app/core/ai.py:11`), (b) the `/api/health` payload, (c) the `/api/variants/<id>/explain` payload, and (d) the footer of the React SPA (`app/web/src/main.tsx:8`, `:143-145`). Any change to wording should be made in one place on the backend and mirrored in the constant in `main.tsx:8`.
- **Local-only invariant.** The only outbound HTTP is `localhost:11434`. There is no config switch to change this — deliberate, per the scope.
- **Error handling boundary.** Truth-Layer functions raise exceptions (`VCFParseError`, DuckDB errors). `process_vcf_file` catches them and materialises them as DB rows so the UI can show them. The API layer maps specific failures to HTTP status codes (400/404/503).

---

## Entry Points

| Role | File | Symbol |
| --- | --- | --- |
| Python start | `main.py` | `uvicorn.run("main:app", ...)` (`main.py:50-51`) |
| ASGI factory | `main.py` | `app = create_app()` (`main.py:47`) |
| DB bootstrap | `main.py` → `app/core/database.py` | `initialize_database()` (called in `lifespan`) |
| API routes | `app/api/routes.py` | `router` |
| VCF ingest worker | `app/core/vcf_parser.py` | `process_vcf_file(upload_id, path)` |
| LLM entry | `app/core/ai.py` | `explain_variant(variant)` |
| Frontend mount | `app/web/src/main.tsx` | `ReactDOM.createRoot(...).render(<App />)` (`main.tsx:371-375`) |
| Frontend dev server | `app/web/vite.config.ts` | `vite --host 127.0.0.1` on port 5173 |

---

## What this architecture does well — and where it strains

- ✅ **Streaming ingest**: VCFs never materialise in memory; safe for large files (bounded only by the DB row count).
- ✅ **Deterministic-first**: all decisions about `is_high_impact` are made in Python with explicit rules before the LLM sees anything.
- ✅ **Provider-agnostic AI**: LiteLLM means swapping Ollama for another local provider is a one-line change in `ai.py`.
- ⚠️ **No pydantic request/response models**: endpoints return `dict[str, Any]`, so the OpenAPI schema is mostly empty and the TS types in `app/web/src/types/api.ts` are duplicated by hand.
- ⚠️ **Explain-by-scan**: `routes.explain` loads 500 variants to find one (`app/api/routes.py:85-97`). See CONCERNS.md — needs a `get_variant(variant_id)` helper.
- ⚠️ **Background tasks tied to the request lifecycle**: FastAPI `BackgroundTasks` run in the same process. For larger files this competes with API latency. Long term: move to a worker queue, but overkill for a local tool today.
