# Phase 4: Real-Time UX - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in `04-CONTEXT.md` — this log preserves the alternatives considered.

**Date:** 2026-04-24
**Phase:** 04-real-time-ux
**Mode:** `--auto` — all gray areas auto-resolved to recommended defaults without interactive prompts.
**Areas discussed:** SSE Delivery, Event Schema, Sync/Async Bridge, Density Materialization, Click-to-Filter, Polling Hardening, CORS + Cache Headers

---

## Pre-resolved from prior phases / REQUIREMENTS.md (not re-litigated)

- **Ingest scheduler** — Phase 2 locked `anyio.TaskGroup` lifespan-owned Job Manager via `submit_ingest_job`. Phase 4 uses it; does not change it.
- **Variant DAL shape / indexed lookup** — Phase 1 D-07 locked `get_variant(variant_id)` indexed lookup. Phase 4's SSE snapshot path uses `get_upload(upload_id)` for state — also already established.
- **Truth ↔ Explanation boundary** — Phase 3 D-10 locked `ai.py` must not import from `database.py`. Phase 4 does not touch `ai.py`.
- **SPA served at `/` same-origin** — existing code at `main.py:59-60`. REQ UI-01 is protected, not rebuilt.
- **Symbolic non-literal DNA map** — existing `SymbolicDnaMap` at `main.tsx:221-262`. REQ UI-02 is protected; Phase 4 only adds `onClick` wiring to existing SVG primitives.
- **`schema_version`** — Phase 1 D-15 keeps `schema_version=1` unless a column type in an existing table changes. Phase 4 adds `density_summary` additively; no bump.
- **Publish from worker thread** — Phase 2 D-02 established `anyio.to_thread.run_sync` for the sync `process_vcf_file`. Phase 4's publish must bridge sync → async, not re-architect that boundary.
- **3-plan target** — ROADMAP §Phase 4 specifies "target 3: SSE endpoint + broadcaster + hook; density materialization + `upload_id` scoping + click-filter; polling hardening + CORS removal + cache headers."
- **Plan ordering within the phase** — research dependency: SSE (plan 1) → density + click-filter (plan 2) → polling + CORS + cache (plan 3). No phase-4 plan depends on a later phase.

---

## Area: SSE Delivery

### Q1 — SSE module placement

| Option | Description | Selected |
|--------|-------------|----------|
| New `app/api/events.py` | Broadcaster + `publish()` + `stream_events` route live in a new API-layer module (research ARCHITECTURE.md §Pattern 4 verbatim). | ✓ |
| Fold into `app/core/jobs.py` | Keep everything in the Job Manager module. | |
| Fold into `app/api/routes.py` | Add the new route and broadcaster to the existing router file. | |

**Auto-selection:** new `app/api/events.py` — research prescribes this file path exactly; keeps the Job Manager (how ingest runs) separate from the delivery layer (how progress reaches the browser).

### Q2 — SSE library

| Option | Description | Selected |
|--------|-------------|----------|
| `sse-starlette>=2,<3` | Pure-Python, wheels everywhere, owns the SSE framing; research recommends. | ✓ |
| Raw `StreamingResponse` with hand-rolled framing | No new dep, but ~30 lines of boilerplate that duplicates `EventSourceResponse`. | |

**Auto-selection:** `sse-starlette` — SUMMARY.md §Phase 4 names it explicitly; pure-Python and hobbyist-install-safe; framing correctness is a maintenance drag we don't need.

### Q3 — Broadcaster data structure

| Option | Description | Selected |
|--------|-------------|----------|
| `dict[upload_id, list[anyio.MemoryObjectSendStream]]` with per-subscriber pair `create_memory_object_stream(100)` | Structured anyio primitive with bounded buffer and `send_nowait` semantics; `WouldBlock` on overflow = drop oldest silently. | ✓ |
| `dict[upload_id, list[anyio.Queue]]` (legacy Queue API) | Research example uses this; functionally equivalent. | |
| Single global async pub/sub (one queue, filter on consume) | Simpler conceptually; O(subscribers × events) work vs O(subscribers per upload). | |

**Auto-selection:** memory object streams keyed by `upload_id` — modern idiomatic anyio + bounded buffer + fan-out at O(1) per publish. Buffer size 100 large enough for human progress events.

### Q4 — Close semantics

| Option | Description | Selected |
|--------|-------------|----------|
| Return from generator on terminal status; rely on client hook to close EventSource and stop reconnection | Browser's `EventSource` will reconnect after server close, but snapshot-only, then client closes via hook. | ✓ |
| Emit `retry: 0` hint | Asks browser not to reconnect; not universally honored. | |
| Server-side keep subscribing even after terminal for N seconds | Over-engineering for no observable benefit. | |

**Auto-selection:** client-side close after receiving terminal event; snapshot path handles any residual reconnect cycles cheaply.

---

## Area: Event Schema

### Q5 — Event granularity / types

| Option | Description | Selected |
|--------|-------------|----------|
| Single event shape with `status` field — UI branches on status | One TS type, one test surface, one JSON schema. | ✓ |
| Separate event types (`progress`, `status`, `error`) | Each with distinct payloads; more ceremony, double the test surface. | |
| Minimal (`{processed}` only) — UI polls for everything else | Undercuts the whole point of SSE. | |

**Auto-selection:** single shape `{upload_id, status, processed, total, high_impact, ts}` — REQ UI-05 only names monotonic progress + terminal close; single event cleanly satisfies.

### Q6 — Include `error_message` / `next_steps` in terminal event?

| Option | Description | Selected |
|--------|-------------|----------|
| No — UI fetches from `/api/uploads/{id}` on terminal | Keeps SSE schema narrow; polling already hits `/api/uploads` every 3s. | ✓ |
| Yes — cherry-pick error fields into the event | Fewer round-trips; expands schema surface. | |

**Auto-selection:** no — polling delivers error copy already; tight SSE schema is easier to version.

### Q7 — Monotonicity mechanism

| Option | Description | Selected |
|--------|-------------|----------|
| Server guarantees non-decreasing `processed` + client clamps to `max(prev, new)` | Belt-and-suspenders; defense against out-of-order delivery. | ✓ |
| Server guarantees only | Trusts HTTP/1.1 ordering; fine in practice but harder to test. | |
| Client clamps only | Works but loses server-side invariant for backend-only tests. | |

**Auto-selection:** both — trivial to implement on each side, guarantees SC #1 literal wording.

---

## Area: Sync/Async Bridge

### Q8 — Cross-thread publish mechanism

| Option | Description | Selected |
|--------|-------------|----------|
| `anyio.from_thread.BlockingPortal` captured in lifespan; `publish()` calls `portal.start_task_soon(_dispatch, ...)` | Single-paradigm anyio; idiomatic; already-pinned dep. | ✓ |
| `asyncio.run_coroutine_threadsafe(_dispatch(...), loop)` | Works but mixes anyio and asyncio; requires capturing loop in lifespan. | |
| Sync-only broadcaster (`queue.Queue` + blocking `get` in thread) | Avoids the bridge entirely but forces SSE generator to `await to_thread.run_sync(q.get)` which is awkward. | |

**Auto-selection:** `BlockingPortal` — keeps the codebase on anyio end-to-end (Phase 2 chose anyio; this is the sync→async counterpart of Phase 2's async→sync `to_thread.run_sync`).

### Q9 — Publish callsites inside `vcf_parser.py`

| Option | Description | Selected |
|--------|-------------|----------|
| 4 publishes: entry to `processing`, per-batch milestone, commit+completed, failure | Matches existing status-update callsites — every publish sits next to an existing `update_upload_status`. | ✓ |
| Publish only at terminal transitions | Undercuts "sub-second progress" goal. | |
| Publish per-record (every variant) | Fan-out overhead dominates for M-scale VCFs. | |

**Auto-selection:** 4 publishes co-located with existing status writes — minimum surface, max signal.

### Q10 — Publish `queued` event?

| Option | Description | Selected |
|--------|-------------|----------|
| No — first publish is `processing`; snapshot path handles `queued` state when client subscribes early | Avoids a second publish codepath in the upload handler (main event-loop thread); snapshot covers it. | ✓ |
| Yes — `upload_vcf` calls `publish(upload_id, {status: "queued"})` right before `submit_ingest_job` | One extra event in exchange for half-a-second-closer first update. | |

**Auto-selection:** no — snapshot-on-subscribe handles `queued` without adding a second publish surface.

---

## Area: Density Materialization

### Q11 — Table schema

| Option | Description | Selected |
|--------|-------------|----------|
| `density_summary(upload_id, chrom, megabase_bin, count, updated_at)` with composite PK `(upload_id, chrom, megabase_bin)` | Per-upload keyed; SUM across uploads for `None` scope; idempotent DELETE-then-INSERT. | ✓ |
| Single row per (chrom, megabase_bin) — no upload_id | Blocks QUERY-05 (per-upload scoping) at the schema layer. | |
| Materialized view (DuckDB `CREATE VIEW`) | Views recompute on read → defeats QUERY-04's "served from materialized" wording. | |

**Auto-selection:** `upload_id`-keyed base table — satisfies QUERY-04 + QUERY-05 atomically.

### Q12 — Populate timing

| Option | Description | Selected |
|--------|-------------|----------|
| Inside existing `process_vcf_file` transaction, after last batch insert, before COMMIT | Atomic with variants; ROLLBACK undoes both; no race window. | ✓ |
| Post-COMMIT, separate short-lived connection | Creates a window where `status='completed'` but density is empty. | |
| Post-COMMIT, same long-lived connection | DuckDB doesn't distinguish; still races with readers. | |
| Lazy: compute on first `/api/density` request and cache | Defeats ms-scale latency goal. | |

**Auto-selection:** inside-transaction — matches Pitfall 16 atomicity pattern from Phase 1.

### Q13 — `variant_density(upload_id=None)` semantics

| Option | Description | Selected |
|--------|-------------|----------|
| `SUM(count) ... GROUP BY chrom, megabase_bin` | Aggregates across uploads; preserves existing endpoint semantics. | ✓ |
| Return separate rows per upload | Breaks UI which expects one row per (chrom, bin). | |
| Require `upload_id` (drop `None` path) | Breaking change to `/api/density?` with no upload_id. | |

**Auto-selection:** SUM for `None` — preserves existing endpoint shape; UI-side change = zero.

---

## Area: Click-to-Filter

### Q14 — Click target

| Option | Description | Selected |
|--------|-------------|----------|
| Click `<circle>` OR lane `<line>` → set `focusedChrom` | Users can click any chr lane, even if empty. | ✓ |
| Click `<circle>` only | Misses the "filter to an empty-ish chromosome" use case. | |
| Click anywhere on chromosome lane group | Same as above but via `<g>` delegation. | |

**Auto-selection:** clicks on both circles and lanes — maximum forgivingness for a chromosome-scope filter.

### Q15 — Filter granularity

| Option | Description | Selected |
|--------|-------------|----------|
| Chromosome (`focusedChrom: string \| null`) | REQ UI-03 wording "chromosome region"; simple mental model. | ✓ |
| Chromosome + bin range | Finer drill-down; REQ doesn't ask for it. | |
| Chromosome + bin + filter combinator | Scope creep. | |

**Auto-selection:** chromosome-level — REQ UI-03 verbatim.

### Q16 — Filter clear affordance

| Option | Description | Selected |
|--------|-------------|----------|
| Pill "Showing chr{N} — clear ×" above FindingCards; clicking the × clears | Visible, keyboard-accessible, self-documenting. | ✓ |
| Click a focused chrom twice to clear | Less discoverable; double-click semantics vary. | |
| Button elsewhere in the toolbar | Far from the filter action; disconnected. | |

**Auto-selection:** inline pill — reuses Phase 3 advisory-banner color family; no new UI component.

---

## Area: Polling Hardening

### Q17 — `Promise.all` vs `Promise.allSettled`

| Option | Description | Selected |
|--------|-------------|----------|
| `Promise.allSettled` with per-endpoint update | One endpoint failing keeps the other three fresh. | ✓ |
| `Promise.all` with whole-tick skip on any reject | All-or-nothing; simpler but fails SC #4 literal wording. | |

**Auto-selection:** `allSettled` — SC #4 demands per-endpoint isolation.

### Q18 — AbortController scope

| Option | Description | Selected |
|--------|-------------|----------|
| One controller per tick; abort on unmount + abort on next tick start | Prevents stale tick's state from overwriting fresh tick. | ✓ |
| One controller shared across ticks | Cannot cancel a stale tick without cancelling all in-flight. | |
| No controller, rely on effect cleanup | Unmount covered; stale ticks racing with fresh ticks not covered. | |

**Auto-selection:** per-tick controller.

### Q19 — Error-state UX

| Option | Description | Selected |
|--------|-------------|----------|
| Silent — `AbortError` and other errors both skip update without UI signal | SC #4's "UI intact" implies no flashing error banner. | ✓ |
| Subtle "offline" indicator after N consecutive failures | Helpful for user trust but not required by any REQ. | |
| Log warnings to console | Noisy; degrades "feels smooth." | |

**Auto-selection:** silent — future polish can add an offline indicator in Phase 6 if user feedback asks for it.

---

## Area: CORS + Cache Headers

### Q20 — Drop CORS entirely

| Option | Description | Selected |
|--------|-------------|----------|
| Remove `CORSMiddleware` + import | Dead code per Anti-Pattern 6; Vite proxy + same-origin prod make it meaningless. | ✓ |
| Keep a minimal `CORSMiddleware(allow_origins=[])` | Belt-and-suspenders with no benefit. | |
| Keep for dev only via env flag | Extra conditional; no real need. | |

**Auto-selection:** full removal — REQ PLAT-08 verbatim + research Anti-Pattern 6.

### Q21 — `/api/*` Cache-Control

| Option | Description | Selected |
|--------|-------------|----------|
| Starlette middleware sets `Cache-Control: no-store` on every `/api/*` response | DRY; covers 404/503 bodies too. | ✓ |
| Per-route `response.headers["cache-control"] = "no-store"` | Have to touch every handler; drift risk. | |
| Decorator wrapping handlers | Same drift risk; indirect. | |

**Auto-selection:** middleware.

### Q22 — SPA `index.html` + `assets/*` Cache-Control

| Option | Description | Selected |
|--------|-------------|----------|
| `SpaStaticFiles(StaticFiles)` subclass sets headers per path — `assets/*` immutable, `index.html` no-store | Single implementation point; Pitfall 9 prevention. | ✓ |
| Nginx-in-front config | Breaks single-process delivery. | |
| Build-time header injection via Vite plugin | Server must still serve them; double source of truth. | |

**Auto-selection:** `SpaStaticFiles` subclass — simple, one file, locally testable.

### Q23 — Keep `html=True` on SPA mount

| Option | Description | Selected |
|--------|-------------|----------|
| Keep — deep-link URLs fall through to `index.html` | SPA routing depends on it. | ✓ |
| Drop and replace with explicit catch-all route | More code, same behavior. | |

**Auto-selection:** keep — zero-diff on SPA routing.

---

## Claude's Discretion (areas where recommended defaults are captured, but a planner/executor can choose)

- Exact `sse-starlette` pin bump (`>=2,<3` vs. `>=2.1,<3`).
- Whether `_now_iso()` helper lives inline in `events.py` or in a future `app/core/timing.py`.
- `MemoryObjectSendStream` (modern anyio) vs. `anyio.Queue` (research example) — both satisfy D-04.
- Whether the SPA snapshot path wraps `get_upload` in `anyio.to_thread.run_sync` or calls it inline (<1 ms either way).
- Whether to add a `requestAnimationFrame` tween on the progress bar for visual smoothness.
- Where the inline Cache-Control smoke assertion lands (`tests/test_cache_headers.py` vs ad-hoc script) — Phase 5 supersedes either.

## Deferred Ideas (surfaced during auto-resolution; belong in other phases)

- SSE heartbeat (`ping=N`) — not needed on local loopback.
- Per-bin click-to-filter — REQ UI-03 wording is chromosome-level.
- SSE LLM token streaming — V2-AI-02.
- ETag / If-None-Match on `index.html` — `no-store, must-revalidate` supersedes.
- Offline-indicator banner on polling failure — Phase 6 UI polish candidate.
- Gene-symbol click-to-filter — V2-Q-01 (gene search deferred).
- URL-persisted filter state (`?chrom=7`) — UX polish for v1.1.
- Removing `class-variance-authority` — DELV-04, Phase 6.
- Structured logging + path rewriting project-wide — PLAT-06 / PLAT-10, Phase 6.
- Port-collision human-readable message — PLAT-07, Phase 6.
- SSE delivery guarantees (acked events) — not warranted for state-snapshot events.
- Per-upload click surfacing of `corrupted` status beyond "treat like failed" — Phase 6 UI-10.

---

**Summary:** 23 numbered sub-decisions across 7 gray areas, all auto-resolved to the recommended default. No scope creep accepted; all novel capabilities surfaced during discussion were redirected to Phase 5, Phase 6, V2 backlog, or explicit deferrals.
