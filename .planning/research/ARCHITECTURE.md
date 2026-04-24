# Architecture Research

**Domain:** Local-first, single-process VCF research dashboard with deterministic truth layer + local-LLM explanation layer
**Researched:** 2026-04-23
**Confidence:** HIGH on structural verdicts; MEDIUM on operational thresholds (file size, row counts where each pattern breaks)

This document researches the **canonical 2026 patterns** for the seven architectural questions raised in the milestone, then renders an explicit verdict and build-order for the HelixArchive fidelity rebuild. It is not a redesign — the scaffolding (Truth Layer vs. Explanation Layer, DuckDB DAL, BackgroundTask ingest, SPA mount) is already scope-aligned per `.planning/codebase/ARCHITECTURE.md`. The research goal is to validate where it holds and identify the 2–3 highest-leverage hardening moves.

---

## Standard Architecture

### The canonical shape for a local-first analytics dashboard (2026)

For a **single-user, loopback-bound, single-process** app with a deterministic ingest pipeline and an optional local LLM, the canonical 2026 shape is:

```
┌─────────────────────────────────────────────────────────────────────┐
│                         Browser SPA (React/Vite)                     │
│                                                                      │
│   fetch("/api/...")     EventSource("/api/uploads/{id}/events")     │
└─────────────────────────────┬──────────────────┬────────────────────┘
                              │                  │
                              │ (JSON REST)      │ (SSE, long-lived)
                              │                  │
┌─────────────────────────────┴──────────────────┴────────────────────┐
│                  FastAPI / Starlette (single process)                │
│                                                                      │
│  ┌──────────────────────┐    ┌─────────────────────────────────┐    │
│  │ API layer            │    │ StaticFiles("/") → dist/         │    │
│  │ - REST handlers      │    │ (prod: same-origin, no CORS)     │    │
│  │ - SSE streams        │    │ (dev: Vite proxies /api → :3003) │    │
│  │ - schedules jobs     │    └─────────────────────────────────┘    │
│  └──────────┬───────────┘                                           │
│             │                                                        │
│  ┌──────────▼─────────────────────────────────────────────┐         │
│  │ Job Manager (in-process)                               │         │
│  │ - lifespan-owned anyio TaskGroup OR worker loop        │         │
│  │ - job state lives in DuckDB, not memory                │         │
│  │ - emits events to per-job SSE broadcast                │         │
│  └──────────┬──────────────────────────────┬───────────────┘        │
│             │                              │                        │
│  ┌──────────▼──────────────┐    ┌──────────▼──────────────┐        │
│  │  Truth Layer             │    │  Explanation Layer       │        │
│  │  ingest → annotate → DAL │    │  (stateless, read-only   │        │
│  │  [authoritative writes]  │    │   against truth layer)   │        │
│  └──────────┬──────────────┘    └──────────┬──────────────┘        │
│             │                              │                        │
└─────────────┼──────────────────────────────┼────────────────────────┘
              │                              │
   ┌──────────▼──────────────┐   ┌───────────▼────────────┐
   │  DuckDB file (canon.)    │   │  Ollama (localhost:    │
   │  + uploads/ (raw arts)   │   │  11434, LiteLLM)       │
   │  (separate lifecycles)   │   │                         │
   └─────────────────────────┘   └────────────────────────┘
```

**The shape we already have** matches this in seven of seven boxes. The differences are quality-of-implementation, not structure:

| Canonical element | HelixArchive today | Gap |
|---|---|---|
| Single-process FastAPI + SPA mount | ✓ `main.py:41-42` | None |
| Truth / Explanation separation | ✓ `app/core/{vcf_parser,annotators,database}.py` vs `app/core/ai.py` | None |
| DAL via short-lived connections | ✓ `get_connection()` context manager | One connection per *batch* blocks transactional integrity → see Pattern 2 |
| Background ingest | ✓ `BackgroundTasks` | Works for MVP; breaks on multi-GB files and survives no crash → see Pattern 1 |
| Same-origin in prod, proxy in dev | ✓ + CORS | CORS is redundant with proxy — a pure-proxy setup is cleaner → see Pattern 3 |
| Progress updates | Polling every 3s | Honest today; SSE is a ≤50-LoC upgrade with real benefits → see Pattern 4 |
| Pluggable annotators | ✓ `BaseAnnotator` ABC | No registry or wiring; ClinVar-drop-in requires plumbing → see Pattern 5 |
| Separate raw-artifact vs. canonical store | Partial — uploads/ never cleaned | Lifecycles are entangled → see Pattern 6 |

### Component Responsibilities

| Component | Responsibility | Canonical 2026 implementation |
|-----------|----------------|-------------------------------|
| **Truth Layer** (`vcf_parser`, `annotators`, `database`) | All authoritative writes. Deterministic. Knows nothing about the LLM. | Streaming generator → batch insert inside a single transaction → DAL with explicit `get_*` / `query_*` / `insert_*` helpers; no ORM |
| **Explanation Layer** (`ai`) | Read-only consumer of Truth Layer outputs. Produces strings. Never mutates. | Provider-agnostic wrapper (LiteLLM) with a delimited, injection-hardened prompt; lazy-imported so missing deps degrade gracefully |
| **Job Manager** (implicit today) | Owns lifecycle of long-running ingest. State persisted in DB, not memory. | `anyio` task group scoped to app lifespan + DB-backed job table. `BackgroundTasks` as a fallback for tiny jobs only. |
| **API layer** (`routes.py`) | Thin. Validates input, delegates, maps exceptions to HTTP, streams SSE when long-lived. | FastAPI handlers + `sse-starlette` for progress; pydantic models for typed contracts (future) |
| **SPA mount** (`main.py`) | Serves built React bundle at `/` same-origin in prod; CORS exists *only* for the dev port. | `StaticFiles(html=True)` at `/`; `/api/*` routes registered before the mount so they aren't shadowed |
| **Raw artifact store** (`app/data/uploads/`) | Short-lived durable copy of the bytes the user uploaded. Deleted after successful ingest. | Filesystem keyed by upload_id; lifecycle owned by Job Manager, not API handler |
| **Canonical store** (`app/data/helixarchive.duckdb`) | The one source of truth after ingest. | Single DuckDB file; schema versioned; transactional ingest |

---

## Recommended Project Structure

The current layout is already scope-aligned (`app/{api,core,web,data}` + `main.py`). The hardening work stays within this tree — no re-organization. Two *small* additions are proposed for this milestone:

```
Genown/
├── main.py                       # existing — FastAPI factory + uvicorn entry
├── app/
│   ├── api/
│   │   ├── routes.py             # existing — thin handlers
│   │   └── events.py             # NEW — SSE broadcaster (Pattern 4)
│   ├── core/
│   │   ├── config.py             # existing
│   │   ├── database.py           # existing + get_variant() + schema_version
│   │   ├── annotators.py         # existing + ANNOTATOR_REGISTRY dict (Pattern 5)
│   │   ├── vcf_parser.py         # existing, hardened with connection-per-file transaction
│   │   ├── ai.py                 # existing, with JSON-delimited payload (Pattern 4 in CONCERNS)
│   │   └── jobs.py               # NEW — Job Manager primitives; lifespan-owned TaskGroup
│   ├── data/                     # existing runtime state
│   └── web/                      # existing Vite SPA
└── tests/                        # NEW — minimum viable test suite
    ├── test_vcf_parser.py
    ├── test_annotators.py
    ├── test_database.py
    └── test_ingest_rollback.py
```

### Structure rationale

- **`app/core/jobs.py`** isolates the "how do we run long tasks" decision from `routes.py` and `vcf_parser.py`. Today this is spread across `BackgroundTasks.add_task(process_vcf_file, …)` in `routes.py:48` and the orchestrator function in `vcf_parser.py:14-73`. Extracting a tiny `submit_job()` / `get_job_state()` / `subscribe_events(job_id)` interface means when the underlying primitive changes (BackgroundTasks → anyio → ARQ), the callers don't.
- **`app/api/events.py`** keeps SSE plumbing out of `routes.py`. An in-process pub/sub (a simple `dict[job_id, asyncio.Queue]`) is all that's needed for a single-user tool — no Redis.
- **`tests/`** is missing entirely today. The four files above are the minimum that let us land the H1/H2/H4 fixes from `.planning/codebase/CONCERNS.md` with any confidence.

---

## Architectural Patterns

### Pattern 1: Background ingest — anyio TaskGroup with DB-persisted job state

**What:** A lifespan-owned `anyio.create_task_group()` runs ingest jobs in-process. Job state (queued/processing/completed/failed, progress) lives in the `uploads` DuckDB table, not in memory. The API handler writes the row, then submits the coroutine.

**When to use:** Single-user local tools where "install a Redis broker" is a non-starter. Files from 1 MB to several GB. Crash-safety matters (users don't want to lose an hour of parsing to a `Ctrl-C`).

**Trade-offs:**
- ✅ No external dependency. No broker, no worker container. Survives the hobbyist-install test.
- ✅ `anyio` is already a transitive dependency of Starlette — zero additional pip installs.
- ✅ TaskGroup guarantees tasks can't leak or die silently — unlike `asyncio.create_task()` which hides exceptions (confirmed in anyio docs and [techbuddies 2026 asyncio guide](https://www.techbuddies.io/2026/01/05/top-7-fastapi-asyncio-best-practices-for-non-blocking-web-apis/)).
- ❌ Still in-process: if the Python process dies, in-flight jobs need to be reconciled at next startup (cheap: `UPDATE uploads SET status='failed' WHERE status IN ('queued','processing')` — matches CONCERNS M6).
- ❌ Not suited for multi-machine or GPU-isolated work — but both are explicitly out of scope.

**Verdict on `BackgroundTasks` vs. alternatives for this scale:**

| Option | Verdict | Reason |
|---|---|---|
| `FastAPI BackgroundTasks` (current) | ❌ **Phase out for ingest** | Tied to the request scope. If the HTTP client disconnects or the process is killed, the task is discarded with no trace. `UploadFile` handles are *closed* once the response is returned, so reading the temp file from a BackgroundTask is explicitly unsupported ([fastapi#10936](https://github.com/fastapi/fastapi/discussions/10936)). Still fine for sub-second jobs like "delete the raw upload after completion." |
| `asyncio.create_task(...)` | ❌ Too loose | Tasks can die silently; exceptions are swallowed unless explicitly awaited. No structured lifecycle. |
| `anyio` TaskGroup owned by `lifespan` | ✅ **Recommended** | Native to Starlette's runtime. Tasks are owned by the app, not the request. Exceptions propagate to the group. Pairs naturally with FastAPI's lifespan context manager. |
| `run_in_executor` / `asyncio.to_thread` | ➕ Helper | Use *inside* the task to offload the CPU-ish parsing loop if it's starving the event loop. Not a replacement for the Task Group. |
| ARQ / Celery / RQ | ❌ **Overkill** | Requires Redis or another broker. Violates "pure-pip install, hobbyist machine" constraint. Revisit only if multi-machine or multi-user ever enters scope. |

**Where `BackgroundTasks` breaks (so we know the threshold):**
- **Request scope:** if the client closes the tab before the response returns, the task may be cancelled (Starlette semantics are fragile here).
- **`UploadFile` closure:** the documented bug. We avoid it today only because `upload_vcf` copies the bytes to disk *before* enqueuing — keep that invariant, or the pattern corrupts silently.
- **No persistence:** on restart, anything in flight is lost. Already biting us via CONCERNS M6.
- **Event-loop starvation:** `BackgroundTasks` run in the same event loop. A multi-GB parse will block API responses. Observable when the UI pause-and-lags during ingest.

**Example:**
```python
# app/core/jobs.py
from contextlib import asynccontextmanager
import anyio

_task_group: anyio.abc.TaskGroup | None = None

@asynccontextmanager
async def job_lifespan(app):
    global _task_group
    async with anyio.create_task_group() as tg:
        _task_group = tg
        yield
        # TaskGroup exits here — waits for all in-flight jobs or cancels them cleanly

def submit_ingest_job(upload_id: str, path: Path) -> None:
    assert _task_group is not None, "submit_ingest_job called outside lifespan"
    _task_group.start_soon(_run_ingest, upload_id, path)

async def _run_ingest(upload_id: str, path: Path) -> None:
    # anyio.to_thread.run_sync for the CPU-bound parsing loop
    await anyio.to_thread.run_sync(process_vcf_file, upload_id, path)
```

---

### Pattern 2: Streaming ingest with connection-scoped transactional integrity

**What:** Open **one DuckDB connection per file**, wrap the entire ingest in a single `BEGIN … COMMIT` (or `ROLLBACK`). Stream records through `iter_vcf_records`, batch-insert into the live `variants` table, but all writes land inside the same transaction — so a parse failure at row 500,000 rolls back everything.

**When to use:** Any case where partial ingest leaves the DB in a confusing state for the user. For HelixArchive this is table-stakes — CONCERNS H2 is exactly this gap.

**Trade-offs:**
- ✅ DuckDB confirms atomicity: *"When bulk loading data into a table using an INSERT or COPY command, either all of the data is loaded, or none of the data is loaded."* ([DuckDB ACID post](https://duckdb.org/2024/09/25/changing-data-with-confidence-and-acid)). On rollback, "local storage is discarded" with no persistent-storage changes.
- ✅ DuckDB's optimistic-writing path means long transactions *don't* hold a giant memory buffer — large changes are written to new blocks with a WAL pointer, and on rollback those blocks are simply marked free. So a multi-GB file in a single transaction is safe.
- ⚠️ Requires threading one connection through the batch loop instead of the current per-helper `get_connection()` pattern. Small refactor, not a rewrite.
- ⚠️ A single DuckDB connection serializes access ([DuckDB Python docs](https://duckdb.org/docs/current/clients/python/dbapi)) — but since ingest is single-threaded anyway, this is the correct scope.

**Staging table vs. connection-scoped transaction:**

| Approach | Verdict |
|---|---|
| Connection-per-file `BEGIN`/`COMMIT` (option (a) in CONCERNS H2) | ✅ **Recommended.** Idiomatic, leverages DuckDB's transaction-local buffering, nothing to clean up on failure. |
| `DELETE FROM variants WHERE upload_id = ?` in `except:` (option (b)) | ⚠️ **Fallback.** Works but is not atomic if the process dies between raise and delete. |
| Ingest into `variants_staging` then `INSERT … SELECT` swap | ❌ **Overkill here.** Valuable when readers are live during writes (analytic dashboards with concurrent queries). HelixArchive is single-user and the UI can tolerate "variants_<upload_id> not visible until status=completed" naturally via `upload_id` filtering. |

**Idempotent re-ingest:** already partially in place — `upload_id` is a UUID per upload, and `variants.upload_id` scopes rows. Making re-ingest safe means deleting `variants WHERE upload_id = ?` at the start of `process_vcf_file` (before opening the transaction). Combined with the transaction, this gives us: "re-running the same upload is safe; re-uploading the same file is a new upload_id, so it adds rows — not replaces — by design." Document that.

**Example:**
```python
# app/core/vcf_parser.py — hardened
from app.core.database import get_connection

async def process_vcf_file(upload_id: str, path: Path, annotator=DefaultAnnotator()) -> None:
    update_upload_status(upload_id, status="processing")
    try:
        with get_connection() as con:            # ONE connection for the whole file
            con.execute("BEGIN TRANSACTION")
            try:
                # idempotency guard (no-op on first run)
                con.execute("DELETE FROM variants WHERE upload_id = ?", [upload_id])
                batch: list[dict] = []
                for record in iter_vcf_records(path):
                    batch.append(annotator.annotate(record, upload_id))
                    if len(batch) >= 1000:
                        _insert_batch(con, batch)
                        batch.clear()
                        update_upload_status(upload_id, processed=...)   # uses a new short-lived conn; OK
                if batch:
                    _insert_batch(con, batch)
                con.execute("COMMIT")
            except Exception:
                con.execute("ROLLBACK")
                raise
        update_upload_status(upload_id, status="completed")
    except Exception as e:
        update_upload_status(upload_id, status="failed", error_message=str(e), next_steps="...")
        raise
```

Note: `update_upload_status` intentionally uses its own short-lived connection so the progress updates are visible to pollers *during* ingest. The `variants` writes stay scoped to the transaction.

---

### Pattern 3: SPA+API same-origin always — Vite proxy without CORS

**What:** In production, the SPA is served by FastAPI at `/` (same-origin → no CORS). In development, the Vite dev server proxies `/api` → `127.0.0.1:3003`. **Remove CORS middleware entirely** — the proxy makes the browser see everything as same-origin, so CORS is never checked.

**When to use:** Any deployment where the same Python process serves both the API and the SPA bundle. This is the canonical 2026 pattern for "I don't want to run nginx in front of my Python app" ([Vite proxy guide](https://tere.ro/development/vite-s-proxy-overlooked-feature/), [FastAPI serving React](https://davidmuraya.com/blog/serving-a-react-frontend-application-with-fastapi/)).

**Trade-offs:**
- ✅ No CORS configuration to leak into production. Matches CONCERNS L5.
- ✅ Fewer knobs means fewer preflight-fail mysteries.
- ❌ None at our scale. CORS would only be needed if the SPA were served from a *different* origin in prod — which we deliberately don't do.

**Cleaner 2026 pattern vs. current:**

| Mode | Current | Recommended |
|---|---|---|
| Dev | Vite :5173 → proxy /api → FastAPI :3003 + CORS middleware in FastAPI | Vite :5173 → proxy /api → FastAPI :3003 (**drop CORS**) |
| Prod | FastAPI :3003 serves both `/api` and `/` from `app/web/dist` | **Same.** Already correct. |

Alternative considered: **serve Vite dev through FastAPI** (proxy in the *other* direction). Rejected — it gives up Vite's HMR over WebSocket, which is the main reason the dev server exists. The current Vite-in-front pattern is canonical.

**One subtlety worth documenting:** `/api/*` routes must be registered *before* the `StaticFiles("/")` mount, or the SPA catch-all will shadow them. `main.py:39-42` already has this order — protect it with a test.

---

### Pattern 4: SSE for ingest progress; keep polling for the rest

**What:** Add a single SSE endpoint `GET /api/uploads/{upload_id}/events` that streams progress updates (processed count, status transitions) for an in-flight ingest. Keep polling for `/api/variants`, `/api/density`, `/api/diagnostics` because they're read-aggregates, not event streams.

**When to use:** Any place where the client is waiting on a long-lived, server-side, unidirectional state transition. Upload progress is the textbook case — WebSockets vs. SSE comparisons consistently recommend SSE when there's no client→server channel needed ([FastAPI SSE tutorial](https://fastapi.tiangolo.com/tutorial/server-sent-events/), [Medium 2026 SSE for progress](https://medium.com/@ayomidemajewole/websockets-vs-server-sent-events-choosing-the-right-tool-for-real-time-applications-3f075929a3ab)).

**Trade-offs (SSE vs. polling vs. WebSocket):**

| Option | Verdict for HelixArchive |
|---|---|
| 3-second polling (current) | ✅ **Keep for `/api/variants`, `/api/density`, `/api/diagnostics`.** For aggregates that need a fresh snapshot each time, polling is the honest choice. Hardening: cache density (CONCERNS M4), AbortController (CONCERNS M5). |
| SSE for `/api/uploads/{id}/events` | ✅ **Recommended new endpoint.** Low-latency progress, no re-aggregation load, plain HTTP (works through any proxy), built-in reconnect, ≤50 LoC with `sse-starlette`. |
| WebSocket | ❌ **Overkill.** No client→server channel is needed. Adds a second protocol. |
| Polling for progress only | ⚠️ **Acceptable today.** Becomes wrong when a user ingests a multi-GB file — they'll notice the 3s granularity and the re-query cost. |

**Verdict on polling vs. SSE for ingest progress:**

Polling is **honest today** for single sample files (3 records → 3 seconds of perceived latency is fine). Polling is **dishonest** the moment a real VCF hits (10k–10M variants → a user stares at a progress bar that updates every 3s with whatever the DB happens to see). SSE is the right upgrade **and** it's small — a single endpoint plus an in-memory `dict[upload_id, asyncio.Queue]` broadcaster.

This is also the cleanest place to expose **streamed LLM tokens** later: the same SSE primitive powers `POST /api/variants/{id}/explain` with `stream=True` if/when we want token-by-token UI feedback.

**Example:**
```python
# app/api/events.py
from sse_starlette.sse import EventSourceResponse
from anyio import Queue

_subscribers: dict[str, list[Queue]] = {}

def publish(upload_id: str, event: dict) -> None:
    for q in _subscribers.get(upload_id, []):
        q.put_nowait(event)

@router.get("/uploads/{upload_id}/events")
async def stream_events(upload_id: str):
    q: Queue = Queue(max_buffer_size=100)
    _subscribers.setdefault(upload_id, []).append(q)
    async def gen():
        try:
            while True:
                event = await q.receive()
                yield {"event": "progress", "data": json.dumps(event)}
                if event.get("status") in {"completed", "failed"}:
                    return
        finally:
            _subscribers[upload_id].remove(q)
    return EventSourceResponse(gen())
```

Ingest code calls `publish(upload_id, {"processed": n, "status": "processing"})` at each batch milestone.

---

### Pattern 5: Annotator plugins via in-process registry (not entry points)

**What:** Replace "caller instantiates an annotator and passes it in" with an explicit **registry dict** keyed by annotator name. Each annotator class registers itself (decorator or explicit call). `process_vcf_file` accepts an `annotator_name: str` and looks it up.

**When to use:** Plugin systems inside a single package where all plugins are written by you (or your future self). *Not* for arbitrary third-party distribution — that's where setuptools entry points earn their complexity ([Python packaging plugin guide](https://packaging.python.org/guides/creating-and-discovering-plugins/)).

**Trade-offs (plugin patterns):**

| Pattern | Verdict for HelixArchive |
|---|---|
| **ABC + caller-instantiates** (current) | ⚠️ Works, but wires the concrete class name into API/routes code. Hostile to "drop in a ClinVar annotator without touching routes." |
| **ABC + module-level registry dict** | ✅ **Recommended.** 10 lines. One import statement from `routes.py` → all registered annotators are available by name. |
| **Decorator-based self-registration** | ⚠️ Valid but: decorators only run when the module is imported. You'd need to import `app.core.annotators` somewhere at startup. Trivially solved by `from app.core import annotators` in `main.py`. |
| **setuptools entry points** | ❌ **Overkill.** Needed only when third parties ship their own annotator packages. Not in scope. |

**Why this matters for the ClinVar-drop-in future:** today, adding a new annotator requires touching `annotators.py` *and* `vcf_parser.py` *and* `routes.py` (to expose it via API). With a registry, only `annotators.py` changes; everyone else looks up by name.

**Example:**
```python
# app/core/annotators.py
class BaseAnnotator(ABC): ...
class DefaultAnnotator(BaseAnnotator): ...

ANNOTATORS: dict[str, type[BaseAnnotator]] = {
    "default": DefaultAnnotator,
}

def register(name: str):
    def _wrap(cls):
        ANNOTATORS[name] = cls
        return cls
    return _wrap

# Future:
# @register("clinvar")
# class ClinVarAnnotator(BaseAnnotator): ...

def get_annotator(name: str = "default") -> BaseAnnotator:
    if name not in ANNOTATORS:
        raise ValueError(f"Unknown annotator: {name}. Available: {list(ANNOTATORS)}")
    return ANNOTATORS[name]()
```

---

### Pattern 6: Raw artifact ≠ canonical row — separate lifecycles

**What:** Treat `app/data/uploads/<id>_<file>.vcf` as a **short-lived ingest buffer**, not a record. The authoritative copy is the rows in `variants`. Delete the raw file after `status` transitions to `completed` *or* `failed` (with the error already captured on the `uploads` row).

**When to use:** Every local-first pipeline with a "raw → canonical" shape. The canonical advice from data-engineering 2026 is "always keep raw data so you can reprocess" — but that's for *cloud* pipelines where raw zones are cheap object storage. For a local tool, the raw file lives in the user's downloads folder; we don't need a second copy.

**Trade-offs:**
- ✅ Bounds disk usage. CONCERNS M2 today: uploads directory grows forever.
- ✅ Matches idempotent-ingest best practice: the DuckDB row is the deduplicated, typed representation ([Shaped 10 ingestion practices](https://www.shaped.ai/blog/10-best-practices-in-data-ingestion)).
- ❌ Can't "re-parse the same upload" after deletion. Mitigation: the user still has the original file; re-upload creates a new `upload_id`, which is the honest model anyway.
- ⚠️ On "failed" status, keep the raw file around **only if** the failure is recoverable (malformed line, schema mismatch). For unrecoverable cases, delete. Default: keep on `failed`, delete on `completed`, with a TTL cleanup on startup for anything older than 24 hours.

**Crash recovery (CONCERNS M6):** at startup, reconcile any `queued`/`processing` rows to `failed` with `next_steps: "Re-upload the file — the previous ingest was interrupted."` **and** delete the orphaned raw file. One SQL statement, one `shutil.rmtree`-of-matching-files.

**Example:**
```python
# app/core/jobs.py (startup reconciliation, called from lifespan)
def reconcile_orphaned_uploads() -> None:
    with get_connection() as con:
        orphans = con.execute(
            "SELECT upload_id, file_path FROM uploads WHERE status IN ('queued','processing')"
        ).fetchall()
        for upload_id, path in orphans:
            con.execute(
                "UPDATE uploads SET status='failed', "
                "error_message='Ingest interrupted by server restart.', "
                "next_steps='Re-upload the file.' WHERE upload_id=?",
                [upload_id]
            )
            Path(path).unlink(missing_ok=True)
```

---

## Data Flow

### Request flow (post-hardening)

```
User picks VCF
    ↓
POST /api/uploads  ──────► routes.upload_vcf
    ↓                           │
    │                           ├─ validate extension + file.size  (H3)
    │                           ├─ shutil.copyfileobj → uploads/<id>_<file>
    │                           ├─ create_upload(...)  status=queued
    │                           ├─ jobs.submit_ingest_job(id, path)  ── NOT BackgroundTasks
    │                           └─ return {upload_id, status}
    ↓
Response returns immediately
    ↓
Browser opens EventSource("/api/uploads/{id}/events")  ──► SSE endpoint
                                                              │
                                                              │ awaits events on queue
                                                              ▼
                                                     ┌─ ingest loop ─┐
                                                     │ BEGIN TXN      │
                                                     │ DELETE WHERE id│  (idempotency)
                                                     │ stream → batch │
                                                     │ insert         │  → publish("progress", processed=N)
                                                     │ …              │
                                                     │ COMMIT or ROLL │
                                                     └────────────────┘
                                                              │
                                                              └─► publish("progress", status="completed"|"failed")
                                                                                                │
                                                                                   SSE generator closes
                                                                                                │
                                                                                   Browser auto-reconnects or stops
```

### Explain flow (post-fix, CONCERNS H1 + H4)

```
Click "Explain Locally"
    ↓
POST /api/variants/<id>/explain
    ↓
routes.explain
    │
    ├─ row = get_variant(id)              # indexed lookup (fixes H1)
    │     └─ SELECT … FROM variants WHERE variant_id = ? LIMIT 1
    │
    ├─ payload = build_variant_payload(row)
    │     └─ whitelist: chrom, pos, ref, alt, gene, consequence, qual
    │
    ├─ content = "<variant>" + json.dumps(payload) + "</variant>"   # fixes H4
    │
    ├─ explain_variant(content, model)
    │     └─ litellm.completion(ollama/llama3, system=HARDENED_PROMPT, user=content, temp=0.2)
    │
    └─ return {explanation, disclaimer}
```

### Key data flows

1. **Write path:** API handler → `submit_ingest_job()` → Task Group → single-connection-transactional ingest → DuckDB. Raw file on disk is read *once* inside the transaction; deleted on completion. Nothing writes to the variants table outside ingest.
2. **Read path:** Polled API handlers (`/api/variants`, `/api/density`, `/api/diagnostics`) each open a short-lived connection. No shared connection pool; DuckDB handles concurrent read connections natively.
3. **Progress path:** Ingest coroutine → `publish(upload_id, event)` → in-memory queue per SSE subscriber → `yield` on EventSource. No DB round-trip for progress events.
4. **Explanation path (read-only):** API handler → `get_variant` (DAL read) → whitelisted payload → LiteLLM → Ollama. No writes anywhere; the LLM output is *not* persisted. If the user wants to save an explanation, that's an explicit future feature.

---

## Scaling Considerations

Scaling is dominated by **file size and variant count**, not user count. We have one user.

| Scale | Architecture behavior |
|---|---|
| **Sample / toy (< 100 variants)** | Everything works; polling is fine; `BackgroundTasks` even works. This is the test fixture path. |
| **Typical consumer VCF (100K–1M variants, ~20-50 MB gzipped)** | Transactional ingest in one connection is fine (DuckDB's optimistic bulk-write path handles it). Polling for progress feels laggy at 3s — SSE earns its keep. `/api/density` re-aggregation starts being noticeable on every poll (M4). |
| **Research-grade whole-genome VCF (5M–50M variants, multi-GB)** | `BackgroundTasks` would tie up the event loop — `anyio.to_thread` offload is essential. Transaction is still OK: DuckDB writes to new blocks via WAL pointer. `/api/variants` queries need `LIMIT` guarded (already 500 max). `/api/density` MUST be materialized, not live-aggregated. |
| **Beyond that (population studies, merged multi-sample VCFs)** | Out of scope; hobbyist constraint doesn't justify it. If it ever returns, the escape hatch is: (a) switch to a real worker queue (ARQ, persistent broker), (b) push aggregation into DuckDB views, (c) consider `pysam` for symbolic ALT and multi-sample support (matches the existing active requirement). |

### Scaling priorities (in order)

1. **First bottleneck: event-loop starvation during ingest.** Fix with Pattern 1 (TaskGroup + `to_thread`). Without this, the UI freezes when a big file is parsed. High leverage; small change.
2. **Second bottleneck: `/api/density` re-aggregating every 3s.** Fix with materialized `density_summary` populated at `process_vcf_file` completion (CONCERNS M4). Medium leverage; small change.
3. **Third bottleneck: polling granularity for progress.** Fix with Pattern 4 (SSE). Low urgency but high DX improvement.

---

## Anti-Patterns

### Anti-Pattern 1: Using BackgroundTasks for multi-GB file ingest

**What people do:** `background_tasks.add_task(process_big_file, upload)` with a multi-GB file handle.

**Why it's wrong:** (a) the task is tied to the request scope; (b) `UploadFile` closes after the response returns; (c) the task blocks the event loop because it's async-in-name-only; (d) if the process dies, the task vanishes without a trace.

**Do this instead:** Lifespan-owned `anyio` TaskGroup with DB-persisted job state and startup reconciliation. `BackgroundTasks` is for "delete a temp file, log an event" — not ingest.

### Anti-Pattern 2: One DuckDB transaction per batch insert

**What people do:** Call `INSERT INTO variants VALUES (...)` per batch, each from a fresh `get_connection()` context. Rely on "oh well, DuckDB is ACID per statement."

**Why it's wrong:** A parse failure at line 500,000 leaves 500 completed batches committed. The user sees partial data. Re-ingest doubles it (no idempotency). This is exactly CONCERNS H2.

**Do this instead:** One connection + one `BEGIN … COMMIT` per file. Progress updates can still happen via a *separate* short-lived connection (they need to be visible during the long transaction) — that's correct.

### Anti-Pattern 3: LLM prompt built via Python f-string on a dict

**What people do:** `f"Summarize this variant: {variant_dict}"`.

**Why it's wrong:** `dict.__repr__` gives a Python-syntax string, which (a) changes under Python version upgrades, (b) happily embeds adversarial values in `GENE` / `IMPACT` as instructions. CONCERNS H4.

**Do this instead:** `json.dumps(whitelisted_payload, ensure_ascii=True)` wrapped in fixed delimiters (`<variant>…</variant>`), with a system prompt that treats delimited content as **data, not instructions**.

### Anti-Pattern 4: Scanning the variants table to find one by ID

**What people do:** `[row for row in query_variants(limit=500) if row["id"] == x]` (CONCERNS H1).

**Why it's wrong:** Silently returns 404 past the `limit`. The primary key is already indexed — the only reason this exists is the missing `get_variant(id)` helper.

**Do this instead:** One-line DAL helper: `SELECT … FROM variants WHERE variant_id = ? LIMIT 1`.

### Anti-Pattern 5: Leaving raw uploads alongside the canonical DB forever

**What people do:** Write every VCF to `uploads/` and never delete. "Disk is cheap."

**Why it's wrong:** For a local-first tool, disk is the *user's* disk. A research-grade VCF is multi-GB; three uploads fills a laptop.

**Do this instead:** Delete on `completed`. Keep on `failed` pending TTL cleanup. Reconcile on startup. CONCERNS M2.

### Anti-Pattern 6: CORS middleware when the proxy already handles it

**What people do:** Enable `CORSMiddleware(allow_origins=["*"])` during dev debugging and never remove it.

**Why it's wrong:** Gives a false sense of "dev and prod work the same way" — they don't. Prod is same-origin; CORS is meaningless there. Dev is proxied; CORS is meaningless there too. The middleware is dead code that can hide a real same-origin-mismatch bug later. CONCERNS L5.

**Do this instead:** Drop CORS. Trust the Vite proxy in dev and the FastAPI static mount in prod.

---

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---|---|---|
| **Ollama (localhost:11434)** | LiteLLM with `api_base="http://localhost:11434"`, `model="ollama/<name>"`, `temperature=0.2`, system prompt hardened against injection. Status probe: `httpx.get(/api/tags)` with 2.5s timeout. | Only outbound HTTP allowed. Never fail-open — if Ollama is down, `/api/variants/{id}/explain` returns 503 with human-readable `detail`. Status badge in Diagnostics reflects this. |
| **Local filesystem** | `app/data/uploads/` (raw, ephemeral) and `app/data/helixarchive.duckdb` (canonical, durable). Both owned by `ensure_local_storage()` in `config.py`. | Separate lifecycles (Pattern 6). Never assume `uploads/` survives across process restarts for in-flight jobs. |

### Internal Boundaries

| Boundary | Communication | Notes |
|---|---|---|
| API layer → Truth Layer | Direct function calls (`query_variants`, `create_upload`, …). DAL returns `list[dict]`. | Keep pydantic-or-not debate to the API layer — don't leak pydantic models into `app/core/*`. |
| API layer → Job Manager | `submit_ingest_job(upload_id, path)` fire-and-forget; job state readable via DAL (`list_uploads`, `get_upload`). | Job Manager never returns a task handle to the caller — state lives in DB. |
| Truth Layer → Explanation Layer | **One-way, via the API handler.** `routes.explain` calls DAL to fetch a row, then calls `ai.explain_variant(row)`. `app/core/ai.py` MUST NOT import from `app/core/database.py`. | This is the hard boundary. Violating it is how "LLM wrote to the variants table" bugs appear. |
| API layer → SSE subscribers | `publish(upload_id, event)` from ingest → per-subscriber `asyncio.Queue` → `EventSourceResponse`. | All in-process. No Redis. Queue max-buffer-size prevents a slow client from OOMing the server. |
| Frontend → Backend | REST for snapshots; SSE for upload progress. No WebSocket. | Frontend is single-file `main.tsx` — don't let real-time plumbing creep into 20 components. One `useEventSource` hook. |

---

## Build Order Implications (for the roadmap)

This is the critical downstream output. Each phase's outputs are preconditions for the next.

### Phase ordering rationale: "truth must be right before explanation can be trusted"

1. **Phase 1 — Truth Layer correctness.** Harden the DAL and ingest path.
   - Must precede everything else. If `/api/variants/{id}/explain` returns 404 for valid IDs (H1), hardening the LLM prompt (H4) fixes a safety bug but leaves the feature functionally broken. Build order: **H1 → H2 → H3 before H4**.
   - Contains: `get_variant(id)` DAL helper (H1); connection-scoped transactional ingest (H2); upload size limit (H3); schema versioning (M1); stale-row reconciliation at startup (M6); uploads directory cleanup (M2).
   - Exit criterion: re-run `examples/sample.vcf` ingest → force a parse failure mid-file → DB is clean on retry → `/api/variants/{id}/explain` finds any variant by ID.

2. **Phase 2 — Background job primitive.** Replace `BackgroundTasks` with the `anyio` TaskGroup + `jobs.py`.
   - Must follow Phase 1 because startup reconciliation (M6) and the new Job Manager are the same PR's worth of code — easier to land together than separately.
   - Can precede Phase 3 (SSE) because SSE needs a stable ingest lifecycle to subscribe to.

3. **Phase 3 — Explanation Layer hardening.**
   - Only now is H4 (prompt injection / JSON payload) meaningful — because the variant retrieved actually matches the variant displayed (H1 fixed) and the row lifecycle is stable (H2 fixed).
   - Contains: delimited JSON payload, hardened system prompt, confirm LiteLLM lazy-import degrades gracefully.

4. **Phase 4 — Real-time UX.** SSE for upload progress + UI hardening.
   - Polling hardening (M5 AbortController, M4 density cache) lands here too — same PR as SSE since they share the frontend refactor surface.

5. **Phase 5 — Pluggable annotator registry + test suite.**
   - Registry is trivial but unlocks future ClinVar work. Test suite covers the fixes from Phases 1–3 and prevents regression.

6. **Phase 6 — Scope parity closure.** Prometheus watermark (M8), pysam/vcfpy decision (active requirement), broader VCF support (M3), `/api/health` metadata (L2), logging (L6).

### Highest-leverage architectural changes for this milestone

If only three things land, these three should:

1. **Connection-scoped transactional ingest with `get_variant` DAL helper.** Fixes CONCERNS H1 **and** H2 in one thematic change. Unblocks the "explain" feature for any variant, not just the top 500. ~40 LoC.
2. **`anyio` TaskGroup Job Manager with startup reconciliation.** Replaces `BackgroundTasks` for ingest, fixes CONCERNS M6, removes the event-loop starvation risk for large files, and creates the seam for future persistence if ever needed. ~80 LoC.
3. **SSE progress endpoint.** Single `/api/uploads/{id}/events` stream. Replaces 3-second UI lag with real-time progress for the one endpoint where the user actually waits. ~50 LoC including the broadcaster.

Everything else (prompt hardening, density cache, Prometheus watermark, test suite) is important but is a **quality** ratchet on top of these three structural changes.

---

## Sources

**FastAPI / Starlette runtime:**
- [FastAPI Background Tasks — tutorial](https://fastapi.tiangolo.com/tutorial/background-tasks/) — HIGH (official)
- [FastAPI Server-Sent Events tutorial](https://fastapi.tiangolo.com/tutorial/server-sent-events/) — HIGH (official)
- [FastAPI Concurrency & async](https://fastapi.tiangolo.com/async/) — HIGH (official)
- [FastAPI CORS middleware tutorial](https://fastapi.tiangolo.com/tutorial/cors/) — HIGH (official)
- [BackgroundTasks + UploadFile closure bug](https://github.com/fastapi/fastapi/discussions/10936) — HIGH (FastAPI maintainers confirmed)
- [BackgroundTasks blocking the app](https://github.com/fastapi/fastapi/discussions/11210) — MEDIUM
- [Long-running background tasks issue](https://github.com/fastapi/fastapi/issues/611) — MEDIUM
- [Managing background tasks: BackgroundTasks vs ARQ](https://davidmuraya.com/blog/fastapi-background-tasks-arq-vs-built-in/) — MEDIUM
- [OneUptime: How to Build Background Task Processing in FastAPI (2026)](https://oneuptime.com/blog/post/2026-01-25-background-task-processing-fastapi/view) — MEDIUM
- [Top 7 FastAPI asyncio Best Practices (2026)](https://www.techbuddies.io/2026/01/05/top-7-fastapi-asyncio-best-practices-for-non-blocking-web-apis/) — MEDIUM

**DuckDB transactional / streaming:**
- [DuckDB: Changing Data with Confidence and ACID](https://duckdb.org/2024/09/25/changing-data-with-confidence-and-acid) — HIGH (official blog)
- [DuckDB Transaction Management docs](https://duckdb.org/docs/stable/sql/statements/transactions) — HIGH (official)
- [DuckDB Streaming Patterns (2025)](https://duckdb.org/2025/10/13/duckdb-streaming-patterns) — HIGH (official)
- [DuckDB Analytics-Optimized Concurrent Transactions](https://duckdb.org/2024/10/30/analytics-optimized-concurrent-transactions) — HIGH (official)
- [DuckDB Python DB API docs](https://duckdb.org/docs/current/clients/python/dbapi) — HIGH (official)
- [DuckDB Internals: Transaction Lifecycle](https://www.alibabacloud.com/blog/602860) — MEDIUM

**SPA + API deployment:**
- [Vite proxy: the development feature you're probably overlooking](https://tere.ro/development/vite-s-proxy-overlooked-feature/) — MEDIUM
- [Serving a React Frontend with FastAPI](https://davidmuraya.com/blog/serving-a-react-frontend-application-with-fastapi/) — MEDIUM
- [Blocked by CORS in FastAPI? Here's How to Fix It](https://davidmuraya.com/blog/fastapi-cors-configuration/) — MEDIUM

**SSE vs. polling vs. WebSocket:**
- [WebSockets vs Server-Sent Events (Apr 2026)](https://medium.com/@ayomidemajewole/websockets-vs-server-sent-events-choosing-the-right-tool-for-real-time-applications-3f075929a3ab) — MEDIUM
- [WebSocket vs SSE vs Long Polling — Constantin Potapov (2025)](https://potapov.me/en/make/websocket-sse-longpolling-realtime) — MEDIUM
- [sse-starlette + FastAPI example repo](https://github.com/harshitsinghai77/server-sent-events-using-fastapi-and-reactjs) — MEDIUM

**Plugin / registry patterns:**
- [Python Packaging Guide: creating and discovering plugins](https://packaging.python.org/guides/creating-and-discovering-plugins/) — HIGH (official)
- [OneUptime: How to Build Plugin Systems in Python (2026)](https://oneuptime.com/blog/post/2026-01-30-python-plugin-systems/view) — MEDIUM
- [Implementing the Registry Pattern with Decorators in Python](https://medium.com/@tihomir.manushev/implementing-the-registry-pattern-with-decorators-in-python-de8daf4a452a) — MEDIUM

**Local-first / data ingestion best practices:**
- [10 Best Practices in Data Ingestion (Shaped)](https://www.shaped.ai/blog/10-best-practices-in-data-ingestion) — MEDIUM
- [Ensuring Idempotency in Data Ingestion Pipelines](https://www.sparkplayground.com/blog/idempotency-in-data-ingestion-pipelines) — MEDIUM
- [The Architecture Shift: Why I'm Betting on Local-First in 2026](https://dev.to/the_nortern_dev/the-architecture-shift-why-im-betting-on-local-first-in-2026-1nh6) — LOW
- [DuckDB + Streamlit: Crafting Dynamic Dashboards (MotherDuck)](https://motherduck.com/videos/duckdb-streamlit-crafting-dynamic-dashboards-and-data-apps/) — MEDIUM

**HelixArchive internal references (authoritative for as-built state):**
- `.planning/codebase/ARCHITECTURE.md` — as-built architecture description
- `.planning/codebase/STRUCTURE.md` — file-level map
- `.planning/codebase/CONCERNS.md` — H1–H4, M1–M8, L1–L7 issue catalog
- `.planning/PROJECT.md` — Validated/Active/Out-of-scope + Key Decisions
- `genown_initial_scope.md` — original product brief

---
*Architecture research for: HelixArchive fidelity rebuild*
*Researched: 2026-04-23*
