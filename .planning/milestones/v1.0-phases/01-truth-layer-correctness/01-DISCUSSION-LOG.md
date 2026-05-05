# Phase 1: Truth-Layer Correctness - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in `01-CONTEXT.md` — this log preserves the alternatives considered.

**Date:** 2026-04-23
**Phase:** 01 — Truth-Layer Correctness
**Mode:** `--auto` (no interactive questions; Claude selected the recommended default for each gray area)
**Areas discussed:** DuckDB Migration Policy; Version-Mismatch Compare Semantics; Legacy DB Seeding; Ingest Transaction Scope; Idempotent DELETE Placement; Upload Size Limit Enforcement; Query Ordering Tiebreaker; 413 Response Shape; Test Strategy for PLAT-01

---

## DuckDB Migration Policy

| Option | Description | Selected |
|--------|-------------|----------|
| Refuse to start with export instructions | Halt with a clear `"move helixarchive.duckdb aside or export first"` message; never mutate user data automatically. Matches REQ PLAT-01 verbatim. | ✓ |
| Auto-rename to `.bak-<ts>` and recreate | Move the old file aside under a timestamped name and initialize a fresh DB. Minimizes dev friction; risks destroying precious genomic data silently. | |
| Hybrid: attempt forward migration, fall back to refuse | Try `EXPORT DATABASE` + re-import; refuse if that fails. Adds ~80 LoC of migration machinery for v1; not needed yet. | |

**Auto-selected:** Refuse to start with export instructions (recommended — REQ PLAT-01 is already worded this way; research SUMMARY.md §Gaps to Resolve #1 prefers refuse; never destroys genomic data without explicit user action).
**Notes:** Resolves the Phase 1 research flag flagged in ROADMAP.md and STATE.md. Landed as **D-01** in CONTEXT.md.

---

## Version-Mismatch Compare Semantics

| Option | Description | Selected |
|--------|-------------|----------|
| Strict exact-string compare | Any difference refuses. Safest on paper; refuses on every patch bump (1.4.1 → 1.4.4) — developer friction. | |
| MAJOR-only compare | Refuse only when major version changes (1.x → 2.x). Misses 1.4 → 1.5 file-format breaks. | |
| MAJOR.MINOR compare | Refuse on major or minor bump; tolerate patch bumps within a minor series. Matches DuckDB's stated compatibility guarantees. | ✓ |
| Curated "compatible-versions" list | Ship an allow-list in config. Most accurate; also most maintenance-heavy. | |

**Auto-selected:** MAJOR.MINOR compare (recommended — DuckDB release notes confirm patch releases preserve file format; minor and major bumps may not; this rule keeps false positives low while still catching real format breaks).
**Notes:** Landed as **D-02** in CONTEXT.md.

---

## Legacy DB Seeding (Brownfield Fix-Forward)

| Option | Description | Selected |
|--------|-------------|----------|
| Seed `schema_meta` with current version on first startup | If the table is missing, insert `(schema_version=1, duckdb_version_at_create=<current>, applied_at=now())` with a one-time `logger.warning`. Brownfield-friendly; production safety kicks in on the next mismatch. | ✓ |
| Refuse to start until user exports/deletes | Force a clean DB. Safest for production; blocks every developer on the existing ~2.3 MB sample DB. | |
| Auto-rename to `.legacy.duckdb` and recreate | Preserves the old file. Adds dev cognitive load; inconsistent with D-01's "never auto-rename" posture. | |

**Auto-selected:** Seed `schema_meta` with current version on first startup (recommended — HelixArchive is brownfield-dev; the existing DB holds only the sample fixture; seeding keeps every dev unblocked without undermining the production refuse-to-start policy).
**Notes:** Landed as **D-03** in CONTEXT.md. The one-time `logger.warning` carries the text "Seeded schema_meta for pre-versioning database. Future mismatches will refuse to start per PLAT-01."

---

## Ingest Transaction Scope

| Option | Description | Selected |
|--------|-------------|----------|
| Single long-lived connection, whole-file `BEGIN`/`COMMIT`/`ROLLBACK` | One `duckdb.connect(...)`, one txn around `DELETE` + batched inserts. Closes H2 and Pitfall 16 in one change. Matches REQ INGEST-04 verbatim. | ✓ |
| Multiple batched transactions with on-failure `DELETE WHERE upload_id=?` | Keep short-lived connections per batch; compensate by deleting on failure. Two code paths to maintain; race-prone if the `except` itself fails. | |
| Batched with each batch in its own mini-txn | Fine-grained durability; violates "rollback leaves zero rows" because committed batches stay committed. | |

**Auto-selected:** Single long-lived connection, whole-file transaction (recommended — REQ INGEST-04 literal; research ARCHITECTURE.md §Truth Layer Hardening; closes H2 and Pitfall 16 simultaneously).
**Notes:** Landed as **D-04** and **D-06** in CONTEXT.md. Crucially, `uploads` status writes stay out-of-transaction on a separate short-lived connection — conflating them would either lose the failure record on ROLLBACK or commit partial state on mid-txn crash.

---

## Idempotent DELETE Placement

| Option | Description | Selected |
|--------|-------------|----------|
| Top of `process_vcf_file`, inside the BEGIN/COMMIT | `DELETE` is the first statement after `BEGIN`, before batched inserts. Retries behave atomically: on success, old rows replaced; on failure, prior state restored. | ✓ |
| In the FastAPI route handler before background task is scheduled | Pre-emptively delete. Runs outside the ingest txn — a crash between DELETE and BEGIN leaves the DB in a gap state. | |
| In the `except` path (only on failure) | Only delete when something goes wrong. Fails INGEST-05's "retries never leave duplicate rows" when the prior txn committed. | |

**Auto-selected:** Top of `process_vcf_file`, inside the transaction (recommended — matches REQ INGEST-05's "DELETE before streaming" semantics; the Job Manager arrives in Phase 2 but the semantic is identical; rollback-restores-prior-state is a desirable property, not a bug).
**Notes:** Landed as **D-05** in CONTEXT.md with the full atomic-replace-on-success / restore-on-failure rationale.

---

## Upload Size Limit Enforcement

| Option | Description | Selected |
|--------|-------------|----------|
| Header check first, stream-with-running-tally fallback | Fast-fail on `file.size` when populated; stream-tally as defense-in-depth. ~15 LoC. | ✓ |
| `file.size` only | Simple; `file.size` is `None` for streaming clients — fails open. | |
| Stream-with-running-tally only | Correct but does I/O before rejecting even when size is known up-front. | |
| Pre-flight `Content-Length` header check in middleware | Works for well-behaved clients; invasive (middleware changes), doesn't help streaming clients. | |

**Auto-selected:** Header check then stream-tally fallback (recommended — combines both for defense-in-depth; `UploadFile.size` is not always populated; stream-tally abort is the authoritative defense).
**Notes:** Landed as **D-11** and **D-12** in CONTEXT.md. `MAX_UPLOAD_BYTES` lives in `config.py` with an `HELIXARCHIVE_MAX_UPLOAD_BYTES` env-var override for tests. Bounded-copy chunk size is `1 MiB` by default.

---

## Query Ordering Tiebreaker

| Option | Description | Selected |
|--------|-------------|----------|
| Add `variant_id ASC` as final tiebreaker | Append to REQ QUERY-01's specified ordering. Tiebreaker on PRIMARY KEY → free via existing index. | ✓ |
| Leave ordering as REQ QUERY-01 literal | Stop at `chrom, pos`. Two rows with identical leading keys can swap between queries — breaks "deterministically" in the REQ. | |

**Auto-selected:** Add `variant_id ASC` tiebreaker (recommended — REQ QUERY-01 says "deterministically ordered"; without the tiebreaker, duplicate (is_high_impact, qual, chrom, pos) tuples can swap; the column is indexed via PRIMARY KEY so the sort is free).
**Notes:** Landed as **D-09** in CONTEXT.md. Also added **D-10**: `offset` parameter with server-clamp `>= 0`.

---

## 413 Response Shape

| Option | Description | Selected |
|--------|-------------|----------|
| FastAPI default `{detail: "..."}` | `detail` text is rich enough to be human-readable from a raw response. Phase 6's UI-10 standardizes error envelopes later. | ✓ |
| Structured `{error, what_went_wrong, next_steps}` | Future-UI-compatible; belongs to Phase 6 scope. Pre-designing here risks churn when UI-10 finalizes the envelope. | |

**Auto-selected:** FastAPI default (recommended — UI-10 is Phase 6 work; Phase 1 should not pre-design the error envelope).
**Notes:** Landed as **D-13** in CONTEXT.md. The `detail` text names gzip explicitly with a concrete shell command: "Upload exceeds 2 GB limit. Try compressing with `gzip your.vcf` to produce a `.vcf.gz` — gzip typically shrinks VCFs 3–5×."

---

## Test Strategy for PLAT-01

| Option | Description | Selected |
|--------|-------------|----------|
| Fixture pre-populates `schema_meta` with a fake future version | Real code path (read schema_meta → compare → refuse) runs end-to-end; no mocking of library internals. ~15 LoC. | ✓ |
| Mock `duckdb.__version__` at import time | Mocks library internals; brittle across duckdb bumps. | |
| Monkeypatch the version-check function | Tests the monkeypatch, not the production path. | |

**Auto-selected:** Fixture pre-populates `schema_meta` with `duckdb_version_at_create='99.0.0-fake-future'` (recommended — exercises the real code path; portable; no library mocking).
**Notes:** Landed as **D-16** in CONTEXT.md with a handoff note: Phase 5 implements the full pytest fixture; Phase 1 writes the production code path plus a smoke test.

---

## Claude's Discretion

Planner has flexibility on these (recorded in CONTEXT.md §Claude's Discretion):

- Exact exception class for version mismatch (`RuntimeError` vs. new `DatabaseVersionError`).
- Whether `get_variant` parses `info_json` at the DAL boundary or returns the raw string.
- Whether the `offset` parameter wires through in this phase or waits for Phase 4's density-click-filter work.
- Whether the stream-tally helper lives in `routes.py` or a new `app/core/upload.py`.
- Bounded-copy chunk size (default suggestion: `1 MiB`).

---

## Deferred Ideas

- Structured error envelope for 413 → Phase 6 (UI-10).
- Auto-migrate on minor DuckDB bump within an LTS series → V2 candidate.
- `schema_version` bump machinery (real ALTER path) → deferred to the first phase that actually changes schema.
- Compressed-stream-aware size check (checking decompressed size for `.vcf.gz`) → not needed; 2 GB cap is on uploaded bytes.
- Per-upload rate limiting → local-only tool, single user, not a concern.
