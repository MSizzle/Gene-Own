# Phase 1: Truth-Layer Correctness - Context

**Gathered:** 2026-04-23
**Status:** Ready for planning
**Mode:** `--auto` (all gray areas resolved to recommended defaults; see DISCUSSION-LOG.md for full trail)

<domain>
## Phase Boundary

**What this phase delivers:** the deterministic truth layer — variant lookup, ingest transactional semantics, upload size cap, and DuckDB file-format/schema versioning — becomes correct and durable before any other layer reads from it.

Five observable conditions must hold at the end of this phase (quoted from ROADMAP.md §Phase 1 Success Criteria):

1. `POST /api/variants/{variant_id}/explain` finds any variant by ID regardless of rank or DB size — zero 404s for valid IDs even when the DB holds millions of rows.
2. Uploading a VCF that fails partway through (malformed line at ~60% in) leaves **zero** rows for that `upload_id` after the `failed` status is set; re-uploading the same file with the same `upload_id` never produces duplicates.
3. Uploading a file larger than the configured cap (2 GB) returns HTTP 413 with a human-readable `detail` suggesting `.vcf.gz` compression — the server never streams an oversized file to disk.
4. Starting the server against a DuckDB file created by an incompatible library version halts startup with a "move `helixarchive.duckdb` aside or export first" message — never a silent crash on the first query.
5. `GET /api/variants?high_impact_only=&limit=&offset=` returns a deterministically ordered, clamped (`limit ∈ [1, 500]`) page.

**Out of scope this phase (belongs elsewhere):**
- Job Manager / lifespan `anyio.TaskGroup` → **Phase 2** (INGEST-03, PLAT-03, PLAT-04)
- LLM prompt hardening → **Phase 3** (AI-01…09, SAFE-02)
- SSE progress, density materialization, polling hardening, CORS removal → **Phase 4**
- Pytest/vitest suites → **Phase 5** (Phase 1 writes minimal test hooks; full suites are Phase 5's work)
- Broader VCF record support (symbolic ALT, multi-sample, INFO typing, gzip-truncation) → **Phase 6**

</domain>

<decisions>
## Implementation Decisions

### Requirements Anchored (locked by REQUIREMENTS.md — no re-litigation)

- **D-00:** Phase 1 closes REQs INGEST-02, INGEST-04, INGEST-05, QUERY-01, QUERY-02, QUERY-03, PLAT-01, PLAT-02. Each is falsifiable; they are the only acceptance criteria for this phase.

### DuckDB File-Format Migration Policy (Open Research Flag — now resolved)

- **D-01: Refuse to start with export instructions on any file-format mismatch.** The server never auto-renames, never auto-migrates, never silently overwrites a DuckDB file whose stored `duckdb_version_at_create` is incompatible with the running library version. Startup raises a clear instruction: "Refusing to start: `helixarchive.duckdb` was created with DuckDB vX.Y; this process uses vA.B. Move the file aside (`mv app/data/helixarchive.duckdb app/data/helixarchive.duckdb.bak-<ts>`) or export first, then restart."

  *Source:* REQ PLAT-01 ("refuses to start with a clear 'move ... aside or export first' message"), research SUMMARY.md §Gaps to Resolve #1, PITFALLS.md §6. Auto-rename was considered and rejected — genomic data is non-replaceable; "refuse + instruct" is the only policy that cannot destroy user data without explicit user action.

- **D-02: Version-mismatch compare is MAJOR.MINOR, not exact-string.** The stored `duckdb_version_at_create` is compared against the running `duckdb.__version__` on `MAJOR.MINOR` (e.g. `"1.4.1"` and `"1.4.4"` are compatible; `"1.4.x"` and `"1.5.x"` are not; `"1.x"` and `"2.x"` are not). Patch bumps preserve file format per DuckDB release notes; minor/major bumps may not. Strict exact-string compare was rejected because it would refuse startup on every `pip install --upgrade duckdb` within an LTS series.

- **D-03: Legacy DB (pre-`schema_meta`) is fix-forward-seeded on first upgrade.** If `helixarchive.duckdb` exists and has no `schema_meta` table, initialization creates the table and inserts a single row `(schema_version=1, duckdb_version_at_create=<current>, applied_at=now())` and emits one `logger.warning(...)` line: "Seeded schema_meta for pre-versioning database. Future mismatches will refuse to start per PLAT-01." Rationale: HelixArchive is brownfield-dev, the only existing DB is the ~2.3 MB `sample.vcf` fixture; refusing to start on that would block every developer. Production safety kicks in immediately after this one-time seed.

### Ingest Transactional Semantics

- **D-04: Single long-lived connection, whole-file `BEGIN`/`COMMIT`/`ROLLBACK`.** `process_vcf_file(upload_id, path)` opens one `duckdb.connect(...)` at entry, `BEGIN TRANSACTION`s, runs `DELETE FROM variants WHERE upload_id = ?` immediately after `BEGIN`, then drives the streaming `iter_vcf_records` loop with batched `executemany` inserts, then `COMMIT`. Any exception — `VCFParseError`, `zlib.error`, `duckdb.Error`, `KeyboardInterrupt` — triggers `ROLLBACK` before the `update_upload_status(..., 'failed', ...)` call. The connection closes in `finally`. This replaces the current `insert_variants` pattern (new short-lived connection per batch) inside `app/core/vcf_parser.py`.

  *Source:* REQ INGEST-04 verbatim; research ARCHITECTURE.md §Truth Layer Hardening; closes concerns H2 and Pitfall 16 ("completed ≠ durable") in one change.

- **D-05: Idempotent DELETE lives inside the transaction, at the top.** `DELETE FROM variants WHERE upload_id = ?` is the first statement after `BEGIN`, not in the FastAPI handler and not in the `except` path. Semantics:
  - First-time ingest with a fresh UUID: DELETE is a no-op, inserts proceed, COMMIT.
  - Retry with the same `upload_id` (rare — reconciler path arriving in Phase 2): DELETE removes the prior rows, inserts proceed, COMMIT replaces them atomically.
  - Parse failure on first-time ingest: ROLLBACK → DB state is what it was before (zero rows for that upload_id). Success criterion #2 is met.
  - Parse failure on retry: ROLLBACK → prior completed rows are restored (not destroyed by a bad retry). This is desirable and consistent with "no duplicates" (INGEST-05).

  *Source:* REQ INGEST-05 ("DELETE ... before streaming so retries never leave duplicate rows"); combined with D-04, gives atomic replace-on-success / restore-on-failure semantics.

- **D-06: The `update_upload_status(..., 'processing'/'completed'/'failed', ...)` calls are out-of-transaction.** Upload status writes happen on a *separate* short-lived connection (the existing `get_connection()` context manager). Rationale: if the variants transaction rolls back, the `uploads` row should still reflect "failed" — conflating them would either (a) lose the failure record on ROLLBACK or (b) commit partial state on a mid-txn crash. Single long-lived connection is for **variants**, not for **uploads metadata**. Confirmed consistent with Pitfall 16's prevention (startup verification in Phase 2 catches any `completed`-row-with-zero-variants mismatch).

### Variant Lookup (QUERY-02, QUERY-03)

- **D-07: New `get_variant(variant_id: str) -> dict[str, Any] | None` in `app/core/database.py`.** Signature mirrors `get_upload`. Body: single indexed `SELECT variant_id, upload_id, chrom, pos, record_id, ref, alt, qual, filter, gene, impact, is_high_impact, info_json FROM variants WHERE variant_id = ? LIMIT 1`. `variant_id` is already PRIMARY KEY so the lookup is O(log n). Returns `None` on miss; the route translates that to HTTP 404.

- **D-08: `/api/variants/{variant_id}/explain` in `routes.py` drops the O(500) scan.** The current line `matches = [row for row in query_variants(limit=500) if row["variant_id"] == variant_id]` is replaced by `row = get_variant(variant_id)` with a `None` → 404 branch. This closes concern H1 directly.

### Query Pagination Determinism (QUERY-01)

- **D-09: `variant_id ASC` is the final tiebreaker in the query ordering.** REQ QUERY-01 mandates `is_high_impact DESC, qual DESC NULLS LAST, chrom, pos`; the phase adds `, variant_id ASC` as the last column. Without it, two rows with identical leading keys (possible on duplicate positions within one upload, or two uploads sharing a coordinate) can swap between queries — breaking the word "deterministically" in the REQ. The tiebreaker is free: `variant_id` is already PRIMARY KEY so an index backs the sort.

- **D-10: `limit` is server-clamped to `[1, 500]`; `offset` is server-clamped to `[0, ∞)`.** The handler in `routes.py` already does `min(max(limit, 1), 500)`; that stays. `offset` (currently not a query parameter) becomes a new optional `int` parameter defaulting to `0`, validated `>= 0` (HTTP 400 otherwise), and passed through to a new `offset` kwarg on `query_variants`.

### Upload Size Limit (INGEST-02)

- **D-11: Enforce 2 GB via header-check-then-stream-tally (defense in depth).** Order:
  1. If `file.size is not None and file.size > MAX_UPLOAD_BYTES`: raise HTTP 413 immediately, do not open `destination`.
  2. Otherwise stream via a bounded-copy helper that aborts when running byte count exceeds `MAX_UPLOAD_BYTES`, raising HTTP 413 and deleting the partial file on abort.

  `file.size` from FastAPI's `UploadFile` is only reliably populated when the client sent `Content-Length` and the multipart part was fully buffered; streaming clients leave it `None`. Stream-tally is the authoritative defense. Both together give a fast-fail path for well-behaved clients and a safe path for streaming clients.

- **D-12: `MAX_UPLOAD_BYTES` lives in `app/core/config.py`.** Default `2 * 1024 * 1024 * 1024` (2 GiB). A new optional env var `HELIXARCHIVE_MAX_UPLOAD_BYTES` overrides it for tests (ingest of a 2 KiB fixture with a 1 KiB cap exercises the stream-tally path). No `.env` parsing library — plain `os.environ.get` with `int(...)` coercion.

- **D-13: 413 response uses the FastAPI-default `{detail: "..."}` shape.** Body: `"Upload exceeds 2 GB limit. Try compressing with `gzip your.vcf` to produce a `.vcf.gz` — gzip typically shrinks VCFs 3–5×."` Phase 6's UI-10 standardizes error envelopes across all endpoints; Phase 1 should not pre-design that. The `detail` text is rich enough that a human reading the raw response understands what to do.

### Schema Versioning (PLAT-01, PLAT-02)

- **D-14: `schema_meta` table schema exactly as REQ PLAT-02 specifies.** `CREATE TABLE IF NOT EXISTS schema_meta (schema_version INT NOT NULL, duckdb_version_at_create TEXT NOT NULL, applied_at TIMESTAMP NOT NULL DEFAULT now())`. Expected to hold exactly one row at all times. `initialize_database()` reads this row first, before any other table operation.

- **D-15: `schema_version` starts at 1 in this phase.** The column exists for future use; Phase 1 does not need an ALTER path. Any future schema bump in a later phase (none currently planned for v1) increments the number and runs a targeted migration function; for v1 the value stays `1`.

### Test Strategy for PLAT-01 (planning hand-off, not phase deliverable)

- **D-16: Verify refuse-to-start via a fixture that pre-populates `schema_meta`.** A test fixture creates a DuckDB file, runs `CREATE TABLE schema_meta(...)` and `INSERT INTO schema_meta VALUES (1, '99.0.0-fake-future', now())`, then invokes `initialize_database()` and asserts the expected `RuntimeError`/exit with the user-facing message string. No monkeypatching of `duckdb.__version__`, no binary file corruption. This test is specified in CONTEXT.md for Phase 5 to implement; Phase 1 only writes the production code path and a smoke test.

### Claude's Discretion

Left open for the planner — each is a technical choice that does not affect success criteria:

- Exact exception class raised for version mismatch: `RuntimeError` vs. a new `DatabaseVersionError(RuntimeError)`. Either works as long as the user-facing message is present.
- Whether `get_variant` returns the `JSON`-parsed `info` dict or the raw `info_json` string (current `query_variants` returns the string; may or may not be parsed in the route).
- Whether to add an explicit `offset` to `query_variants(upload_id=..., high_impact_only=..., limit=..., offset=...)` signature in this phase or defer the param wiring. Research prefers adding it now (it's one line) so Phase 4's density-click-filter handoff is clean.
- Whether the stream-tally helper lives in `routes.py` or a new `app/core/upload.py`. Either is fine; scoping hint: one file per phase to keep diffs readable.
- Bounded-copy chunk size (default `1 MiB`); hobbyist laptop RAM is plentiful.

### Folded Todos

None — STATE.md `Pending Todos` is empty.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase-level source of truth
- `.planning/ROADMAP.md` §Phase 1 — goal, success criteria, requirements list, research flag.
- `.planning/REQUIREMENTS.md` — INGEST-02, INGEST-04, INGEST-05, QUERY-01, QUERY-02, QUERY-03, PLAT-01, PLAT-02 (the 8 REQs for this phase).
- `.planning/PROJECT.md` — Core Value ("deterministic correctness first"), Constraints, Key Decisions table.
- `.planning/STATE.md` §Blockers/Concerns — the DuckDB migration-policy research flag now resolved in D-01/D-02/D-03.

### Research (prescriptive verdicts for this phase)
- `.planning/research/SUMMARY.md` §Phase 1 — rationale, deliverables, exit criterion; §Gaps to Resolve #1 — DuckDB migration-policy framing.
- `.planning/research/STACK.md` — DuckDB version pin (`>=1.4,<2`, prefer `>=1.4.4` LTS), `duckdb_version_at_create` column motivation.
- `.planning/research/ARCHITECTURE.md` §Truth Layer Hardening — connection-scoped transaction; `get_variant` DAL helper; schema-meta dual-track.
- `.planning/research/PITFALLS.md` — Pitfall 6 (file-format mismatch), Pitfall 16 ("completed ≠ durable"), Pitfall 10 (path-leak hygiene carried to Phase 6 but anchored here).

### Codebase (what exists today; what must change)
- `.planning/codebase/CONCERNS.md` §H1 (`/explain` O(500) scan), §H2 (no rollback), §H3 (no size cap), §M1 (schema drift) — the four concerns this phase closes.
- `.planning/codebase/ARCHITECTURE.md` — layered-monolith boundary; Truth↔Explanation invariant.
- `.planning/codebase/STRUCTURE.md` §`app/core/database.py` symbol table — where to add `get_variant`, how to extend `initialize_database`, where `query_variants` lives.
- `.planning/codebase/CONVENTIONS.md` — no-`print`, `logger = logging.getLogger(__name__)` per module, `Path.relative_to(DATA_DIR)` before logging paths.
- `.planning/codebase/STACK.md` — current runtime dep versions in `requirements.txt` for context.

### Spec (authoritative for scope boundaries)
- `genown_initial_scope.md` §3A — VCF-parser strategy context (the hand-rolled decision that bounds what errors ingest must recover from).
- `genown_initial_scope.md` §4 — file layout (`main.py` at root; `app/{api,core,web,data}/`).

### Existing code to modify (primary edit surface)
- `app/core/database.py` — add `get_variant`, extend `initialize_database` with `schema_meta`, add version-mismatch check.
- `app/core/vcf_parser.py` — rewrite `process_vcf_file` to drive a single long-lived connection; move `insert_variants`' connection management out.
- `app/api/routes.py` — swap scan → `get_variant` call in `/explain`; add size-cap pre-check in `upload_vcf`; add `offset` parameter to `/variants`.
- `app/core/config.py` — add `MAX_UPLOAD_BYTES` constant + env-var override.
- `main.py` — lifespan wiring for the migration-policy refuse-to-start path (halt before `uvicorn.run` yields control).

### External specs (consult as needed)
- DuckDB release notes / storage-format discussion (#16583) — compatibility guarantees justifying D-02's MAJOR.MINOR compare rule.
- FastAPI `UploadFile` docs — `file.size` population semantics for D-11.
- VCFv4.3 samtools hts-specs — authoritative for "malformed line" decision; only invoked indirectly by parser tests.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- **`get_connection()` context manager** (`app/core/database.py:15-22`): existing short-lived connection pattern — keep for `uploads` writes; the new long-lived variant-ingest connection is a *different* pattern and should not share the contextmanager.
- **`update_upload_status`** (`app/core/database.py:83-118`): already parameter-rich enough to carry `error_message` and `next_steps`; no API change needed for failed-ingest reporting.
- **`query_variants`** (`app/core/database.py:185-213`): extendable with an `offset` kwarg; ordering clause is a single line — add the `variant_id` tiebreaker here.
- **`rows_to_dicts`** (`app/core/database.py:10-12`): reuse for `get_variant` body.
- **`ensure_local_storage()`** (`app/core/config.py`): already creates `app/data/` and `app/data/uploads/` — no changes needed.
- **FastAPI `UploadFile` + `File(...)`** in `routes.py`: existing `shutil.copyfileobj(file.file, handle)` must become a bounded copy; the rest of the upload handler stays.

### Established Patterns
- **Connection-per-call (short-lived)**: current code opens a connection per DAL function. Phase 1 introduces a *deliberate exception* for `process_vcf_file` only — long-lived connection wrapped in `BEGIN`/`COMMIT`. Other callers keep short-lived connections.
- **`dict[str, Any]` return types**: plain dicts, no pydantic (per `.planning/codebase/CONVENTIONS.md`). Hand-maintained TS types in `app/web/src/types/api.ts` — `get_variant` body does not need a new TS type (the `/explain` response shape is unchanged from the caller's POV).
- **Lifespan hook** (`main.py:17-20`): currently calls only `initialize_database()`. Phase 1 extends that call path to perform the migration-policy check — if it raises, the lifespan generator never yields, the server never starts.
- **No `print`, use `logger = logging.getLogger(__name__)` per module**: Phase 1 introduces two logger lines — one for the legacy-DB seed in `database.py`, one for the transaction rollback path in `vcf_parser.py`.

### Integration Points
- **`main.py:17-20` lifespan** — migration check runs here, before `initialize_database()`'s CREATEs, because the check must refuse *before* schema mutation.
- **`app/api/routes.py:85-96` `/explain` handler** — single-line change from scan to `get_variant` call.
- **`app/api/routes.py:29-49` `upload_vcf` handler** — size-cap pre-check + bounded copy.
- **`app/core/vcf_parser.py:14-73` `process_vcf_file`** — primary rewrite; the whole function becomes a `try/finally` around a long-lived connection.

### What NOT to touch in Phase 1
- `app/core/ai.py` — locked boundary, do not import; Phase 3 work.
- `app/core/annotators.py` — registry refactor is Phase 5.
- `app/web/src/*` — no UI changes required for Phase 1 (the `/explain` 404 fix is invisible to the UI, which already handles 404). UI polish lives in Phases 4 and 6.
- CORS middleware removal — Phase 4 work (`PLAT-08`), not here.
- `FastAPI BackgroundTasks` usage — still in place for Phase 1; Phase 2 replaces it. Phase 1 simply makes the ingest function transactionally correct.

</code_context>

<specifics>
## Specific Ideas

- **Exact wording of the refuse-to-start message** should include the exact path (`app/data/helixarchive.duckdb`) and a concrete shell command (`mv ... ...bak-<UTC-ISO-timestamp>`). The user will read this message in a terminal, not a UI — it has to be copy-pasteable.
- **The 413 `detail` text** should mention gzip by name with a concrete shell command (`gzip your.vcf`) — hobbyist users may not know that `.vcf.gz` is the compressed form of `.vcf`.
- **The `next_steps` text on rollback** stays roughly as the existing template in `vcf_parser.py:68-71` ("Confirm the file is a valid VCF/VCF.GZ with a #CHROM header, then try uploading it again.") but gets a new concrete hint: "All partial rows were rolled back; no cleanup needed on your side."
- **`get_variant` response includes `info_json` as a raw JSON string**, matching `query_variants`' current behavior. The `/explain` handler already passes `matches[0]` into `explain_variant(...)`, which reads individual keys — no parsing needed at the DAL boundary.

</specifics>

<deferred>
## Deferred Ideas

- **`offset` parameter validation error envelope** — the structured `{error, what_went_wrong, next_steps}` response shape (UI-10) is deferred to Phase 6; Phase 1 uses FastAPI's default `detail` field.
- **Auto-migrate on minor-version bump within an LTS series** — could in principle run a DuckDB `EXPORT DATABASE` + re-import on first-run-after-upgrade. Deferred as V2-OPS-03 candidate; genomic data loss risk makes "refuse and instruct" the only v1 policy.
- **`schema_version` bump machinery** — a real ALTER path for when a future phase changes column types. Not needed in v1 (no schema changes after this one). If Phase 6 or a V1.1 changes columns, a new phase will add the machinery.
- **Compressed-stream-aware size check** — checking decompressed size for `.vcf.gz` before streaming would require reading the gzip trailer. 2 GB is the cap on the uploaded bytes (what hits the disk), not the decompressed bytes. A 2 GiB `.vcf.gz` decompresses to ~8–10 GiB, which ingest handles row-by-row; no RAM cap needed at this layer.
- **Per-upload rate limiting** — local-only tool, single user, not a concern.

</deferred>

---

*Phase: 01-truth-layer-correctness*
*Context gathered: 2026-04-23*
*Mode: --auto (all 9 gray areas auto-resolved to recommended defaults; see 01-DISCUSSION-LOG.md for the full trail)*
