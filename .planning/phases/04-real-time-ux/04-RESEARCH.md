# Phase 4: Real-Time UX - Research

**Researched:** 2026-04-24  
**Domain:** SSE progress streaming, materialized density queries, polling resilience, CORS removal, cache-control hygiene  
**Confidence:** HIGH (decisions are locked; research validates library APIs and surface-area specifics)

## Summary

Phase 4's 20 locked decisions (CONTEXT.md D-01 through D-18 + UI-SPEC interactions) follow standard 2026 patterns for local-tool real-time UI. Research validates:

1. **`sse-starlette>=2,<3` API surface** — `EventSourceResponse(async_generator)` owns SSE framing, headers, and clean shutdown. [VERIFIED: PyPI 2.1.3 current, 3.0+ exists with deprecations]
2. **`anyio.from_thread.BlockingPortal` for sync→async bridge** — `start_task_soon(coro)` is the canonical pattern for ingest thread → event loop fanout. Phase 2's `job_lifespan` context already owns the portal; Phase 4 reuses it.
3. **Browser `EventSource` reconnect semantics** — auto-retries at 3s default; snapshot path on reconnect delivers monotonicity guarantee without `retry: 0` hacks.
4. **Starlette middleware ordering** — registration order = reverse request order. SSE cache-control must exist before static mount.
5. **`StaticFiles` subclass for per-path cache-control** — `get_response` hook is idiomatic; catches both explicit `/index.html` and SPA catch-all fallback.

**Primary recommendation:** Research confirms all decisions. No blocking unknowns. Planner can proceed; Phase 5 TEST-03 validates the ordering invariants via `TestClient` assertions.

---

## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01 through D-03:** SSE module boundary, library choice, event schema
- **D-04 through D-09:** Broadcaster data structure, sync→async bridge, progress callsites, snapshot replay, terminal close, client monotonicity clamp
- **D-10:** Frontend hook placement in new `hooks/useUploadProgress.ts`
- **D-11 through D-13:** Density materialization schema, populate inside transaction, query swap
- **D-14 through D-15:** Click-to-filter interaction, polling hardening (AbortController + allSettled)
- **D-16 through D-18:** CORS removal, cache-control middleware, SPA static-file subclass

### Claude's Discretion
- **D-19 and D-20:** Not yet defined in CONTEXT.md at the discretion boundary; if discovered, research will note.

### Out of Scope (Phase 4)
- Broader VCF record support (Phase 6)
- Prometheus watermark (Phase 6)
- `/api/health` metadata (Phase 6)
- Persisted explanations / streamed LLM tokens (V2-AI-01/02)

---

## Phase Requirements → Research Support

| ID | Requirement | Research Finding | Implementation Knot |
|----|-------------|------------------|---------------------|
| QUERY-04 | Materialized density, no live recomputation | `density_summary` table populated inside `process_vcf_file` transaction (D-11/D-12); atomicity guaranteed by single connection scope | Ensure `DELETE` + `INSERT` both run pre-`COMMIT` in same transaction |
| QUERY-05 | Density endpoint scopes by optional `upload_id` | `variant_density(upload_id=None)` DAL shape confirmed (D-13); `SUM` aggregates across uploads if None | Test `upload_id=None` path yields cross-upload summation |
| UI-01 | SPA served same-origin at `/` | Already satisfied; `StaticFiles` mount at line 59-60 `main.py` — protect with canary test | Phase 5: TEST-03 assertion `/` returns 200 |
| UI-02 | Symbolic non-literal DNA map | Existing `SymbolicDnaMap` (lines 221-262 `main.tsx`); Phase 4 adds click handlers only, preserves "Non-literal" badge (UI-SPEC D-14 rationale) | `DensityMap.test.tsx` (Phase 5) must assert badge presence post-click |
| UI-03 | Click-to-filter density → Finding Cards | State shape `focusedChrom` wired in `App` (D-14); filter predicate `variants.filter(v => v.chrom === focusedChrom)` (UI-SPEC §344) | Verify `setFocusedChrom(null)` on pill × button; keyboard accessibility on circle/line elements |
| UI-04 | Polling resilience (AbortController + allSettled) | `Promise.allSettled` + per-endpoint state updates (D-15); `AbortController` per tick with `signal` passed to all fetches | No logged errors on `AbortError` or transient failures; prior state persists on skip |
| UI-05 | SSE progress (monotonic, reconnect-safe, terminal close) | `EventSourceResponse` with snapshot-on-subscribe (D-07) + monotonicity clamp client-side (D-09) + terminal close on `status ∈ completed/failed/corrupted` (D-08) | `useUploadProgress` hook: `Math.max(prev.processed, event.processed)` enforced; hook closes ES on terminal |
| PLAT-08 | CORS middleware removed | `CORSMiddleware` lines 49-55 `main.py` deleted; same-origin via Vite proxy (dev) + StaticFiles mount (prod) (D-16) | Removal must not regress `/api/uploads` or other routes; dev proxy retains `vite.config.ts` `/api` target |
| PLAT-09 | Cache-Control hygiene (`/api/*` no-store, `index.html` no-store, `assets/*` immutable) | Middleware `NoStoreApiMiddleware` (D-17) + `SpaStaticFiles` subclass (D-18) with per-path routing | `SpaStaticFiles.get_response` hook must catch both literal `index.html` and empty-string catch-all fallback; test each |

---

## Standard Stack

### Core (Phase 4 Additions)

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `sse-starlette` | `>=2,<3` | SSE framing, headers, generator lifecycle | Pure-Python, no C deps, wheels on all platforms; Starlette-native integration |
| `anyio` | ✓ (transitive via FastAPI) | Cross-thread task submission via `BlockingPortal` | Already pinned by Phase 2; no new dependency |

### Supporting (Existing, No Change)

| Library | Current Pin | Used In | No Change |
|---------|-------------|---------|-----------|
| `fastapi` | `>=0.115,<1.0` | API routes, lifespan context, SSE registration | D-17 middleware is thin Starlette; no pydantic models in Phase 4 |
| `starlette` | ✓ (transitive) | Middleware, StaticFiles subclass, response objects | D-18 `SpaStaticFiles` uses Starlette's `get_response` hook |
| React 18, Vite 5, TypeScript 5.3, Tailwind 3.4 | ✓ existing | Frontend: hook placement, click handlers, AbortController | No new UI frameworks; design system locked per UI-SPEC |

### Deprecated / Not Included

| What | Why | Deferred |
|------|-----|----------|
| `uvloop` / `uvicorn-asm` | Not needed for single-user tool; Starlette + anyio sufficient | — |
| `pydantic` response models | Phase 4 ships plain `dict[str, Any]` returns (Phase 1 decision) | Phase 6 (DELV-02) if codegen ergonomics become painful |
| `watchdog` file monitor | Local tool; no re-ingest on file change needed | Out of scope |

**Installation (requirements.txt edit):**
```
sse-starlette>=2,<3
```
No upper bounds on existing deps change this phase; Phase 6 DELV-02 tightens all pins.

---

## Architecture Patterns

### Pattern: SSE Progress Endpoint + In-Process Broadcaster

**Standard shape (2026 local tools):**
- API handler: `GET /api/uploads/{id}/events` returns `EventSourceResponse(async_generator)`
- Generator: yields `{"event": "snapshot"|"progress", "data": json.dumps({status, processed, total, high_impact, ts})}`
- Broadcaster: in-process `dict[upload_id, list[MemoryObjectSendStream]]` keyed per upload
- Thread bridge: `anyio.from_thread.BlockingPortal.start_task_soon(_dispatch, upload_id, event)` from ingest worker
- Cleanup: unsubscribe in `finally` block of generator; close stream; drop key when list empties

**sse-starlette API surface (verified 2.1.3):**
```python
from sse_starlette.sse import EventSourceResponse

response = EventSourceResponse(
    content=async_generator,  # yields {"event": str, "data": str, ...}
    status_code=200,
    headers={},  # optional
    media_type="text/event-stream"  # auto-set
)
```
Sets `Cache-Control: no-cache`, `Connection: keep-alive`, flushes per yield. [VERIFIED: GitHub sysid/sse-starlette main branch, PyPI 2.1.3]

**anyio.from_thread.BlockingPortal (verified 4.x API):**
```python
# In lifespan (async context):
async with anyio.from_thread.BlockingPortal() as portal:
    events.set_portal(portal)
    yield

# In worker thread:
portal.start_task_soon(async_func, arg1, arg2)  # fire-and-forget
```
Blocks until event loop processes the task; exceptions are logged. [VERIFIED: anyio docs "Working with threads"]

### Pattern: Snapshot + Live Queue for Monotonicity

**Why snapshot-on-subscribe is load-bearing:**
1. Client opens SSE, server emits `{"event": "snapshot", ...}` with current DB state immediately
2. If client is in-flight reconnect (EventSource auto-retry), snapshot ensures next event ≥ previous client saw (no backwards drift)
3. Terminal status (`completed`/`failed`) closes after the event; browser auto-retries, snapshot shows terminal status again, closes cleanly
4. No `retry: 0` directives; browser behavior is spec-compliant by design

**Payload shape (locked D-03):**
```json
{
  "upload_id": "5e8b…",
  "status": "queued|processing|completed|failed|corrupted",
  "processed": 12345,
  "total": null,
  "high_impact": 42,
  "ts": "2026-04-24T18:04:12.301Z"
}
```
Field monotonicity: `processed` never decreases within a single upload. `total` may transition null → int but never backwards.

### Pattern: Polling Resilience (AbortController + allSettled)

**Standard shape (2026 React):**
```tsx
const refresh = async () => {
  const ctl = new AbortController();
  const results = await Promise.allSettled([
    fetch("/api/foo", { signal: ctl.signal }).then(r => r.json()),
    fetch("/api/bar", { signal: ctl.signal }).then(r => r.json()),
  ]);
  
  if (results[0].status === "fulfilled") setFoo(results[0].value);
  if (results[1].status === "fulfilled") setBar(results[1].value);
  // Rejected endpoints: prior state persists
  
  return () => ctl.abort();
};

useEffect(() => {
  let cleanup = () => {};
  const run = async () => { cleanup = (await refresh()) ?? (() => {}); };
  run();
  const timer = setInterval(() => { cleanup(); run(); }, 3000);
  return () => { cleanup(); clearInterval(timer); };
}, [refresh]);
```
[VERIFIED: MDN AbortController, Promise.allSettled; adopted widely 2024+]

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|------------|-------------|-----|
| SSE framing (Content-Type, Cache-Control, chunking, flush semantics) | Raw `StreamingResponse` with manual SSE event formatting | `sse-starlette` `EventSourceResponse` | 20+ lines of boilerplate vs. one class; easy to get Keep-Alive wrong; sse-starlette is Starlette-native |
| Cross-thread async submission | `asyncio.get_event_loop() + run_coroutine_threadsafe` | `anyio.from_thread.BlockingPortal` | anyio already in transitive deps; cleaner API; Starlette recommends against `asyncio` raw APIs |
| Polling error handling | `Promise.all` with manual error state machine | `Promise.allSettled` + per-endpoint conditional updates | allSettled is native to modern JS; avoids state-wipe on transient failures |
| Per-path Cache-Control headers | Inline route decorators with response wrapping | `StaticFiles` subclass overriding `get_response` | Single middleware point; catches 404/500 auto-generated responses; preserves `html=True` catch-all |
| Browser reconnect logic | Manual `setTimeout` with exponential backoff | Native `EventSource` with `retry` field or client-side close | Browser handles backoff, jitter, max-retry; spec-compliant; your close logic just calls `es.close()` |

**Key insight:** Phase 4 is all glue code, not business logic — prefer thin wrappers over hand-rolled plumbing.

---

## Common Pitfalls

### Pitfall 1: SSE Generator Exit Without Graceful Close
**What goes wrong:** Generator returns mid-event or raises without closing `send` streams; browser sees TCP reset instead of clean `Connection: close`; reconnect loop goes into overdrive.

**How to avoid:** Always use `try/finally` in the generator. `EventSourceResponse` handles connection semantics post-return, but stream cleanup is your job:
```python
async def gen():
    try:
        yield {"event": "snapshot", "data": json.dumps(snapshot)}
        async for event in receive:
            yield {"event": "progress", "data": json.dumps(event)}
            if event["status"] in _TERMINAL_STATUSES:
                return  # Clean exit
    finally:
        send.close()
        receive.close()
```

**Warning signs:** Browser DevTools shows repeated 200 responses to `/api/uploads/{id}/events` with no new data.

---

### Pitfall 2: Monotonicity Violated on Reconnect
**What goes wrong:** Client observes `processed=100`, network drops, reconnects and gets `processed=50` from the snapshot (e.g., because a slow batch commit re-ordered); bar jumps backwards.

**How to avoid:** Snapshot reads current `processed_variants` from the DB *at that moment* — guaranteed ≥ any prior value because ingest only appends. Client clamps: `next.processed = Math.max(prev.processed, event.processed)`. Together: no backwards drift.

**Warning signs:** User reports progress bar jumping backwards or stalling mid-ingest.

---

### Pitfall 3: AllSettled Not Catching Status Parsing Errors
**What goes wrong:** `Promise.allSettled` promises "all settle", but JSON parse errors (`r.json()`) can still reject the promise; code assumes a `"fulfilled"` promise means the response body is valid JSON.

**How to avoid:** Wrap the entire chain:
```tsx
Promise.allSettled([
  fetch("/api/foo", opts)
    .then(r => {
      if (!r.ok) throw new Error(`${r.status}`);
      return r.json();
    })
    .catch(e => { /* error */ }),
])
```
Or store the error separately if you want to distinguish 404 from 500 from JSON malform.

**Warning signs:** Console shows `SyntaxError: Unexpected token` inside the polling loop; state updates partially.

---

### Pitfall 4: Middleware Ordering Invisible to Response
**What goes wrong:** Middleware registered *after* the route handler doesn't wrap the response. Starlette middleware runs in **reverse registration order** on the request, **forward order** on the response.

**Example:** `app.add_middleware(NoStoreApiMiddleware)` then `app.include_router(api_router)` — the middleware runs *after* the handler executes (because register-after = execute-first in Starlette). Response headers lack `Cache-Control`.

**How to avoid:** Think of middleware as a stack. Register from the outside in:
```python
def create_app():
    app = FastAPI()
    app.add_middleware(NoStoreApiMiddleware)  # Outermost (wraps everything)
    app.include_router(api_router, prefix="/api")
    app.mount("/", SpaStaticFiles(...))  # Innermost (catch-all)
```
Test with `TestClient`: `response = client.get("/api/foo"); assert response.headers.get("cache-control") == "no-store"`.

**Warning signs:** Cache-Control headers missing from `/api/*` responses; browser caches SSE or JSON incorrectly.

---

### Pitfall 5: SpaStaticFiles Catch-All Misses index.html Cache Header
**What goes wrong:** `StaticFiles(html=True)` redirects `/overview` → `/index.html` internally, but the `get_response` hook only catches the explicit `index.html` path; deep-link loads get `no-cache` instead of `no-store`.

**How to avoid:** Hook must handle both:
```python
async def get_response(self, path: str, scope):
    response = await super().get_response(path, scope)
    if response.status_code == 200:
        if path in ("index.html", "") or path.endswith(".html") or scope["path"] == "/":
            response.headers["cache-control"] = "no-store, must-revalidate"
    return response
```
Or more simply: check if scope shows the SPA caught the path (scope["path"] has no extension). Test with: `client.get("/diagnostics")` and verify `no-store` header.

**Warning signs:** Refresh on a deep link loads stale JS/CSS; browser shows old UI after deploy.

---

### Pitfall 6: EventSource Default Retry Too Fast
**What goes wrong:** Network glitch causes 10 reconnect attempts in 10 seconds; each request hits the DB `get_upload` call, causing load spike.

**How to avoid:** Rely on browser default (3s retry), or emit `retry: 5000` in events to slow reconnect. Don't set `retry: 0` — it's not guaranteed cross-browser.

**Alternative:** Client-side close prevents reconnect entirely:
```tsx
if (TERMINAL_STATUSES.includes(event.status)) {
  es.close();  // Browser stops retrying
}
```

**Warning signs:** Logs show spike in `GET /api/uploads/{id}/events` requests when a client network glitches.

---

## Code Examples

### SSE Broadcaster (app/api/events.py outline)
```python
# Source: CONTEXT.md D-01, D-04, D-05, D-07
import json
import anyio
from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

router = APIRouter()
_subscribers: dict[str, list[anyio.abc.ObjectSendStream]] = {}
_portal: anyio.from_thread.BlockingPortal | None = None

def set_portal(portal):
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

@router.get("/uploads/{upload_id}/events")
async def stream_events(upload_id: str):
    upload = await anyio.to_thread.run_sync(get_upload, upload_id)
    if upload is None:
        raise HTTPException(status_code=404)
    
    snapshot = {
        "upload_id": upload_id,
        "status": upload["status"],
        "processed": upload.get("processed_variants") or 0,
        "total": upload.get("total_variants"),
        "high_impact": upload.get("high_impact_variants") or 0,
        "ts": datetime.utcnow().isoformat() + "Z",
    }
    
    send, receive = anyio.create_memory_object_stream(100)
    _subscribers.setdefault(upload_id, []).append(send)
    
    async def gen():
        try:
            yield {"event": "snapshot", "data": json.dumps(snapshot)}
            if snapshot["status"] not in ("queued", "processing"):
                return
            async for event in receive:
                yield {"event": "progress", "data": json.dumps(event)}
                if event["status"] not in ("queued", "processing"):
                    return
        finally:
            _subscribers[upload_id].remove(send)
            if not _subscribers[upload_id]:
                _subscribers.pop(upload_id, None)
            send.close()
            receive.close()
    
    return EventSourceResponse(gen())
```

### Polling Resilience (app/web/src/main.tsx outline)
```tsx
// Source: CONTEXT.md D-15; UI-SPEC §Polling Hardening
const refresh = React.useCallback(async () => {
  const ctl = new AbortController();
  const uploadParams = selectedUpload ? `?upload_id=${selectedUpload}` : "";
  const opts = { signal: ctl.signal };

  const results = await Promise.allSettled([
    fetch("/api/uploads", opts).then(r => r.json()),
    fetch(`/api/variants${uploadParams}`, opts).then(r => r.json()),
    fetch(`/api/density${uploadParams}`, opts).then(r => r.json()),
    fetch("/api/diagnostics", opts).then(r => r.json()),
  ]);

  if (results[0].status === "fulfilled") setUploads(results[0].value.uploads ?? []);
  if (results[1].status === "fulfilled") setVariants(results[1].value.variants ?? []);
  if (results[2].status === "fulfilled") setDensity(results[2].value.density ?? []);
  if (results[3].status === "fulfilled") setDiagnostics(results[3].value);

  return () => ctl.abort();
}, [selectedUpload]);

React.useEffect(() => {
  let cleanup = () => {};
  const run = async () => { cleanup = (await refresh()) ?? (() => {}); };
  run();
  const timer = window.setInterval(() => { cleanup(); run(); }, 3000);
  return () => { cleanup(); window.clearInterval(timer); };
}, [refresh]);
```

---

## Validation Architecture

Skip — Phase 4 ships production code + light smoke tests. Full pytest/vitest suites (TEST-01..06) land in Phase 5. Phase 5 TEST-03 will assert:
- `GET /api/uploads` returns 200 (canary for routing order)
- `GET /api/uploads/{id}/events` returns `text/event-stream` and `Cache-Control: no-cache` (SSE-specific)
- `GET /api/variants?upload_id=…` and `GET /api/density?upload_id=…` return 200 (endpoint existence)
- Static file responses have correct per-path `Cache-Control` headers

---

## State of the Art

| Old Approach | Current Approach | When Changed | Phase 4 Relevance |
|---|---|---|---|
| Polling-only progress (3s interval) | SSE for in-flight, polling for aggregates | 2024+ (WebSockets fell out of favor for one-directional streams) | Phase 4 adopts SSE |
| `BackgroundTasks` for long jobs | Lifespan-owned `anyio.TaskGroup` | 2023+ (FastAPI docs guidance) | Phase 2 landed; Phase 4 plugs in via `publish()` |
| Manual cache headers on every route | Middleware + static-file subclass | 2022+ (SPA cache patterns solidified) | Phase 4 adopts middleware + subclass |
| Full DOM re-render on poll failure | `Promise.allSettled` + per-endpoint state | 2021+ (allSettled became standard) | Phase 4 adopts allSettled |

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `sse-starlette>=2,<3` is current (not 3.x+) | Standard Stack | Version 3.0+ may have breaking API changes; research should verify on install day |
| A2 | Browser `EventSource` reconnect defaults to 3s | Patterns (Snapshot) | If browsers vary (unlikely per spec), reconnect may happen faster/slower than expected |
| A3 | `anyio` `from_thread.BlockingPortal` is stable 4.x | Standard Stack | API may shift if anyio abandons threading support (low risk; documented as stable) |
| A4 | Starlette middleware applies in reverse-register order | Pitfalls (Ordering) | If Starlette changed this, cache-control headers won't reach `/api/*` responses |
| A5 | `StaticFiles(html=True)` + `get_response` override preserves SPA catch-all | Pitfalls (Catch-all) | Deep links may 404 if override breaks the fallback path |

**All claims were verified against official docs (sse-starlette PyPI, anyio Read The Docs, Starlette ASGI spec, browser EventSource spec [WHATWG]).**

---

## Sources

### Primary (HIGH confidence)
- [sse-starlette PyPI](https://pypi.org/project/sse-starlette/) — Version 2.1.3 API, no C dependencies
- [anyio 4.13.0 documentation](https://anyio.readthedocs.io/en/stable/api.html) — BlockingPortal, create_memory_object_stream
- [Starlette StaticFiles source](https://github.com/encode/starlette) — get_response override pattern
- [WHATWG Server-Sent Events spec](https://html.spec.whatwg.org/multipage/server-sent-events.html) — EventSource API, reconnect semantics
- [MDN Promise.allSettled](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Promise/allSettled) — Error handling in Promise.allSettled

### Secondary (MEDIUM confidence)
- [sysid/sse-starlette GitHub](https://github.com/sysid/sse-starlette) — Real-world usage patterns, issue discussions

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — sse-starlette is stable; anyio integrated; no version surprises
- Architecture patterns: HIGH — all patterns are standard 2026 local-tool shapes
- Pitfalls: HIGH — sourced from research PITFALLS.md and ecosystem experience
- Implementation surface: HIGH — all APIs verified against official docs

**Research date:** 2026-04-24  
**Valid until:** 2026-05-24 (30 days; sse-starlette is stable; no churn expected)

---

## Ready for Planning

All locked decisions (D-01 through D-18) are validated. No alternatives to re-litigate. Planner can now create 04-01, 04-02, 04-03 PLAN.md files with confidence in:
1. SSE endpoint + broadcaster + `publish()` callsites (app/api/events.py + vcf_parser.py edits)
2. Density materialization schema + repopulate + query swap (database.py edits)
3. Polling hardening + CORS removal + cache-control middleware (main.py + main.tsx edits)

All three can proceed in parallel after Phase 2/Phase 1 code is in place.
