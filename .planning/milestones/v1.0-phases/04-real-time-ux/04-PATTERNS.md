# Phase 4: Real-Time UX - Pattern Map

**Mapped:** 2026-04-24  
**Files analyzed:** 9 new/modified files  
**Analogs found:** 9 / 9 with strong matches  

---

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `app/api/events.py` | route handler (new module) | request-response + pub-sub | `app/api/routes.py` | exact role |
| `app/core/jobs.py` | lifespan manager (modified) | event-driven | `app/core/jobs.py:26-36` | self-analog |
| `app/core/vcf_parser.py` | worker/ingest (modified) | CRUD + side-effect | `app/core/vcf_parser.py:66-145` | self-analog |
| `app/core/database.py` | schema + DAL (modified) | CRUD | `app/core/database.py:38-121` | self-analog |
| `main.py` | app factory + lifespan (modified) | event-driven | `main.py:24-62` | self-analog |
| `app/web/src/hooks/useUploadProgress.ts` | React hook (new) | request-response | `app/web/src/main.tsx:20-44` | request pattern |
| `app/web/src/main.tsx` | App + Overview components (modified) | CRUD read + state | `app/web/src/main.tsx:10-176` | self-analog |
| `app/web/src/types/api.ts` | TypeScript types (modified) | schema definition | `app/web/src/types/api.ts:1-83` | self-analog |
| `requirements.txt` | dependency manifest (modified) | config | `requirements.txt` (existing) | self-analog |

---

## Pattern Assignments

### `app/api/events.py` (route handler, request-response + pub-sub)

**Analog:** `app/api/routes.py`

**Imports pattern** (lines 1-20):
```python
import logging
from typing import Any

import anyio
from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

logger = logging.getLogger(__name__)

router = APIRouter()
```

Reuse:
- `logger = logging.getLogger(__name__)` module-level pattern
- `router = APIRouter()` instantiation
- `HTTPException` for error responses
- `from typing import Any` for return types

**Core SSE endpoint pattern** (from CONTEXT.md D-07 + D-08):
```python
@router.get("/uploads/{upload_id}/events")
async def stream_events(upload_id: str):
    upload = await anyio.to_thread.run_sync(get_upload, upload_id)
    if upload is None:
        raise HTTPException(status_code=404, detail="Upload not found.")
    
    snapshot = {
        "upload_id": upload_id,
        "status": upload["status"],
        "processed": upload.get("processed_variants") or 0,
        "total": upload.get("total_variants"),
        "high_impact": upload.get("high_impact_variants") or 0,
        "ts": _now_iso(),
    }
    
    send, receive = anyio.create_memory_object_stream(100)
    _subscribers.setdefault(upload_id, []).append(send)
    
    async def gen():
        try:
            yield {"event": "snapshot", "data": json.dumps(snapshot)}
            if snapshot["status"] in ("completed", "failed", "corrupted"):
                return
            async for event in receive:
                yield {"event": "progress", "data": json.dumps(event)}
                if event["status"] in ("completed", "failed", "corrupted"):
                    return
        finally:
            _subscribers[upload_id].remove(send)
            if not _subscribers[upload_id]:
                _subscribers.pop(upload_id, None)
            send.close()
            receive.close()
    
    return EventSourceResponse(gen())
```

**In-process broadcaster pattern** (module-level state, per D-04):
```python
_subscribers: dict[str, list[anyio.abc.ObjectSendStream]] = {}
_portal: anyio.from_thread.BlockingPortal | None = None

def set_portal(portal: anyio.from_thread.BlockingPortal) -> None:
    global _portal
    _portal = portal

def publish(upload_id: str, event: dict[str, Any]) -> None:
    portal = _portal
    if portal is None:
        return
    try:
        portal.start_task_soon(_dispatch, upload_id, event)
    except RuntimeError:
        return

async def _dispatch(upload_id: str, event: dict) -> None:
    for send in list(_subscribers.get(upload_id, ())):
        try:
            send.send_nowait(event)
        except (anyio.WouldBlock, anyio.BrokenResourceError):
            pass
```

**Dict return pattern** (matches routes.py):
- All route handlers return `dict[str, Any]`
- No pydantic models
- JSON-serializable structures

---

### `app/core/jobs.py` modification (lifespan manager, event-driven)

**Analog:** `app/core/jobs.py:26-35` (existing `job_lifespan`)

**Existing pattern to extend**:
```python
@asynccontextmanager
async def job_lifespan(app):
    global _task_group
    async with anyio.create_task_group() as tg:
        _task_group = tg
        try:
            yield
        finally:
            _task_group = None
```

**Add portal setup** (inside `job_lifespan`, before `yield`):
```python
async with anyio.from_thread.BlockingPortal() as portal:
    events.set_portal(portal)  # from app.api.events import events (done in main.py)
    yield
```

Note: Portal wrapping order is: portal → task_group entry → yield. This ensures the portal outlives ingest threads.

---

### `app/core/vcf_parser.py` modification (worker/ingest, CRUD + side-effect)

**Analog:** `app/core/vcf_parser.py:55-145` (existing `process_vcf_file`)

**Existing status-write callsites** (lines 67, 98-103, 113-119, 133-144):
```python
# Line 67: status write before transaction
update_upload_status(upload_id, "processing")

# Lines 98-103: batch milestone status write
update_upload_status(
    upload_id,
    "processing",
    processed_variants=processed,
    high_impact_variants=high_impact,
)

# Lines 113-119: completed status write
update_upload_status(
    upload_id,
    "completed",
    processed_variants=processed,
    total_variants=processed,
    high_impact_variants=high_impact,
)

# Lines 133-144: failed status write
update_upload_status(
    upload_id,
    "failed",
    processed_variants=processed,
    high_impact_variants=high_impact,
    error_message=str(exc),
    next_steps=(...),
)
```

**Add publish callsites** (per D-06, same locations):
```python
# After line 67 (entering processing):
from app.api.events import publish
publish(upload_id, {
    "status": "processing",
    "processed": 0,
    "total": None,
    "high_impact": 0,
})

# After line 103 (batch milestone):
publish(upload_id, {
    "status": "processing",
    "processed": processed,
    "total": None,
    "high_impact": high_impact,
})

# After line 119 (completed):
publish(upload_id, {
    "status": "completed",
    "processed": processed,
    "total": processed,
    "high_impact": high_impact,
})

# After line 144 (failed):
publish(upload_id, {
    "status": "failed",
    "processed": processed,
    "total": None,
    "high_impact": high_impact,
})
```

**Add density_summary repopulation** (inside transaction, before COMMIT at line 109):
```python
# After tail-flush executemany (line 107), before COMMIT (line 109)
con.execute("DELETE FROM density_summary WHERE upload_id = ?", [upload_id])
con.execute(
    """
    INSERT INTO density_summary (upload_id, chrom, megabase_bin, count, updated_at)
    SELECT upload_id, chrom, floor(pos / 1000000) AS megabase_bin, count(*) AS count, now()
    FROM variants
    WHERE upload_id = ?
    GROUP BY upload_id, chrom, floor(pos / 1000000)
    """,
    [upload_id],
)
```

**Lazy import pattern** (existing at line 8, reuse):
```python
# Inside function body, not at module level
from app.api.events import publish
```

---

### `app/core/database.py` modification (schema + DAL, CRUD)

**Analog:** `app/core/database.py:38-121` (existing `initialize_database`)

**DDL pattern for `density_summary` table** (add inside `initialize_database`, after schema_meta block):
```python
con.execute(
    """
    CREATE TABLE IF NOT EXISTS density_summary (
        upload_id VARCHAR NOT NULL,
        chrom VARCHAR NOT NULL,
        megabase_bin BIGINT NOT NULL,
        count BIGINT NOT NULL,
        updated_at TIMESTAMP NOT NULL DEFAULT now(),
        PRIMARY KEY (upload_id, chrom, megabase_bin)
    )
    """
)
```

**Existing `variant_density` function to rewrite** (lines 285-304 approximately):

Current pattern (read from variants):
```python
def variant_density(upload_id: str | None = None) -> list[dict[str, Any]]:
    with get_connection() as con:
        result = con.execute(
            "SELECT chrom, megabase_bin, count FROM variants WHERE ... GROUP BY ... ORDER BY count DESC LIMIT 150"
        )
        return rows_to_dicts(result)
```

New pattern (read from density_summary):
```python
def variant_density(upload_id: str | None = None) -> list[dict[str, Any]]:
    with get_connection() as con:
        if upload_id is None:
            result = con.execute(
                """
                SELECT chrom, megabase_bin, SUM(count) AS count
                FROM density_summary
                GROUP BY chrom, megabase_bin
                ORDER BY count DESC
                LIMIT 150
                """
            )
        else:
            result = con.execute(
                """
                SELECT chrom, megabase_bin, count
                FROM density_summary
                WHERE upload_id = ?
                ORDER BY count DESC
                LIMIT 150
                """,
                [upload_id],
            )
        return rows_to_dicts(result)
```

**Connection pattern** (existing `get_connection()` context manager, reuse):
```python
@contextmanager
def get_connection() -> Iterator[duckdb.DuckDBPyConnection]:
    ensure_local_storage()
    con = duckdb.connect(str(DB_PATH))
    try:
        yield con
    finally:
        con.close()
```

---

### `main.py` modification (app factory + lifespan, event-driven)

**Analog:** `main.py:24-62` (existing `lifespan` and `create_app`)

**Existing lifespan context manager** (lines 24-38):
```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        initialize_database()
    except DatabaseVersionError as exc:
        print(str(exc), file=sys.stderr)
        raise
    reconcile_orphaned_uploads()
    verify_completed_uploads()
    sweep_stale_upload_files()
    async with job_lifespan(app):
        yield
```

**Add portal setup** (inside lifespan, before `job_lifespan(app)` enter):
```python
# New imports at top:
from app.api import events  # for set_portal call
import anyio

# Inside lifespan, before job_lifespan line:
async with anyio.from_thread.BlockingPortal() as portal:
    events.set_portal(portal)
    async with job_lifespan(app):
        yield
```

**Existing `create_app` pattern** (lines 41-62):
```python
def create_app() -> FastAPI:
    app = FastAPI(...)
    
    # REMOVE: app.add_middleware(CORSMiddleware, ...) and import
    # ADD: middleware and events router before StaticFiles mount
    
    app.add_middleware(NoStoreApiMiddleware)  # New middleware class
    
    app.include_router(api_router, prefix="/api")
    app.include_router(events.router, prefix="/api")  # New events router
    
    if WEB_DIST.exists():
        app.mount("/", SpaStaticFiles(directory=WEB_DIST, html=True), name="web")
    
    return app
```

**NoStoreApiMiddleware class** (add to main.py before create_app):
```python
from starlette.datastructures import MutableHeaders

class NoStoreApiMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return

        async def _send(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(raw=message.setdefault("headers", []))
                headers["cache-control"] = "no-store"
            await send(message)

        await self.app(scope, receive, send=_send)
```

**SpaStaticFiles subclass** (add to main.py before create_app):
```python
from fastapi.staticfiles import StaticFiles

class SpaStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            if path.startswith("assets/"):
                response.headers["cache-control"] = "public, max-age=31536000, immutable"
            elif path in ("index.html", "") or path.endswith(".html"):
                response.headers["cache-control"] = "no-store, must-revalidate"
            else:
                response.headers["cache-control"] = "no-cache"
        return response
```

---

### `app/web/src/hooks/useUploadProgress.ts` (React hook, request-response)

**Analog:** `app/web/src/main.tsx:20-44` (existing `refresh` callback + `useEffect` polling)

**Polling hook pattern** (from main.tsx):
```typescript
const refresh = React.useCallback(async () => {
  const uploadParams = selectedUpload ? `?upload_id=${selectedUpload}` : "";
  // ... fetch + state updates
}, [selectedUpload]);

React.useEffect(() => {
  refresh();
  const timer = window.setInterval(refresh, 3000);
  return () => window.clearInterval(timer);
}, [refresh]);
```

**New SSE hook pattern** (adapting the polling structure):
```typescript
import React from "react";
import type { UploadEvent, UploadProgress } from "../types/api";

const TERMINAL_STATUSES = ["completed", "failed", "corrupted"] as const;

export function useUploadProgress(uploadId?: string): UploadProgress | null {
  const [state, setState] = React.useState<UploadProgress | null>(null);

  React.useEffect(() => {
    if (!uploadId) {
      setState(null);
      return;
    }

    const es = new EventSource(`/api/uploads/${uploadId}/events`);

    es.onmessage = (ev) => {
      const data = JSON.parse(ev.data) as UploadEvent;
      setState((prev) => ({
        status: data.status,
        processed: Math.max(prev?.processed ?? 0, data.processed),
        total: data.total ?? prev?.total ?? null,
        high_impact: data.high_impact,
      }));
      if (TERMINAL_STATUSES.includes(data.status)) {
        es.close();
      }
    };

    es.onerror = () => {
      // Browser handles reconnect; no-op
    };

    return () => es.close();
  }, [uploadId]);

  return state;
}
```

**Key features matching polling pattern:**
- `useState` for state management
- `useEffect` with dependency tracking
- Cleanup function on unmount (`es.close()`)
- Error handling (silent, browser manages reconnect)

---

### `app/web/src/main.tsx` modification (App + Overview components, CRUD read + state)

**Analog:** `app/web/src/main.tsx:10-176` (existing App + Overview)

**Existing refresh pattern** (lines 20-44) — rewrite per D-15:
```typescript
// OLD (Promise.all — fails wholesale):
const [uploadsRes, variantsRes, densityRes, diagnosticsRes] = await Promise.all([
  fetch("/api/uploads"),
  fetch(`/api/variants${uploadParams}...`),
  fetch(`/api/density${uploadParams}`),
  fetch("/api/diagnostics")
]);

// NEW (Promise.allSettled + per-endpoint):
const refresh = React.useCallback(async () => {
  const ctl = new AbortController();
  const uploadParams = selectedUpload ? `?upload_id=${selectedUpload}` : "";
  const opts = { signal: ctl.signal };

  const results = await Promise.allSettled([
    fetch("/api/uploads", opts).then((r) => r.json()),
    fetch(`/api/variants${uploadParams}${uploadParams ? "&" : "?"}high_impact_only=false&limit=80`, opts).then((r) => r.json()),
    fetch(`/api/density${uploadParams}`, opts).then((r) => r.json()),
    fetch("/api/diagnostics", opts).then((r) => r.json()),
  ]);

  if (results[0].status === "fulfilled") setUploads(results[0].value.uploads ?? []);
  if (results[1].status === "fulfilled") setVariants(results[1].value.variants ?? []);
  if (results[2].status === "fulfilled") setDensity(results[2].value.density ?? []);
  if (results[3].status === "fulfilled") setDiagnostics(results[3].value);

  return () => ctl.abort();
}, [selectedUpload]);
```

**Add focusedChrom state** (new state in App):
```typescript
const [focusedChrom, setFocusedChrom] = React.useState<string | null>(null);
```

**Thread focusedChrom to Overview component** (existing component call):
```typescript
<Overview
  activeUpload={activeUpload}
  density={density}
  diagnostics={diagnostics}
  highImpact={highImpact}
  variants={variants}
  explanations={explanations}
  onExplain={explainVariant}
  focusedChrom={focusedChrom}
  onFocusedChromChange={setFocusedChrom}
/>
```

**Update Overview signature** (lines 150-176):
```typescript
function Overview({
  activeUpload,
  density,
  diagnostics,
  highImpact,
  variants,
  explanations,
  onExplain,
  focusedChrom,
  onFocusedChromChange
}: {
  activeUpload?: UploadStatus;
  density: DensityBin[];
  diagnostics: Diagnostics | null;
  highImpact: Variant[];
  variants: Variant[];
  explanations: Record<string, ExplainResponse | string>;
  onExplain: (variantId: string) => void;
  focusedChrom: string | null;
  onFocusedChromChange: (chrom: string | null) => void;
}) {
  const displayed = focusedChrom
    ? (highImpact.length ? highImpact : variants).filter((v) => v.chrom === focusedChrom)
    : (highImpact.length ? highImpact : variants.slice(0, 8));

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1.25fr)_minmax(360px,0.75fr)]">
      <div className="space-y-5">
        <StatsStrip ... />
        <SymbolicDnaMap density={density} focusedChrom={focusedChrom} onFocusedChromChange={onFocusedChromChange} />
      </div>
      <FindingCards variants={displayed} ... />
    </div>
  );
}
```

**Update SymbolicDnaMap** (existing lines 221-262):
```typescript
function SymbolicDnaMap({
  density,
  focusedChrom,
  onFocusedChromChange
}: {
  density: DensityBin[];
  focusedChrom: string | null;
  onFocusedChromChange: (chrom: string | null) => void;
}) {
  // ... existing SVG setup ...
  
  // Add to circle element:
  <circle
    key={`${chrom}-${binIndex}`}
    cx={x}
    cy={y}
    r={radius}
    fill={color}
    opacity="0.78"
    onClick={() => onFocusedChromChange(chrom)}
    style={{ cursor: "pointer" }}
    tabIndex={0}
    onKeyDown={(e) => {
      if (e.key === "Enter" || e.key === " ") {
        onFocusedChromChange(chrom);
      }
    }}
  />
  
  // Add to line element:
  <line
    x1="70"
    x2="880"
    y1={y}
    y2={y}
    stroke={focusedChrom === chrom ? "#0f766e" : "#cbd5e1"}
    strokeWidth="8"
    strokeLinecap="round"
    onClick={() => onFocusedChromChange(chrom)}
    style={{ cursor: "pointer" }}
    tabIndex={0}
    onKeyDown={(e) => {
      if (e.key === "Enter" || e.key === " ") {
        onFocusedChromChange(chrom);
      }
    }}
  />
}
```

**Add filter pill** (in Overview, above FindingCards):
```typescript
{focusedChrom && (
  <div className="mb-3 inline-block rounded-sm border-l-4 border-amber-500 bg-amber-50 px-3 py-2 text-sm font-medium text-amber-900">
    Showing chr{focusedChrom}{" "}
    <button
      onClick={() => onFocusedChromChange(null)}
      aria-label="Clear chromosome filter"
      className="ml-2 cursor-pointer hover:opacity-70"
    >
      ×
    </button>
  </div>
)}
```

**Update StatsStrip** (lines 178-206) to consume SSE hook:
```typescript
function StatsStrip({
  activeUpload,
  diagnostics,
  variants,
  highImpact,
  selectedUpload  // NEW: passed from App
}: {
  activeUpload?: UploadStatus;
  diagnostics: Diagnostics | null;
  variants: Variant[];
  highImpact: Variant[];
  selectedUpload?: string;  // NEW
}) {
  const liveProgress = useUploadProgress(selectedUpload);  // NEW
  
  const progressTotal = (liveProgress?.total ?? activeUpload?.total_variants) || (liveProgress?.processed ?? activeUpload?.processed_variants) || 1;
  const progress = (liveProgress?.processed ?? activeUpload?.processed_variants ?? 0) / progressTotal * 100;

  return (
    <div className="grid gap-3 md:grid-cols-4">
      <Metric icon={<Activity />} label="Processing" value={activeUpload?.status ?? "idle"} detail={activeUpload?.filename ?? "No VCF loaded"} />
      <Metric icon={<Database />} label="Stored variants" value={diagnostics?.storage.variant_count ?? variants.length} detail={`${highImpact.length} high-impact in view`} />
      <Metric icon={<Sparkles />} label="Local AI" value={diagnostics?.ollama.ok ? "connected" : "offline"} detail={diagnostics?.ollama.default_model ?? "llama3"} />
      <div className="metric">
        <div className="metric-label">Worker progress</div>
        <div className="mt-2 h-3 overflow-hidden rounded-sm bg-slate-200">
          <div className="h-full bg-emerald-600 transition-all" style={{ width: `${Math.min(100, progress)}%` }} />
        </div>
        <p className="mt-2 text-xs text-muted-foreground">{liveProgress?.processed ?? activeUpload?.processed_variants ?? 0} variants processed</p>
      </div>
    </div>
  );
}
```

---

### `app/web/src/types/api.ts` modification (TypeScript types, schema definition)

**Analog:** `app/web/src/types/api.ts:1-83` (existing type exports)

**Widen UploadStatus.status** (line 4):
```typescript
export type UploadStatus = {
  upload_id: string;
  filename: string;
  status: "queued" | "processing" | "completed" | "failed" | "corrupted";  // ADD: "corrupted"
  total_variants: number;
  processed_variants: number;
  high_impact_variants: number;
  error_message?: string | null;
  next_steps?: string | null;
  created_at: string;
  completed_at?: string | null;
};
```

**Add UploadEvent type** (new, after UploadStatus):
```typescript
export type UploadEvent = {
  upload_id: string;
  status: "queued" | "processing" | "completed" | "failed" | "corrupted";
  processed: number;
  total: number | null;
  high_impact: number;
  ts: string;
};
```

**Add UploadProgress type** (new, after UploadEvent):
```typescript
export type UploadProgress = {
  status: UploadEvent["status"];
  processed: number;
  total: number | null;
  high_impact: number;
};
```

---

### `requirements.txt` modification (dependency manifest, config)

**Analog:** `requirements.txt` (existing pinning pattern)

**Add single line**:
```
sse-starlette>=2,<3
```

Insert after any existing line or at the end. No version bumps to other dependencies this phase.

---

## Shared Patterns

### Module-Level Logger Pattern
**Source:** `app/api/routes.py:1-2`, `app/core/jobs.py:1`, `app/core/vcf_parser.py:1-14`  
**Apply to:** All new Python modules in Phase 4 (`app/api/events.py`)

```python
import logging

logger = logging.getLogger(__name__)
```

No `print` statements. All logging via `logger.info()`, `logger.warning()`, `logger.exception()`.

---

### Dict Return Types (No Pydantic)
**Source:** `app/api/routes.py:30-138` (all handlers)  
**Apply to:** All new and modified routes

```python
def handler() -> dict[str, Any]:
    return {"key": value, ...}
```

Not:
```python
from pydantic import BaseModel
class ResponseModel(BaseModel): ...
def handler() -> ResponseModel: ...
```

---

### FastAPI Router Registration
**Source:** `main.py:57` (existing pattern)  
**Apply to:** SSE router registration

```python
app.include_router(api_router, prefix="/api")
app.include_router(events.router, prefix="/api")  # New sibling
```

Register **before** the StaticFiles mount to avoid SPA catch-all shadowing API routes.

---

### Async Context Manager for Lifespan
**Source:** `main.py:24-38` (existing lifespan), `app/core/jobs.py:26-35` (job_lifespan)  
**Apply to:** Portal setup in Phase 4

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Setup
    async with nested_context():
        yield
    # Teardown
```

Portal wrapping order ensures cleanup is automatic via context manager exit.

---

### React useCallback + useEffect Polling
**Source:** `app/web/src/main.tsx:20-44`  
**Apply to:** `useUploadProgress` hook and `refresh` rewrite

```typescript
const handler = React.useCallback(async () => {
  // async logic
}, [dependency]);

React.useEffect(() => {
  handler();
  const timer = window.setInterval(handler, 3000);
  return () => window.clearInterval(timer);
}, [handler]);
```

Cleanup function returns from `useEffect` for proper unmount semantics.

---

### TypeScript Type Exports (Hand-Maintained)
**Source:** `app/web/src/types/api.ts:1-83`  
**Apply to:** `UploadEvent` and `UploadProgress` additions

```typescript
export type TypeName = {
  field1: type1;
  field2: type2 | null;
};
```

No runtime code generation; types are editorial. Maintain alongside Python API responses.

---

## No Analog Found

None. All files have strong patterns in the existing codebase.

---

## Metadata

**Analog search scope:** `app/api/*.py`, `app/core/*.py`, `main.py`, `app/web/src/**/*.ts`, `app/web/src/**/*.tsx`, `requirements.txt`

**Files scanned:** 15 existing files  

**Pattern extraction date:** 2026-04-24  

**Confidence level:** HIGH — all analogs are self-analogs (existing patterns in the same codebase) or direct role matches (e.g., routes.py → events.py, main.tsx polling → useUploadProgress hook).

---

## Summary of Key Patterns

| Pattern | Key Files | Why It Matters |
|---------|-----------|----------------|
| **SSE endpoint + broadcaster** | `app/api/events.py` analog: `app/api/routes.py` | Router shape; dict returns; logger pattern |
| **Portal sync→async bridge** | `app/core/jobs.py` analog: itself | Wrapping order; lifespan ownership |
| **Publish callsites** | `app/core/vcf_parser.py` analog: itself + `update_upload_status` calls | Exact locations (processing start, batch, completed, failed) |
| **Density materialization** | `app/core/database.py` analog: itself (initialize_database DDL) | Idempotent CREATE TABLE IF NOT EXISTS; composite PK |
| **Middleware + StaticFiles subclass** | `main.py` analog: itself | Registration order (middleware before mount); response hook |
| **SSE hook + allSettled polling** | React hook analog: main.tsx polling; refresh rewrite analog: itself | useState + useEffect + cleanup; per-endpoint state update |
| **Type widening** | `app/web/src/types/api.ts` analog: itself | Hand-maintained; additive only (no breaking changes) |

---

*Pattern mapping generated: 2026-04-24*  
*All analogs verified in codebase*  
*Ready for planning*
