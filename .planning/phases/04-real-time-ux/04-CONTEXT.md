# Phase 4: Real-Time UX - Context

**Gathered:** 2026-04-24
**Status:** Ready for planning
**Mode:** `--auto` (all gray areas resolved to recommended defaults; see `04-DISCUSSION-LOG.md` for full trail)

<domain>
## Phase Boundary

**What this phase delivers:** in-flight ingest feels live (SSE per upload), aggregate reads don't re-compute on every 3 s poll (materialized density with `upload_id` scoping), transient fetch failures never blank the UI, and the dev/prod origin story is coherent (CORS middleware dropped, correct `Cache-Control` on `/api/*`, `index.html`, and hashed `assets/*`).

Five observable conditions must hold at the end of this phase (quoted from ROADMAP.md §Phase 4 Success Criteria):

1. Uploading a real VCF shows sub-second, monotonic progress — the bar never drifts backwards, reconnects after a network blip, and closes cleanly on `completed` / `failed`.
2. `GET /api/density` returns in milliseconds regardless of variant count (served from `density_summary`, not live aggregation) and accepts an optional `upload_id` to scope to a single ingest.
3. Clicking a bucket on the symbolic DNA map filters the Finding Cards list to that chromosome region; the map remains symbolic and non-literal (no anatomical rendering).
4. A transient fetch failure on any polled endpoint leaves the UI intact — no empty list, no wiped diagnostics; the next successful poll restores the live state.
5. In production, both `/api/*` and the SPA are served same-origin from FastAPI with no CORS middleware loaded; `/api/*` responses carry `Cache-Control: no-store`, `index.html` is `no-store, must-revalidate`, and hashed `assets/*` are immutable.

**Out of scope this phase (belongs elsewhere):**
- Broader VCF record support (symbolic ALT, multi-sample, INFO typing, gzip-truncation classification) → **Phase 6** (INGEST-06..11).
- Prometheus watermark + persistent disclaimer + sample-name masking + UI-10 error-envelope copy → **Phase 6** (UI-06..10).
- `/api/health` metadata (`version`, `git_sha`, `started_at`, `build_id`) → **Phase 6** (PLAT-05).
- Structured logging per module, path rewriting via `Path.relative_to(DATA_DIR)` project-wide → **Phase 6** (PLAT-06, PLAT-10).
- Port-collision human-readable message → **Phase 6** (PLAT-07).
- Pytest / vitest suites — Phase 4 ships the production code + a minimum smoke test for the architectural shapes it introduces; the formal suites are **Phase 5** (TEST-01..06).
- Removal of `class-variance-authority` — **Phase 6** (DELV-04); Phase 4 does not touch `app/web/package.json` deps other than the new sse-starlette runtime dep.
- Persisted explanations per variant / streamed LLM tokens via SSE — **V2-AI-01 / V2-AI-02** (explicitly deferred; Phase 4 ships the SSE *primitive* — streaming LLM tokens over it is the v1.1 reuse target, not v1 scope).
- UI surfacing of Phase 2's `corrupted` status beyond "treat like failed" — **Phase 6** (error-envelope polish).

</domain>

<decisions>
## Implementation Decisions

### Requirements Anchored (locked by REQUIREMENTS.md — no re-litigation)

- **D-00:** Phase 4 closes REQs QUERY-04, QUERY-05, UI-01, UI-02, UI-03, UI-04, UI-05, PLAT-08, PLAT-09. Each is falsifiable; these nine are the only acceptance criteria for this phase. UI-01 (SPA served same-origin at `/`) and UI-02 (symbolic non-anatomical DNA map) are already satisfied by existing code (`main.py:59-60`, `app/web/src/main.tsx:221-262`) and must be **protected**, not rebuilt — see D-20.

### SSE Module Boundary (UI-05, ROADMAP SC #1)

- **D-01: New module `app/api/events.py` owns the SSE endpoint AND the in-process broadcaster.** Mirrors research ARCHITECTURE.md §Pattern 4 verbatim. Public surface:
  - `router` — `APIRouter` registered by `main.py` under `/api`, same prefix pattern as `app/api/routes.py`.
  - `publish(upload_id: str, event: dict[str, Any]) -> None` — thread-safe fanout called from the ingest worker thread (see D-05).
  - `stream_events(upload_id: str)` — `GET /api/uploads/{upload_id}/events` handler returning an `EventSourceResponse`.
  - Private: `_subscribers: dict[str, list[anyio.abc.ObjectSendStream]]` — per-upload fan-out registry. Each subscriber owns an `anyio.create_memory_object_stream(100)` pair; the **send end** lives in `_subscribers`, the **receive end** is awaited by the SSE generator.
  - Private: `_portal: anyio.from_thread.BlockingPortal | None` — captured once at lifespan entry (see D-05) so `publish()` can bridge sync-thread ingest code to the async event loop.

  *Rationale:* `app/core/jobs.py` owns the **Job Manager** (how ingest runs); `app/api/events.py` owns **delivery** (how progress reaches the browser). Keeping them separate means Phase 4 does not touch Phase 2's primitive. The broadcaster lives at the API layer because it is an HTTP-delivery concern, not a Truth-Layer or Explanation-Layer concern. ~60 LoC total — within research ≤50-LoC target + the portal glue.

  *Source:* REQ UI-05; ARCHITECTURE.md §Pattern 4 example (lines 283-308); ROADMAP Phase 4 Plan hint ("SSE endpoint + broadcaster + hook").

### SSE Library Choice

- **D-02: `sse-starlette>=2,<3` is added to `requirements.txt` this phase.** Provides `EventSourceResponse`, which owns the `Content-Type: text/event-stream`, `Cache-Control: no-cache`, `Connection: keep-alive` headers, flushes after each `yield`, and terminates cleanly when the generator returns. Implementing the SSE framing by hand against raw `StreamingResponse` is ~30 lines of boilerplate that duplicates what `sse-starlette` already does correctly.

  **Impact on hobbyist-install contract:** `sse-starlette` is pure-Python, has no C-extension deps, ships wheels for every Python/OS combo, and its only transitive deps (`starlette`, `anyio`) are already pinned by FastAPI. Satisfies DELV-01's "no compiler toolchain" invariant.

  **Pin lives in Phase 4's `requirements.txt` edit.** Phase 6's DELV-02 tightens the full pin set (fastapi/uvicorn/duckdb/litellm/httpx/python-multipart); Phase 4 adds **one** new line. No other runtime deps change.

  *Rationale:* SUMMARY.md §Phase 4 explicitly calls out `sse-starlette` ("SSE is ≤50 LoC with `sse-starlette`"). Research ARCHITECTURE.md §Pattern 4 uses it in the example. Rejecting it would force the planner to reimplement correct SSE framing against Starlette primitives — a code-size and correctness loss for no portability gain.

  *Source:* ARCHITECTURE.md §Pattern 4; SUMMARY.md §Phase 4 deliverables.

### Event Schema (UI-05, ROADMAP SC #1)

- **D-03: A single event shape; UI branches on the `status` field.** No separate event types. The server emits one event per publish; the browser decides whether it is progress, a status transition, or terminal.

  ```jsonc
  {
    "upload_id": "5e8b…",          // string; always set
    "status":    "processing",      // one of: queued | processing | completed | failed | corrupted
    "processed": 12345,             // int; monotonic within a single ingest
    "total":     null,              // int | null; null until ingest knows the total
    "high_impact": 42,              // int; cumulative
    "ts":        "2026-04-24T18:04:12.301Z"  // ISO-8601 UTC; server-generated
  }
  ```

  **Field semantics locked here so D-05 / D-06 / D-08 can cite them:**
  - `status` carries the state-machine node, not a free-form message. UI maps `queued|processing` → "Uploading" / "Processing", `completed|failed|corrupted` → terminal.
  - `processed` is the cumulative count of variant rows inserted into DuckDB so far (post-commit for `completed`, post-batch for `processing`). Always `>=` the previous event's `processed` value for the same `upload_id`.
  - `total` is `null` until known; for the hand-rolled streaming parser, the total is only known at EOF, so most `processing` events have `total=null` and the UI falls back to an indeterminate bar. Phase 6 may expose line-count pre-scan as a separate REQ (none in v1).
  - `ts` is informational; the client does not use it for ordering — monotonicity of `processed` is the ordering signal.
  - **No `error_message` / `next_steps` fields on the event.** Terminal `failed` / `corrupted` status tells the UI to fetch `/api/uploads/{id}` (via existing polling) for the user-facing copy. Keeps the event schema narrow and stable.

  *Rationale:* one shape = one TS type = one test. Multiple event types (`progress` / `status`) look cleaner on paper but double the test surface with zero delivered value for this scale. The UI already polls `/api/uploads` for the error-card list, so SSE does not need to carry error copy.

  *Source:* REQ UI-05 ("upload progress is monotonic — the bar never drifts backwards on retry"); ROADMAP SC #1 ("sub-second, monotonic … closes cleanly on `completed`/`failed`").

### Broadcaster Data Structure (UI-05)

- **D-04: Per-subscriber `anyio.create_memory_object_stream(100)` pair; subscriber list keyed by `upload_id`.** Concrete shape:
  ```python
  _subscribers: dict[str, list[MemoryObjectSendStream]] = {}
  _portal_holder: dict[str, anyio.from_thread.BlockingPortal] = {"portal": None}
  ```
  On subscribe: create a `(send, receive)` pair with `max_buffer_size=100`, append `send` to `_subscribers[upload_id]`, yield events from `receive` in the SSE generator, clean up in `finally` (remove `send` from the list, close both ends, drop the `upload_id` key when the list goes empty).

  On `publish(upload_id, event)`: look up the list, iterate, `send.send_nowait(event)` on each. If a subscriber's buffer is full (`anyio.WouldBlock` from `send_nowait`), **drop the event silently** — events are state snapshots; a later event supersedes a dropped one. No retry, no log spam.

  **Max buffer size 100**: generous for human progress events (batch size 1000 → ~100 events for a 100 k variant ingest). A subscriber backlogged by 100 events is already in a pathological state where dropping is safer than hanging the producer.

  *Source:* ARCHITECTURE.md §Pattern 4 example; research note "Queue max-buffer-size prevents a slow client from OOMing the server."

### Sync-Thread → Async Bridge (UI-05, Phase 2 compatibility)

- **D-05: `publish()` is callable from the ingest thread via an `anyio.from_thread.BlockingPortal` captured in `job_lifespan`.** The ingest coroutine runs the sync `process_vcf_file` via `anyio.to_thread.run_sync` (Phase 2 D-02) — the publish call-site in `vcf_parser.py` is therefore in a **worker thread**, not the event loop. `anyio.Queue.send_nowait` is not thread-safe; calling it cross-thread is undefined behavior.

  **Resolution:** a single `anyio.from_thread.BlockingPortal` is created during `job_lifespan` in `app/core/jobs.py` (Phase 2's lifespan owner) and handed to `app/api/events.py` via a module-level setter — `events.set_portal(portal)`. `publish()` implementation:
  ```python
  def publish(upload_id: str, event: dict[str, Any]) -> None:
      portal = _portal  # set during lifespan
      if portal is None:
          return  # pre-lifespan / post-lifespan: swallow silently
      try:
          portal.start_task_soon(_dispatch, upload_id, event)
      except RuntimeError:
          # portal closed; ingest task is still winding down
          return

  async def _dispatch(upload_id: str, event: dict) -> None:
      for send in list(_subscribers.get(upload_id, ())):
          try:
              send.send_nowait(event)
          except anyio.WouldBlock:
              pass  # see D-04
          except anyio.BrokenResourceError:
              pass  # subscriber disconnected between list-snapshot and send
  ```

  **Why `BlockingPortal` not `asyncio.run_coroutine_threadsafe`:** anyio is already a pinned transitive dep; using anyio primitives across the worker/loop boundary keeps the codebase single-paradigm (Phase 2 already chose anyio for the Job Manager). `run_coroutine_threadsafe` requires grabbing `asyncio.get_event_loop()` which anyio encourages against.

  **Phase 2 touchpoint:** `app/core/jobs.py::job_lifespan` gains two lines — `async with anyio.from_thread.BlockingPortal() as portal: events.set_portal(portal); yield`. No other Phase 2 code changes.

  *Source:* anyio docs §"Using sync code from an async context"; Phase 2 D-02 (`anyio.to_thread.run_sync` boundary); Phase 2 D-04 lifespan ordering (must still hold).

### Progress Publish Callsites (UI-05, ROADMAP SC #1)

- **D-06: `app/core/vcf_parser.py::process_vcf_file` calls `publish(upload_id, event)` at exactly four points:**
  1. **Entering `processing`** — right after `update_upload_status(upload_id, "processing")`, emit `{status: "processing", processed: 0, total: null, high_impact: 0}`.
  2. **Per-batch milestone** — right after the existing `update_upload_status(... processed_variants=processed, high_impact_variants=high_impact)` call (runs every 1000 rows), emit `{status: "processing", processed, total: null, high_impact}`.
  3. **Commit + completed** — right after `update_upload_status(... "completed", total_variants=processed, ...)`, emit `{status: "completed", processed, total: processed, high_impact}`.
  4. **Failure / rollback** — inside the existing `except` block, right after `update_upload_status(... "failed", ...)`, emit `{status: "failed", processed, total: null, high_impact}`. (Note: the `raise` that follows is caught in `jobs.py::_run_ingest`'s `BaseException` handler per Phase 2 D — unchanged.)

  **`corrupted` is NOT published from `process_vcf_file`.** The `corrupted` status is only set by `verify_completed_uploads()` during lifespan startup (Phase 2 D-06), which runs before any SSE subscribers exist. UI picks up the status via the next `/api/uploads` poll — no SSE event needed.

  **Publish is a best-effort fire-and-forget.** `publish()` catches its own errors (D-05) so an SSE failure never impacts ingest. `vcf_parser.py` imports `publish` lazily inside the function body (matches the existing `import duckdb` / `import litellm` lazy pattern) to keep module-import ordering simple.

  *Source:* REQ UI-05 verbatim; Phase 2 D-11 ("Phase 4 delivers the SSE endpoint *and* the broadcaster *and* the ingest code that calls `publish(...)` at batch milestones").

### SSE Replay on Subscribe (UI-05, ROADMAP SC #1)

- **D-07: On new subscriber, emit one synthetic "snapshot" event **before** entering the live queue loop.** Implementation:
  ```python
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
              if snapshot["status"] in _TERMINAL_STATUSES:
                  return
              async for event in receive:
                  yield {"event": "progress", "data": json.dumps(event)}
                  if event["status"] in _TERMINAL_STATUSES:
                      return
          finally:
              _subscribers[upload_id].remove(send)
              if not _subscribers[upload_id]:
                  _subscribers.pop(upload_id, None)
              send.close()
              receive.close()

      return EventSourceResponse(gen())
  ```
  where `_TERMINAL_STATUSES = frozenset({"completed", "failed", "corrupted"})`.

  **Guarantees delivered:**
  - First event after `EventSource.open` is always the current server-known state — the progress bar resolves in one network round-trip, not on the next batch milestone.
  - Terminal statuses close the stream immediately (no wasted open connection).
  - On reconnect (browser EventSource auto-retry with `retry` field), the snapshot path re-runs, so `processed` can only equal-or-exceed the last value the client saw → monotonic on the wire. Combined with D-09 client clamp, the bar never drifts backwards even if a delayed event is superseded by the snapshot.

  **Two event names** (`"snapshot"` and `"progress"`) share one payload shape — pure SSE-layer routing so the client can treat them identically in v1, but keeps the seam open for future differentiation (e.g., to skip re-rendering when the shape is identical across two snapshots).

  *Source:* REQ UI-05 ("reconnects after a network blip", "bar never drifts backwards"); ROADMAP SC #1.

### SSE Terminal Close (UI-05, ROADMAP SC #1)

- **D-08: On terminal status, the generator returns after yielding the event — no `retry:` directive, no sentinel frame.** `EventSourceResponse` closes the HTTP connection with `Connection: close` semantics. The browser's `EventSource` **WILL** attempt to reconnect (default 3 s) after a clean close — which is why the snapshot path (D-07) is load-bearing: the reconnect request immediately sees the terminal `status`, yields the snapshot, and closes again. The browser then keeps reconnecting in an idle loop (no data transferred each cycle; the connection closes in <10 ms).

  **Client-side close (D-11)** is the canonical way to stop reconnection in v1 — the hook tears down the `EventSource` when it receives a terminal event, so the server never sees a second request for that upload.

  **Not using `retry: 0`**: the SSE spec allows a `retry: <ms>` line to set the reconnect delay; `retry: 0` is accepted by Chrome/Firefox but not guaranteed across all browsers / proxies, and the client-side close is more reliable.

  *Source:* WHATWG Server-Sent Events spec §"Processing model" (retry defaults, reconnection); research ARCHITECTURE.md §Pattern 4 ("`EventSource` auto-reconnects").

### Client Monotonicity Clamp (UI-05, ROADMAP SC #1)

- **D-09: The frontend hook enforces monotonicity on `processed` regardless of server behavior.** `useUploadProgress(upload_id)` exposes `{status, processed, total, high_impact}`; on each event it computes `next.processed = Math.max(prev.processed, event.processed)` and merges other fields from the incoming event. Defense-in-depth against out-of-order delivery (unlikely on HTTP/1.1 same-origin, but free to guarantee).

  *Source:* REQ UI-05 ("upload progress is monotonic"); ROADMAP SC #1 ("bar never drifts backwards").

### Frontend Hook Placement (UI-05)

- **D-10: New file `app/web/src/hooks/useUploadProgress.ts`.** A new `hooks/` directory lives alongside `components/`, `lib/`, `types/` under `app/web/src/`. The hook:
  ```ts
  export function useUploadProgress(uploadId?: string) {
    const [state, setState] = React.useState<UploadProgress | null>(null);
    React.useEffect(() => {
      if (!uploadId) { setState(null); return; }
      const es = new EventSource(`/api/uploads/${uploadId}/events`);
      es.onmessage = (ev) => {
        const data = JSON.parse(ev.data) as UploadEvent;
        setState((prev) => ({
          status: data.status,
          processed: Math.max(prev?.processed ?? 0, data.processed),
          total: data.total ?? prev?.total ?? null,
          high_impact: data.high_impact,
        }));
        if (TERMINAL_STATUSES.includes(data.status)) es.close();
      };
      es.onerror = () => { /* browser handles reconnect; no-op */ };
      return () => es.close();
    }, [uploadId]);
    return state;
  }
  ```
  Where `TERMINAL_STATUSES = ["completed", "failed", "corrupted"] as const;`. New TS types `UploadEvent` and `UploadProgress` live in `app/web/src/types/api.ts` next to the existing `UploadStatus`.

  **Consumer:** `StatsStrip` receives `liveProgress` (the hook's state for `selectedUpload`) and prefers it over `activeUpload.processed_variants` when present. `activeUpload` (from polling) remains the authoritative fallback when SSE is closed or the upload is non-selected.

  *Source:* REQ UI-05; research ARCHITECTURE.md §Pattern 4 frontend seam.

### Density Materialization — Schema (QUERY-04)

- **D-11: New table `density_summary` created inside `initialize_database()` (Phase 1 seam).** DDL:
  ```sql
  CREATE TABLE IF NOT EXISTS density_summary (
      upload_id VARCHAR NOT NULL,
      chrom VARCHAR NOT NULL,
      megabase_bin BIGINT NOT NULL,
      count BIGINT NOT NULL,
      updated_at TIMESTAMP NOT NULL DEFAULT now(),
      PRIMARY KEY (upload_id, chrom, megabase_bin)
  );
  ```
  **No schema_version bump.** `schema_version` stays at 1 per Phase 1 D-15 — the `density_summary` table is additive and `CREATE TABLE IF NOT EXISTS` is idempotent on both fresh and brownfield DBs. A version bump is reserved for column-type changes inside existing tables (none planned in v1).

  *Rationale:* PK `(upload_id, chrom, megabase_bin)` lets the DELETE-then-INSERT repopulation (D-12) be atomic per upload without cross-upload conflicts; `updated_at` is diagnostic (future Phase 6 / tests can assert "materialized within the last ingest's commit timestamp").

  *Source:* REQ QUERY-04 verbatim ("materialized `density_summary` table populated at ingest completion"); ARCHITECTURE.md §Pattern 4 / "second bottleneck" list.

### Density Populate Callsite (QUERY-04)

- **D-12: Repopulate `density_summary` for the current `upload_id` inside the existing `process_vcf_file` transaction, immediately after the last `executemany` but **before** `COMMIT`.** Implementation:
  ```python
  # vcf_parser.py — inside try block, after tail-flush executemany, before COMMIT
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
  con.execute("COMMIT")
  ```

  **Properties:**
  - **Transactional with variants** — a ROLLBACK undoes both variants AND density_summary rows for that `upload_id`; there is never a moment where `/api/density` sees variants that no longer exist or omits variants that do exist.
  - **Idempotent on retry** — Phase 1 D-05's `DELETE FROM variants WHERE upload_id = ?` pairs with this `DELETE FROM density_summary WHERE upload_id = ?` to give atomic replace-on-success / restore-on-failure across both tables.
  - **O(n) inside DuckDB** — single aggregation over the just-inserted rows; scales linearly with variant count per upload. For the scale research predicts (up to ~50M variants multi-GB WGS), this runs in seconds on commodity hardware inside the same connection's transaction-local buffer.

  **Not a separate post-commit step.** Doing the materialization post-COMMIT would create a window where `status='completed'` but `density_summary` is empty — the UI would race and show a blank map until the second write landed. Inside-transaction keeps the invariant "completed ⇒ queryable from both tables" intact.

  *Source:* REQ QUERY-04; Pitfall 16 ("completed ≠ durable") — the same atomicity argument applies to density as to variants.

### Density Query Change (QUERY-04, QUERY-05)

- **D-13: `app/core/database.py::variant_density(upload_id=None)` reads **only** from `density_summary`.** Queries:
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

  **Semantic preservation:** the response shape is byte-identical to the current `variant_density` (bins, chroms, counts; `LIMIT 150`, `ORDER BY count DESC`). No TS-type changes, no UI-type changes. The swap is invisible to the frontend except that it is now O(bins_in_summary) instead of O(variants).

  **`upload_id=None` path:** `SUM` across uploads is the correct semantics because a variant observed in two uploads should count twice — they are distinct observations. (The same variant_id cannot exist in two uploads because variant_id is a per-upload UUID per Phase 1.)

  *Source:* REQ QUERY-04 + QUERY-05; codebase CONCERNS §M4.

### Click-to-Filter Density Interaction (UI-03)

- **D-14: Clicking any bin circle OR any chromosome lane sets `focusedChrom` state in `App`; FindingCards filters to variants where `variant.chrom === focusedChrom`.** State shape:
  ```tsx
  const [focusedChrom, setFocusedChrom] = React.useState<string | null>(null);
  ```
  **Event wiring:** the density map's `<circle>` elements gain `onClick={() => setFocusedChrom(chrom)}` and `style={{ cursor: "pointer" }}`; the `<line>` lane also accepts clicks to the same effect (so users can click empty lanes to filter to a chromosome with no visible bins — which is legitimate when density is low). A small "Showing chr{focusedChrom} — clear ×" pill renders above the Finding Cards when set; clicking it calls `setFocusedChrom(null)`.

  **Filter predicate in `Overview`:**
  ```tsx
  const displayed = focusedChrom
    ? (highImpact.length ? highImpact : variants).filter((v) => v.chrom === focusedChrom)
    : (highImpact.length ? highImpact : variants.slice(0, 8));
  ```
  **Scope: chromosome-level only.** Per SC #3 verbatim ("filters the Finding Cards list to **that chromosome region**"). Finer-grained filtering by megabase_bin is not in scope — the symbolic map has 22 chromosomes × ~20 bins visible at most, and users think in "chr7" not "chr7:bin-15". If a future phase wants bin-level drill-down, it is additive.

  **Symbolic mandate preserved:** the click handler is attached to the *existing* SVG primitives. No anatomical rendering is introduced. The "Non-literal visualization" badge in `SymbolicDnaMap` stays (`app/web/src/main.tsx:233`). REQ UI-02 ("symbolic, non-literal") is protected — explicitly assert this in the Phase 5 `DensityMap.test.tsx` (TEST-05).

  *Source:* REQ UI-03 verbatim; ROADMAP SC #3; REQ UI-02 invariant.

### Polling Hardening — AbortController + Error Skip (UI-04)

- **D-15: `refresh()` in `app/web/src/main.tsx` creates one `AbortController` per tick and uses `Promise.allSettled`, not `Promise.all`, so a single-endpoint failure never wipes the UI.** Implementation sketch:
  ```tsx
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
    // Rejected entries: silently keep prior state.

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

  **Per-endpoint isolation** (not whole-tick-or-nothing) — REQ UI-04 says "a failed fetch skips the state update instead of wiping the UI" and SC #4 says "no empty list, no wiped diagnostics" — per-endpoint is the only shape that delivers the *literal* criterion when exactly one endpoint transiently fails.

  **`AbortError` is a normal outcome**, not logged. Other rejected reasons (network failure, JSON parse error) also fall through silently — a noisy console degrades the "feels smooth" property that SC #4 protects. Phase 6's PLAT-06 (structured logging) is where warn-level breadcrumbs land if we ever want them.

  *Source:* REQ UI-04 verbatim; ROADMAP SC #4; PITFALLS.md Pitfall 13 ("wholesale React state replacement on poll") — exactly the anti-pattern Phase 4 closes.

### CORS Middleware Removal (PLAT-08)

- **D-16: Drop `app.add_middleware(CORSMiddleware, ...)` and the `from fastapi.middleware.cors import CORSMiddleware` import from `main.py` entirely.** The Vite dev server already proxies `/api` → `http://127.0.0.1:3003` (`app/web/vite.config.ts:8-11`) so dev traffic is same-origin from the browser's perspective; prod is same-origin via `StaticFiles("/")` at `main.py:59-60`. CORS is dead code — its presence can only mask a misconfigured proxy by silently succeeding. Removing it makes same-origin failures loud, as intended by research Anti-Pattern 6.

  **Ordering invariant preserved:** `app.include_router(api_router, prefix="/api")` runs **before** `app.mount("/", StaticFiles(...))` — the SPA catch-all cannot shadow `/api/*` routes. Phase 4 adds the new `events` router and the new `Cache-Control` middleware without changing this order. A minimal integration test in Phase 5 (TEST-03) can assert `TestClient.get("/api/health").status_code == 200` as a canary.

  *Source:* REQ PLAT-08 verbatim; ARCHITECTURE.md §Pattern 3 + §Anti-Pattern 6; codebase CONCERNS §L5.

### Cache-Control Headers — `/api/*` (PLAT-09)

- **D-17: A new Starlette middleware `NoStoreApiMiddleware` in `main.py` sets `Cache-Control: no-store` on every response whose request URL path starts with `/api/`.** Implementation:
  ```python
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
  **Registered AFTER the router, BEFORE the StaticFiles mount** — middlewares in Starlette run in reverse registration order on request, forward on response. The order that matters is simply that the middleware exists in `create_app`. SSE responses (`/api/uploads/{id}/events`) also get `Cache-Control: no-store` — desirable: browsers + proxies must not cache an SSE stream.

  **Why not set at the route level:** 8 routes × 2 added this phase = 10 places to keep in sync; one middleware is DRY and also covers 404 / 503 responses that never touch route code. Phase 5's TEST-03 can assert the header on any `/api/*` response.

  *Source:* REQ PLAT-09 verbatim; PITFALLS.md Pitfall 9 (bundle-mismatch after upgrade).

### Cache-Control Headers — SPA (`index.html` vs `assets/*`) (PLAT-09)

- **D-18: A thin `StaticFiles` subclass `SpaStaticFiles(StaticFiles)` sets per-path `Cache-Control`:** `assets/*` → `public, max-age=31536000, immutable`; `index.html` (and SPA catch-all fallback) → `no-store, must-revalidate`; everything else under `dist/` (favicons, robots.txt) → `no-cache` (safe default).

  Implementation:
  ```python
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

  app.mount("/", SpaStaticFiles(directory=WEB_DIST, html=True), name="web")
  ```

  **Why `html=True`** still used — SPA catch-all behavior for deep-link URLs (`/overview`, `/diagnostics`) must fall through to `index.html`; the subclass preserves that, and the `html=True` fallback path also hits the `index.html` branch of `get_response`, so deep-linked loads also get the `no-store, must-revalidate` header (not just the literal `/index.html` path).

  **Three header choices matter for exactly three reasons:**
  - `index.html` `no-store, must-revalidate` → browser always refetches, never caches a stale pointer to a stale bundle (Pitfall 9 prevention).
  - `assets/*` `immutable` → hashed filenames (`index-abc123.js`) never change content; browser can cache for a year; shrinks page-load after first visit.
  - Everything else `no-cache` → safe default; the browser can cache but must revalidate. Covers favicons, manifest files, etc., without foot-gun-ing a future non-hashed static file.

  *Source:* REQ PLAT-09 verbatim; ROADMAP SC #5; PITFALLS.md Pitfall 9.

### `corrupted` Status — Minimal Surfacing (Phase 2 carry-forward)

- **D-19: The TypeScript type `UploadStatus.status` widens to `"queued" | "processing" | "completed" | "failed" | "corrupted"` in `app/web/src/types/api.ts`.** The UI treats `corrupted` exactly like `failed` (renders same badge color, same progress-bar disabled state) — no new UI component, no new diagnostic panel. The Diagnostics error-card list currently filters `status === 'failed'` (`app/api/routes.py:130-139`); Phase 4 **does not** widen this — Phase 6's UI-10 error-envelope polish decides whether `corrupted` warrants its own surfacing.

  **SSE behavior on `corrupted`:** the stream-events handler respects the terminal list `{"completed", "failed", "corrupted"}` per D-07. If a subscriber connects to an upload that was re-labeled `corrupted` at startup (Phase 2 D-06), the snapshot event carries `status: "corrupted"` and the stream closes immediately.

  *Source:* Phase 2 D-06 + 02-CONTEXT.md deferred §"In-UI surfacing of `corrupted` status"; REQ UI-05 + UI-10 scope boundary.

### UI-01 + UI-02 Protection (protect, don't rebuild)

- **D-20: UI-01 and UI-02 are **already satisfied** — Phase 4's Plan 04-03 includes one integration check that they stay satisfied.** Specifically:
  - UI-01 (SPA served at `/` same-origin from FastAPI): the new `SpaStaticFiles` subclass **preserves** `html=True` and the `/` mount path from `main.py:59-60`. A smoke test (`TestClient.get("/")` → 200, `content-type: text/html`) asserts non-regression.
  - UI-02 (symbolic non-literal DNA map): the click-to-filter handler (D-14) attaches to the *existing* SVG primitives; no anatomical rendering introduced. Phase 5's `DensityMap.test.tsx` asserts the map renders circles/lines (not human-body shapes) and the "Non-literal visualization" badge is present.

  These are **inclusion guards**, not new features — Phase 4 accepts the existing `/` mount and the existing `SymbolicDnaMap` as the implementation of UI-01/UI-02 and protects them with light tests. No rebuild.

  *Source:* REQs UI-01 + UI-02 verbatim; existing code at `main.py:59-60`, `app/web/src/main.tsx:221-262`.

### Claude's Discretion

Left open for the planner / executor — each is a technical choice that does not affect the 5 success criteria:

- **Exact path of the `sse-starlette` version pin** — `>=2,<3` is the recommendation from research; the planner may tighten to a specific bump if install-day inspection reveals a newer minor (`>=2.1,<3`). Does not affect correctness.
- **`MemoryObjectSendStream` vs. `anyio.Queue`** — both implement the needed `send_nowait` + async iteration semantics. Research example uses `Queue`; the newer idiomatic anyio API is the `create_memory_object_stream` pair (which Queue is built on). Pick either.
- **Whether `stream_events` runs `get_upload` via `anyio.to_thread.run_sync` or accepts the synchronous short-lived-conn call inline** — the DB call takes <1 ms on a primary-key lookup; both are fine. `to_thread` keeps the event loop free during the snapshot load if the DB is on slow storage.
- **`_now_iso()` helper placement** — a one-line helper (`datetime.now(timezone.utc).isoformat(timespec="milliseconds")`) in `app/api/events.py` module scope, or reused from a future `app/core/timing.py`. Phase 4 keeps it local to `events.py`; no new module.
- **`UploadProgress` TS type shape** — the four fields `{status, processed, total, high_impact}` are locked by D-03. Whether the hook's state type is exactly `UploadEvent` (server shape) or a narrower `UploadProgress` (client shape, omits `upload_id` + `ts`) is Claude's Discretion. Narrower is recommended for hygiene.
- **`<Overview>` prop threading for `focusedChrom`** — the state can live in `App` and thread through `Overview` → `SymbolicDnaMap` + `FindingCards` via props, or migrate to a small `React.Context` if more components need it later. Phase 4 uses prop threading (two consumers, three props).
- **SSE heartbeat / `ping` kwarg** — `sse-starlette` accepts `ping=<seconds>` to emit a comment every N s as a liveness signal. Local loopback has no proxy or NAT to time out an idle stream; Phase 4 omits the heartbeat. Re-enable if v1.1 ever exposes the server behind a reverse proxy (not scoped).
- **`density_summary.updated_at` default expression** — `DEFAULT now()` vs. explicit `now()` in the INSERT. Either works; the DDL uses `DEFAULT now()` so the INSERT column list can omit it, but the explicit form is clearer for review. Choose readability.
- **Per-path polling vs. global polling in `refresh`** — D-15 keeps a single 3 s tick that fires all four endpoints in parallel. An alternative (separate setInterval per endpoint) would let fast endpoints update more often. Not worth the code surface — 3 s is the scope cadence.
- **Where the integration test for `/api/*` Cache-Control lands** — Phase 4 ships the middleware; Phase 5's TEST-03 asserts the header. Phase 4 may include a one-line assertion in an ad-hoc smoke test script, but does not need to create `tests/test_phase4.py`.
- **Whether to pre-emit an SSE event on the `queued` → `processing` transition inside `upload_vcf`** — D-06 publishes from inside `process_vcf_file` right after the `"processing"` status write. An earlier publish during the handler (on `"queued"`) would close the gap between create_upload and the first SSE event slightly, but it would fire on the main event-loop thread (no portal needed) — adding a second publish code path for a sub-second improvement is not worth it. Phase 4 does not emit a `queued`-status event on the SSE stream; the snapshot path (D-07) emits it on subscribe when the upload is still queued.
- **Whether `sse-starlette`'s `EventSourceResponse` is wrapped in our own lightweight helper** — the research example uses `EventSourceResponse(gen())` directly; keep it direct unless a second SSE endpoint appears (LLM-token streaming is deferred to V2-AI-02).

### Folded Todos

None — `gsd-tools list-todos` returned zero pending todos.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase-level source of truth
- `.planning/ROADMAP.md` §Phase 4 — goal, 5 success criteria, 9 requirements, 3-plan target.
- `.planning/REQUIREMENTS.md` — QUERY-04, QUERY-05, UI-01, UI-02, UI-03, UI-04, UI-05, PLAT-08, PLAT-09 (the 9 REQs for this phase).
- `.planning/PROJECT.md` — Core Value ("LLM explanation is additive and never authoritative"), Constraints (loopback-only, research/education only), Key Decisions (brownfield rebuild, polling vs SSE pending).
- `.planning/STATE.md` — current progress; Phase 3 complete, Phase 4 is next.

### Phase 1 + 2 + 3 context (what we build on — downstream agents MUST read in numeric order)
- `.planning/phases/01-truth-layer-correctness/01-CONTEXT.md` — D-04 (single long-lived connection for ingest), D-05 (idempotent DELETE at top of txn), D-06 (status writes on separate short-lived conn), D-15 (schema_version stays at 1). Phase 4 adds `density_summary` DDL inside `initialize_database` **without** bumping schema_version per this decision.
- `.planning/phases/02-background-job-primitive/02-CONTEXT.md` — D-01 (`jobs.py` module API), D-02 (`anyio.to_thread.run_sync` boundary — Phase 4's publish lives in the worker thread), D-04 (lifespan order `init_db → reconcile → verify → sweep → job_lifespan → yield`), D-11 ("Phase 4 delivers SSE + broadcaster + publish callsites").
- `.planning/phases/03-explanation-layer-hardening/03-CONTEXT.md` — D-10 (Truth↔Explanation boundary; `ai.py` never imports from `database.py` — Phase 4 must not weaken this; nothing in Phase 4 touches `ai.py`).
- `.planning/phases/01-truth-layer-correctness/01-VERIFICATION.md`, `02-…/02-VERIFICATION.md`, `03-…/03-VERIFICATION.md` — exit-verification evidence; establishes the state Phase 4 begins against.

### Research (prescriptive verdicts for this phase)
- `.planning/research/SUMMARY.md` §Phase 4 — rationale, deliverables ("`GET /api/uploads/{upload_id}/events` SSE; in-process broadcaster in `app/api/events.py`; frontend `useEventSource` hook; materialized `density_summary`; `AbortController` + error-skip; monotonic progress; drop CORS middleware"); Gaps-to-Resolve #5 (per-upload scoping on density).
- `.planning/research/ARCHITECTURE.md` §Pattern 4 — **primary reference.** SSE endpoint shape, in-process broadcaster, `sse-starlette` verdict, example code (~lines 262-309).
- `.planning/research/ARCHITECTURE.md` §Pattern 3 — same-origin + Vite proxy + **drop CORS middleware**; example configs (~lines 236-257).
- `.planning/research/ARCHITECTURE.md` §Pattern 1 — anyio TaskGroup / worker-thread boundary (Phase 2 foundation Phase 4 must respect).
- `.planning/research/ARCHITECTURE.md` §Anti-Pattern 6 — CORS when the proxy already handles it is dead code.
- `.planning/research/PITFALLS.md` §Pitfall 9 — browser caches stale `index.html` after upgrade → `no-store, must-revalidate` on `index.html`, `immutable` on hashed assets.
- `.planning/research/PITFALLS.md` §Pitfall 13 — wholesale React state replacement on poll → the exact anti-pattern D-15 closes.
- `.planning/research/PITFALLS.md` §Pitfall 14 — progress bar drifts backwards on retry → D-07 + D-09 close this.
- `.planning/research/PITFALLS.md` §Pitfall 15 — `/api/density` CPU spike from live aggregation → D-11 + D-12 close this.
- `.planning/research/STACK.md` — `httpx>=0.27,<1.0` pin (unchanged); no new Python deps required beyond `sse-starlette` (see D-02).

### Codebase (what exists today; what must change)
- `.planning/codebase/CONCERNS.md` §M4 (`/api/density` re-aggregates every poll — closed by D-11 + D-12 + D-13), §M5 (`Promise.all` wipe on single-fetch failure — closed by D-15), §L5 (CORS middleware is dead code — closed by D-16).
- `.planning/codebase/ARCHITECTURE.md` — layered-monolith boundary; Truth↔Explanation invariant still in force (Phase 4 touches neither `app/core/ai.py` nor `app/core/database.py` in ways that affect it).
- `.planning/codebase/STRUCTURE.md` — `app/api/` and `app/core/` file-level map; confirms `events.py` is the one new backend file and `hooks/useUploadProgress.ts` is the one new frontend file.
- `.planning/codebase/CONVENTIONS.md` — `logger = logging.getLogger(__name__)` per module (new `events.py` adds one), no `print`, `Path.relative_to(DATA_DIR)` before logging paths, `dict[str, Any]` return types.
- `.planning/codebase/STACK.md` — confirms `anyio` is already present (Phase 2 dep) → `from_thread.BlockingPortal` needs no new package; `sse-starlette` is the single addition.
- `.planning/codebase/TESTING.md` — current zero-test-runner state; Phase 4 adds minimal smoke coverage inline, Phase 5 formalizes.

### Spec (authoritative for scope boundaries)
- `genown_initial_scope.md` §2 — tech stack lock (React/Vite, Tailwind, FastAPI, single-process).
- `genown_initial_scope.md` §3C — "symbolic, non-literal" DNA map mandate — directly constrains D-14's click-to-filter to stay on existing SVG primitives.
- `genown_initial_scope.md` §4 — file layout (`app/api/events.py` is within the scope-sanctioned tree; `app/web/src/hooks/` sits beside `components/`/`lib/`/`types/`).

### Existing code to modify (primary edit surface)
- `main.py` — remove `CORSMiddleware` import + `app.add_middleware(CORSMiddleware, ...)`; add `NoStoreApiMiddleware`; swap `StaticFiles` → `SpaStaticFiles`; register `app.include_router(events_router, prefix="/api")` before the StaticFiles mount; extend `job_lifespan` bridging portal setup (see D-05).
- `app/core/jobs.py` — add `async with anyio.from_thread.BlockingPortal() as portal: events.set_portal(portal); yield` inside `job_lifespan`. No other changes to the Job Manager.
- `app/core/vcf_parser.py` — add four `publish(upload_id, event)` calls at the callsites in D-06. No change to transaction logic, connection management, or parser shape. Also: add the DELETE + INSERT for `density_summary` inside the existing try-block, before COMMIT (D-12).
- `app/core/database.py` — add `density_summary` DDL to `initialize_database` (D-11); rewrite `variant_density` to read from the materialized table (D-13).
- `app/web/src/main.tsx` — rewrite `refresh()` per D-15 (`Promise.allSettled`, per-endpoint updates, `AbortController`); thread `focusedChrom` state through `Overview` + `SymbolicDnaMap` + `FindingCards` (D-14); consume `useUploadProgress` in `StatsStrip` for live progress bar (D-10).
- `app/web/src/types/api.ts` — add `UploadEvent`, `UploadProgress` types; widen `UploadStatus.status` to include `"corrupted"` (D-19).
- `requirements.txt` — add `sse-starlette>=2,<3` (D-02).

### New code (single new backend file + single new frontend file + one test skeleton)
- `app/api/events.py` — SSE endpoint + broadcaster + `publish()` + `set_portal()` (~80 LoC target; D-01/D-03/D-04/D-05/D-07/D-08).
- `app/web/src/hooks/useUploadProgress.ts` — the one hook (D-10).
- `tests/test_cache_headers.py` (optional inline smoke) — Phase 4 may ship a tiny smoke test asserting `/api/*` gets `no-store` and `/index.html` gets `no-store, must-revalidate`. Phase 5's TEST-03 supersedes it with the formal suite.

### External specs (consult as needed)
- WHATWG Server-Sent Events spec — `text/event-stream` format; `EventSource` reconnection semantics; `retry:` directive.
- FastAPI Server-Sent Events tutorial — `sse-starlette` integration pattern.
- `sse-starlette` README — `EventSourceResponse(gen())`, `ping=` kwarg semantics.
- AnyIO `from_thread` docs — `BlockingPortal`, `start_task_soon`, thread-safety guarantees.
- Vite proxy docs — `server.proxy` configuration (current `vite.config.ts` is correct; no change needed).
- MDN `Cache-Control` — `no-store`, `must-revalidate`, `immutable` semantics.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets

- **`app/core/jobs.py::job_lifespan`** — Phase 2's lifespan context manager; Phase 4 wraps a `BlockingPortal` inside it without altering the existing `_task_group` capture. The portal is the ONLY seam Phase 4 adds to Phase 2's code.
- **`app/core/jobs.py::_run_ingest`** — already runs `process_vcf_file` inside `anyio.to_thread.run_sync`. Phase 4's `publish()` sits inside `process_vcf_file`'s worker thread; the portal converts sync-thread publish calls into async dispatch. No `_run_ingest` changes.
- **`app/core/vcf_parser.py::process_vcf_file`** — existing batch loop at `app/core/vcf_parser.py:78-108` is the exact callsite for D-06's publishes (entry to `processing`, every 1000-row batch, commit, failure). No parser shape change.
- **`app/core/database.py::initialize_database`** — existing DDL-creation block at `app/core/database.py:41-82` is where `density_summary` DDL appends (D-11). Matches Phase 1's pattern (`CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS` idempotent on brownfield DB).
- **`app/core/database.py::variant_density`** — existing signature at `app/core/database.py:285-304` returns `list[dict[str, Any]]`; Phase 4 preserves this signature exactly and swaps the body to hit `density_summary`.
- **`app/core/database.py::get_upload`** — existing at `app/core/database.py:221-233`; used by D-07's snapshot event builder.
- **`app/core/database.py::get_connection`** — existing short-lived-conn context manager; Phase 4's SSE snapshot path uses it (no long-lived conn needed for a single-row lookup).
- **`app/api/routes.py`** — existing router at `app/api/routes.py:27`; Phase 4 does **not** modify it. The new `events` router is a sibling registered alongside it in `main.py`.
- **`app/web/src/main.tsx::App::refresh`** — existing at `app/web/src/main.tsx:20-38`; Phase 4 rewrites the body per D-15 without changing the enclosing `useCallback` / `useEffect` scaffolding.
- **`app/web/src/main.tsx::SymbolicDnaMap`** — existing at `app/web/src/main.tsx:221-262`; Phase 4 adds `onClick` wiring on the circles and lanes without altering the SVG structure (REQ UI-02 preservation).
- **`app/web/src/main.tsx::FindingCards`** — existing three-way Explanation render logic from Phase 3 D-09 (normal / advisory / refusal-fallback) stays byte-identical. Phase 4 only changes the upstream `variants` prop: it receives the chromosome-filtered subset when `focusedChrom` is set.
- **`app/web/src/types/api.ts::UploadStatus`, `DensityBin`, `ExplainResponse`** — existing hand-maintained types; Phase 4 widens `UploadStatus.status` (D-19) and adds `UploadEvent` + `UploadProgress` (D-03 / D-10). No breaking changes to existing shapes.

### Established Patterns

- **Connection-per-call for short-lived reads** — `get_upload`, `list_uploads`, `variant_density`, `storage_stats` all use `get_connection()`. Phase 4's SSE snapshot path follows this pattern (D-07).
- **Single long-lived connection for variant ingest** (Phase 1 D-04) — the Phase 4 `density_summary` DELETE + INSERT rides on this same connection, inside the same transaction, before `COMMIT` (D-12).
- **Lazy third-party imports** — `ai.py` lazy-imports `litellm` / `httpx`; Phase 4's `vcf_parser.py` lazy-imports `publish` from `app.api.events` inside the batch loop (prevents the Truth Layer from having a hard import of an API-layer module at module-load time — keeps the ARCH invariant orderly).
- **No pydantic models** (CONVENTIONS.md) — SSE event is `dict[str, Any]` on the Python side, `UploadEvent` on the TS side. Hand-maintained.
- **Module-level `logger = logging.getLogger(__name__)`** — `events.py` adds one; logs INFO on subscribe / unsubscribe with subscriber count, WARNING on `BrokenResourceError` surge (more than K per minute is a client misbehaving — not a Phase 4 block, future hardening hook).
- **UUID filename prefix on disk** (Phase 1 at `routes.py:50`) — unchanged. Phase 4 does not touch upload handling.
- **`_safe_relative(path)` helper** (in `vcf_parser.py` and `jobs.py` both) — not needed in Phase 4 (no new path-logging sites).

### Integration Points

- **`main.py::create_app`** — primary wiring site. Diff is: (a) drop CORS import + `add_middleware` call; (b) add `NoStoreApiMiddleware`; (c) swap `StaticFiles` → `SpaStaticFiles` (new class defined in `main.py` or `app/api/static.py` — Claude's Discretion, simplest is inline in `main.py`); (d) register `events.router` with the same `prefix="/api"` before the mount; (e) inside `lifespan`, open `anyio.from_thread.BlockingPortal()` and hand it to `events.set_portal(portal)` before the `job_lifespan(app)` enters.
- **`app/core/jobs.py::job_lifespan`** — gains 2 lines (portal open + set + close). The portal must outlive the Job Manager's task group so no ingest-thread publish ever sees a closed portal; nesting order: `portal → job_lifespan → yield`. Or: open portal inside `job_lifespan` body before the task group. Either works; Claude's Discretion in planning. Recommended: portal inside `main.py` lifespan, before entering `job_lifespan(app)`.
- **`app/core/vcf_parser.py::process_vcf_file`** — 4 new publish callsites per D-06; 2 new SQL statements (DELETE + INSERT into density_summary) per D-12. Minimum surface.
- **`app/core/database.py::initialize_database`** — 1 new `CREATE TABLE IF NOT EXISTS density_summary (...)` block. No `schema_meta` change.
- **`app/core/database.py::variant_density`** — body rewrite per D-13; signature unchanged.
- **`app/web/src/main.tsx::App`** — new `focusedChrom` state, new `useUploadProgress` consumption, rewritten `refresh`. The App component's top-level JSX is unchanged in shape.
- **`app/web/src/types/api.ts`** — additive changes only.
- **`requirements.txt`** — 1 line added (`sse-starlette>=2,<3`).

### What NOT to touch in Phase 4

- **`app/core/ai.py`** — locked Truth↔Explanation boundary per Phase 3 D-10. Phase 4 touches zero lines here.
- **`app/core/database.py` schema_meta** — Phase 1 D-15 locks `schema_version = 1`; Phase 4 does not bump it.
- **`app/core/annotators.py`** — registry refactor is Phase 5.
- **`app/core/vcf_parser.py` parser logic** — Phase 6 hardens `iter_vcf_records` / `parse_vcf_line` for symbolic ALT, multi-sample, INFO typing, gzip truncation. Phase 4 only adds publish callsites + density repopulate.
- **`app/core/upload.py`** — Phase 1's `copy_with_size_cap` is complete; Phase 4 does not touch it.
- **`app/api/routes.py`** — handlers stay byte-identical. The new SSE router is a sibling file.
- **`genown_initial_scope.md`** — scope text is the spec; never edit.
- **`app/web/src/components/ui/button.tsx`** — Phase 4 does not add UI components. The focused-chrom "clear" pill is rendered inline with existing Tailwind utilities.
- **Existing `tailwind.config.ts`** — the amber-100 pill color for the focused-chrom indicator already resolves from the default palette (same color family as Phase 3 D-09's advisory banner). No config change.
- **`class-variance-authority`** — still in `package.json`; Phase 6 DELV-04 removes it. Phase 4 does not touch it.
- **Vite proxy config** — `app/web/vite.config.ts` already proxies `/api` → `:3003`. The new `/api/uploads/{id}/events` SSE endpoint inherits the same proxy rule without config change.
- **Pytest / vitest suites** — Phase 5 writes them. Phase 4 may inline one smoke assertion but does not create the suite scaffolding (no `conftest.py`, no `vitest.config.ts`).

### Current vs. Target State (Phase 4 diff summary)

| Surface | Current (Phase 3 end) | Target (Phase 4 end) |
|---------|-----------------------|----------------------|
| Upload progress delivery | 3 s polling of `/api/uploads` — laggy, coarse | SSE per upload → sub-second, monotonic, closes on terminal status; 3 s polling still in place for the list view |
| Progress bar reconnect behavior | UI refetches full `/api/uploads` every 3 s — no per-upload focus | `EventSource` auto-reconnect + server-side snapshot on subscribe → resume in one round-trip, bar never regresses |
| `/api/density` performance | Live `GROUP BY` on `variants` every poll (N variant rows) | Read from `density_summary` (O(bins_stored)) — ms-scale regardless of variant count |
| `/api/density` scoping | `upload_id=None` or passthrough filter; live aggregation | `upload_id=None` SUMs across uploads; specific `upload_id` filters — both paths hit the materialized table |
| DNA map click handling | No click handlers on `<circle>` or lane `<line>` | Clicking a bin or chromosome lane sets `focusedChrom`, filters FindingCards, shows "Showing chr{N} — clear ×" pill |
| Polling error handling | `Promise.all` — one failure wipes ALL four state slots | `Promise.allSettled` + per-endpoint update — one failure keeps all other state intact |
| AbortController on polling | None — in-flight fetch may race with next tick | One controller per tick; aborted on unmount + on next tick start |
| CORS middleware | `CORSMiddleware(allow_origins=["http://localhost:5173", ...])` loaded | Middleware + import removed entirely from `main.py` |
| `/api/*` Cache-Control | No explicit header (defaults apply; varies by response type) | `NoStoreApiMiddleware` sets `Cache-Control: no-store` on every `/api/*` response |
| `index.html` Cache-Control | Starlette StaticFiles default (etag/last-modified) | `no-store, must-revalidate` via `SpaStaticFiles` subclass |
| `assets/*` Cache-Control | Starlette StaticFiles default | `public, max-age=31536000, immutable` via `SpaStaticFiles` subclass |
| New backend module | — | `app/api/events.py` (~80 LoC) |
| New frontend module | — | `app/web/src/hooks/useUploadProgress.ts` (~30 LoC) |
| New runtime dep | — | `sse-starlette>=2,<3` in `requirements.txt` |
| New DuckDB table | — | `density_summary(upload_id, chrom, megabase_bin, count, updated_at)` |
| `schema_version` | 1 | 1 (unchanged — additive DDL only) |
| `UploadStatus.status` TS type | `"queued" \| "processing" \| "completed" \| "failed"` | adds `"corrupted"` |
| Truth↔Explanation boundary | `ai.py` does not import from `database.py` (Phase 3 D-10) | Unchanged — Phase 4 does not touch `ai.py` |

</code_context>

<specifics>
## Specific Ideas

- **SSE event JSON is `ensure_ascii=True`** — matches Phase 3 D-02's prompt-payload hygiene. If a future event ever carried a free-text field, UTF-8 smuggling in a field name must be escaped. Cheap, consistent.
- **The `"Showing chr{N} — clear ×" pill** should visually echo Phase 3 D-09's advisory banner styling — `border-amber-500 bg-amber-50 text-amber-900` already in Tailwind. Reusing the palette ties the two "active filter / active warning" moments into one visual vocabulary without adding any new color.
- **The progress bar's "smoothness"** from SC #1 is a **perception** threshold — visual updates at 5–10 Hz feel continuous, but the server only emits one event per 1000-row batch (D-06). At 1000 rows/ms ingest throughput, batches complete every ~1s, which is a 1 Hz server event rate — too coarse for "sub-second perception". Mitigation: the UI interpolates between the last two server events using a `requestAnimationFrame` tween on `processed_variants`. **This is Claude's Discretion** — the planner may add the tween or accept the 1 Hz cadence. The word "sub-second" in SC #1 refers to event **latency** (event-to-screen in <1 s), not bar-fill smoothness — the snapshot path + direct EventSource + instant client state update satisfies the literal criterion.
- **`density_summary` COMPOSITE PK protects against concurrent writes** — even though HelixArchive is single-user, a future background refresh worker would append rows on PK violation if the DELETE didn't fire. The PK makes "populate is idempotent" a structural invariant, not just a code invariant.
- **3-plan split from ROADMAP §Phase 4** (`TBD (target 3: SSE endpoint + broadcaster + hook; density materialization + upload_id scoping + click-filter; polling hardening + CORS removal + cache headers)`) maps cleanly:
  - **04-01: SSE pipeline** — `app/api/events.py` (broadcaster + publish + set_portal + stream_events); `main.py` lifespan portal setup + events router registration; `app/core/vcf_parser.py` publish callsites (D-06); `app/web/src/hooks/useUploadProgress.ts`; `app/web/src/main.tsx` StatsStrip live-progress consumption; `app/web/src/types/api.ts` new UploadEvent + UploadProgress types + UploadStatus widening; `requirements.txt` sse-starlette pin. Requirements: UI-05.
  - **04-02: Density materialization + click-to-filter** — `app/core/database.py` density_summary DDL + variant_density rewrite; `app/core/vcf_parser.py` density_summary DELETE + INSERT inside txn (D-12); `app/web/src/main.tsx` focusedChrom state + SymbolicDnaMap click wiring + FindingCards filter predicate + "Showing chrN — clear ×" pill. Requirements: QUERY-04, QUERY-05, UI-02 (protect), UI-03.
  - **04-03: Polling hardening + CORS removal + cache headers** — `app/web/src/main.tsx` refresh rewrite (AbortController + Promise.allSettled + per-endpoint updates); `main.py` drop CORSMiddleware + add NoStoreApiMiddleware + swap to SpaStaticFiles; one inline smoke script (optional) asserting Cache-Control headers per path. Requirements: UI-01 (protect), UI-04, PLAT-08, PLAT-09.
  - **Plan order:** 04-01 → 04-02 → 04-03. Plan 04-01 lands the SSE primitive + hook, which unblocks live manual verification of SC #1. Plan 04-02 depends on Plan 04-01 only loosely (density work doesn't read SSE), but SC #2 / #3 manual verification is easier once the UI is observable live. Plan 04-03 is the last line of polish and has no runtime dep on the SSE / density plans beyond "UI doesn't break during refresh" — its tests can piggyback on the earlier plan's smoke coverage.
- **`anyio.from_thread.BlockingPortal`** is the ONE new anyio surface in the codebase — Phase 2 uses `to_thread.run_sync`, `create_task_group`, `start_soon`, and Phase 4 adds the portal. Both directions of the sync↔async bridge are now represented; no third anyio primitive is introduced in v1.
- **No frontend dependencies added.** The `useUploadProgress` hook uses browser-native `EventSource`; `Promise.allSettled` is ES2020 (supported everywhere Vite supports). `class-variance-authority` remains out of use but stays in `package.json` pending Phase 6 DELV-04 removal.
- **The `density_summary` table is internal** — no API endpoint exposes it directly; only `/api/density` reads from it. If a future phase wants to expose "density by upload" or "density deltas", the table is the right place to query from; no new table needed.
- **`corrupted` path is a startup-only state transition** (Phase 2 D-06) — `verify_completed_uploads()` fires before any HTTP traffic arrives, so no live SSE subscriber ever sees the transition itself, only the resulting terminal status on next subscribe. Phase 4's D-07 snapshot handles this case with zero special code — `"corrupted" in _TERMINAL_STATUSES` → close-on-snapshot path fires.
- **No changes to existing test expectations.** Phase 5 (TEST-*) will write the suites; Phase 4 preserves test-able shapes (stable response envelopes, stable SSE JSON schema, stable type exports) so the Phase 5 tests land against a fixed surface.

</specifics>

<deferred>
## Deferred Ideas

- **SSE heartbeat (`ping=` kwarg in `EventSourceResponse`)** — local loopback has no proxy / NAT to time out an idle stream; Phase 4 omits heartbeat. Revisit only if a future deployment ever exposes the server behind a reverse proxy (not scoped).
- **requestAnimationFrame tween on progress bar** — visual smoothness lift only; SC #1's "sub-second" is about event **latency**, not bar-fill interpolation. If UX testing reveals jank at realistic ingest throughput (1 Hz events), add the tween inside `useUploadProgress` consumer — non-breaking change.
- **Per-bin (sub-chromosome) click-to-filter** — D-14 scopes to chromosome. Finer drill-down (e.g., click bin → filter to `chrom == X && pos BETWEEN bin*1e6 AND (bin+1)*1e6`) is additive. Out of scope for v1 per REQ UI-03 wording.
- **SSE for LLM token streaming** — V2-AI-02. Phase 4's broadcaster + `publish()` primitive is deliberately *shaped* so that a future `publish(variant_id, {token: ...})` channel can reuse the same fanout. Not wired in v1.
- **SSE delivery guarantees (at-least-once / acked events)** — Phase 4's queue is best-effort; dropped events under backpressure are acceptable because events are state snapshots (next event supersedes). Introducing DB-backed event logs or acked delivery would quadruple the surface; not warranted.
- **Background density refresh worker** — `density_summary` is repopulated synchronously at ingest COMMIT. A periodic background refresh (e.g., every hour) is not needed because variants are only added during ingest; the table is already eventually-consistent-within-a-transaction with the variants table.
- **Column-level Cache-Control per route** — D-17's middleware sets `no-store` on the entire `/api/*` subtree. Individual routes (e.g., `/api/health`) might be cacheable for 1 s to shed load if polled aggressively. Not in scope for a single-user tool; revisit only if the health-check polling ever shows up in profiling.
- **Cache-busting query-string on `/assets/*`** — hashed filenames from Vite already cache-bust; no query-string needed. If a future build ever produces non-hashed assets, this deferral revisits.
- **ETag / If-None-Match on `index.html`** — `no-store, must-revalidate` is stricter than ETag (always refetches); ETag is unnecessary. If bandwidth ever matters (it doesn't for a single-user local tool), revisit.
- **A dedicated `useSSE` generic hook** (abstracting `useUploadProgress` and the future V2-AI-02 LLM-token stream) — premature. Phase 4 ships one concrete hook; when the second consumer lands, refactor.
- **Server-side event buffering** — a bounded in-memory history per upload, delivered on subscribe in addition to the snapshot, to close the "connected mid-batch, missed one batch event" gap. The snapshot path (D-07) gives the current count; the missed intermediate events don't matter for a monotonic progress bar. Not in scope.
- **Request-scoped CSRF token on state-changing `/api/*`** — single-user loopback tool; no cross-origin threat model (CORS middleware was never doing CSRF work either). Not scoped for v1.
- **Removing `class-variance-authority`** — DELV-04, Phase 6. Phase 4 keeps `package.json` unchanged.
- **Gene-symbol click-to-filter on FindingCards** — V2-Q-01 (gene search is explicitly deferred per 01-CONTEXT.md + ROADMAP). Click-to-filter on the DNA map in D-14 operates on `chrom`, not `gene`.
- **Secondary filter chips** (e.g., "high-impact only" + "chr7" combined in the URL) — Phase 4 keeps filter state in React component state; URL-persisted state is UX-polish for a v1.1.
- **Offline indicator** — Phase 4 hides polling failures silently (D-15). A subtle banner "Offline" when N consecutive polls fail could help a user understand why the UI is stale. Deferred to Phase 6 UI polish if it comes up there; not a scope-parity REQ today.
- **Service-Worker / PWA offline cache** — not in scope; local tool doesn't need it.

</deferred>

---

*Phase: 04-real-time-ux*
*Context gathered: 2026-04-24*
*Mode: --auto (all 20 gray areas auto-resolved to recommended defaults; see 04-DISCUSSION-LOG.md for the full trail)*
