# INTEGRATIONS

Last updated: 2026-04-23

HelixArchive is intentionally local-first. There are **no cloud APIs, no telemetry, no auth providers, no webhooks, no external databases**. The only "integration" is a loopback call to Ollama running on the same machine. This document catalogs what the app talks to and where.

---

## Integration Inventory

| # | Integration | Type | Endpoint | Direction | Authentication | Called from |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | **DuckDB** (embedded) | File-based analytic DB | `app/data/helixarchive.duckdb` | In-process | None (local file) | `app/core/database.py` |
| 2 | **Ollama** | Local HTTP service | `http://localhost:11434` | Outbound | None | `app/core/ai.py` |
| 3 | **Browser ↔ API** | HTTP | `http://127.0.0.1:3003/api/*` | Inbound | None (CORS allowlist) | `app/web/src/main.tsx`, `app/api/routes.py` |
| 4 | **Local filesystem** | File I/O | `app/data/uploads/` | In-process | None | `app/api/routes.py:44-47` |

Everything else the initial scope hinted at (ClinVar, SNPedia, external gene annotators) is explicitly **not implemented**. `annotators.py` only reads values that were already in the VCF `INFO` column (`app/core/annotators.py:13-30`).

---

## 1. DuckDB (embedded database)

- **Client**: `duckdb` Python package (>=0.10.0).
- **File**: `app/data/helixarchive.duckdb` (plus `.duckdb.wal` during writes).
- **Connection pattern**: short-lived connections via a context manager — open, query, close — no pool, no global singleton.

```python
# app/core/database.py:15-22
@contextmanager
def get_connection() -> Iterator[duckdb.DuckDBPyConnection]:
    ensure_local_storage()
    con = duckdb.connect(str(DB_PATH))
    try:
        yield con
    finally:
        con.close()
```

### Schema

- `uploads(upload_id PK, filename, status, total_variants, processed_variants, high_impact_variants, error_message, next_steps, created_at, completed_at)` — `app/core/database.py:28-43`
- `variants(variant_id PK, upload_id, chrom, pos, record_id, ref, alt, qual, filter, gene, impact, is_high_impact, info_json, created_at)` — `app/core/database.py:44-63`
- Index `variants_upload_idx` on `variants(upload_id)` — `app/core/database.py:64-68`

### Writes

- `create_upload` — `INSERT` with status=`queued` (`app/core/database.py:72-80`).
- `update_upload_status` — dynamically assembled `UPDATE uploads SET … WHERE upload_id = ?` (`app/core/database.py:83-118`). Sets `completed_at = now()` when status becomes `completed` or `failed`.
- `insert_variants` — batched `executemany` with JSON cast (`info_json` column) — `app/core/database.py:121-154`.

### Reads

- `list_uploads`, `get_upload`, `query_variants`, `variant_density`, `storage_stats` — all of them call `rows_to_dicts(con)` (`app/core/database.py:10-12`) which zips `con.description` with `fetchall()`.

### Known behaviours & risks

- **No migrations framework.** Schema drift will require manual ALTERs. `CREATE TABLE IF NOT EXISTS` will silently skip if a table exists with a different shape.
- **No transaction boundaries.** Each helper opens/closes its own connection, so a failure mid-ingest leaves partial rows in `variants` (the `process_vcf_file` path catches the exception and marks the upload `failed` but does not roll back inserted batches — see `app/core/vcf_parser.py:61-73`).
- **Concurrent write risk.** Long-running FastAPI `BackgroundTasks` can contend with interactive read queries. DuckDB handles concurrent readers but serializes writers.

---

## 2. Ollama (local LLM server)

- **Base URL**: `http://localhost:11434` (hardcoded, `app/core/config.py:10`).
- **Default model**: `llama3` (override via `HELIXARCHIVE_OLLAMA_MODEL` env var).
- **Client**: `litellm.completion(...)` with `model=f"ollama/{selected_model}"` — `app/core/ai.py:35-49`.
- **Status probe**: `httpx.get("/api/tags", timeout=2.5)` — `app/core/ai.py:72-93`.

### Calls made

| Call | When | File |
| --- | --- | --- |
| `GET /api/tags` | Whenever the diagnostics endpoint or `explain_variant` wants to know which models are available | `app/core/ai.py:76` |
| `POST /api/chat` (via LiteLLM) | `POST /api/variants/{id}/explain` | `app/core/ai.py:35-49` |

### Model selection logic (`app/core/ai.py:53-105`)

1. If Ollama is unreachable, fall back to the preferred model name and let LiteLLM error.
2. If the preferred model is present in `GET /api/tags`, use it.
3. Otherwise, prefer the first model whose name starts with `llama3` or `llama`.
4. Otherwise, pick the first available model, else the preferred string.

### Prompt contract

System prompt (`app/core/ai.py:6-12`) enforces research-only framing and bans medical diagnosis language. The user message packs only these fields: `gene`, `chromosome`, `position`, `reference`, `alteration`, `quality`, `impact_tag` — see `build_variant_payload` (`app/core/ai.py:15-24`). Temperature is set to `0.2` for reproducibility.

### Error handling

Any exception during `explain_variant` is converted to HTTP 503 with the stringified exception as `detail` (`app/api/routes.py:85-96`). If LiteLLM is not installed, a `RuntimeError` is raised at the import-time guard in `app/core/ai.py:30-31`.

### Safety guarantees

- No external HTTP client is configured, so even if a prompt tried to exfiltrate data there is no egress path from `explain_variant`.
- `litellm` is imported lazily inside `explain_variant` so that the rest of the API keeps working even if the package is missing.

---

## 3. Browser ↔ API

### Endpoints (FastAPI)

All prefixed by `/api` (`main.py:39`). Defined in `app/api/routes.py`:

| Method | Path | Purpose | Returns |
| --- | --- | --- | --- |
| GET | `/api/health` | Liveness + disclaimer | `{ok, disclaimer}` |
| POST | `/api/uploads` | Accept `.vcf` / `.vcf.gz`, schedule background ingest | `{upload_id, filename, status}` |
| GET | `/api/uploads` | List ingest jobs | `{uploads: [...]}` |
| GET | `/api/uploads/{upload_id}` | Single ingest job | `{upload: {...}}` |
| GET | `/api/variants` | Query variants (`upload_id?`, `high_impact_only?`, `limit?`) | `{variants: [...]}` |
| GET | `/api/density` | Megabase-bin density for the symbolic DNA map | `{density: [...]}` |
| POST | `/api/variants/{variant_id}/explain` | Generate local LLM summary | `{explanation, disclaimer}` |
| GET | `/api/diagnostics` | Ollama status + DuckDB stats + error log | `{ollama, storage, uploads, errors}` |

### CORS

`main.py:31-37` allows only `http://localhost:5173` and `http://127.0.0.1:5173` (the Vite dev server). Production serving is same-origin (built React mounted at `/`), so CORS is only needed in dev.

### Frontend fetch patterns

`app/web/src/main.tsx:20-44` issues four parallel `fetch` calls every 3 seconds (`uploads`, `variants`, `density`, `diagnostics`) using `Promise.all`. There is no retry/backoff, no abort controller, and no request caching. On dev the requests hit Vite's `/api` proxy; on prod they are same-origin to FastAPI.

---

## 4. Local filesystem

Uploaded VCFs are streamed to `app/data/uploads/{upload_id}_{sanitized_filename}`:

```python
# app/api/routes.py:44-47
with destination.open("wb") as handle:
    shutil.copyfileobj(file.file, handle)
```

`Path(file.filename).name` is used to strip any directory components (`app/api/routes.py:41`), which prevents trivial path-traversal. Files are never deleted automatically — `uploads/` grows unbounded until the user clears it manually.

---

## Auth, Webhooks, Secrets

- **Auth**: None. The service binds to loopback only and trusts the local user.
- **Webhooks**: None inbound or outbound.
- **Secrets**: None required — Ollama is unauthenticated, DuckDB is a local file. `HELIXARCHIVE_OLLAMA_MODEL` is the only runtime knob.

Any future remote integration (e.g. ClinVar REST, SNPedia, cloud LLMs) would be a significant architectural shift and should trigger a fresh security review — the current codebase has no HTTP egress path other than the `localhost:11434` calls.
