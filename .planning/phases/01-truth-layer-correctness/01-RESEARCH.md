# Phase 1: Truth-Layer Correctness — Research

**Researched:** 2026-04-23
**Domain:** DuckDB transactional integrity, FastAPI upload streaming, Python version compare, brownfield schema versioning
**Confidence:** HIGH (DuckDB behavior empirically verified against the project's installed 1.5.2; FastAPI/Starlette `UploadFile.size` verified against installed class; lifespan halt pattern test-run)

This research fills the HOW gaps the planner needs on top of CONTEXT.md's 16 locked decisions. It is **prescriptive**, not exploratory — every recommendation is either empirically verified in the project's own `.venv` or cited to official docs. All "fact of implementation" claims are `[VERIFIED]` against a script run; "best practice" claims are `[CITED]`.

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**DuckDB File-Format Migration Policy:**

- **D-01: Refuse to start with export instructions on any file-format mismatch.** Never auto-renames, never auto-migrates, never silently overwrites. Startup raises a clear instruction: "Refusing to start: `helixarchive.duckdb` was created with DuckDB vX.Y; this process uses vA.B. Move the file aside (`mv app/data/helixarchive.duckdb app/data/helixarchive.duckdb.bak-<ts>`) or export first, then restart."
- **D-02: Version-mismatch compare is MAJOR.MINOR, not exact-string.** Stored `duckdb_version_at_create` compared against running `duckdb.__version__` on `MAJOR.MINOR` (`"1.4.1"` and `"1.4.4"` compatible; `"1.4.x"` and `"1.5.x"` not).
- **D-03: Legacy DB (pre-`schema_meta`) is fix-forward-seeded on first upgrade.** If `helixarchive.duckdb` exists with no `schema_meta` table, initialization creates the table and inserts `(schema_version=1, duckdb_version_at_create=<current>, applied_at=now())` plus one `logger.warning(...)` line: "Seeded schema_meta for pre-versioning database. Future mismatches will refuse to start per PLAT-01."

**Ingest Transactional Semantics:**

- **D-04: Single long-lived connection, whole-file `BEGIN`/`COMMIT`/`ROLLBACK`.** `process_vcf_file(upload_id, path)` opens one `duckdb.connect(...)` at entry, BEGIN, runs DELETE at top, drives streaming loop with batched `executemany` inserts, then COMMIT. Any exception triggers ROLLBACK before `update_upload_status(..., 'failed', ...)`. Connection closes in `finally`.
- **D-05: Idempotent DELETE lives inside the transaction, at the top.** `DELETE FROM variants WHERE upload_id = ?` is the first statement after `BEGIN`. Semantics: fresh UUID → no-op DELETE, inserts proceed. Retry with same upload_id → DELETE removes prior rows, inserts replace atomically. Parse failure → ROLLBACK leaves pre-txn state (zero rows on first ingest; prior completed rows restored on retry).
- **D-06: `update_upload_status(...)` writes are OUT-OF-TRANSACTION on a separate short-lived connection.** Upload status updates live on the existing `get_connection()` context manager. If variants transaction rolls back, the `uploads` row should still reflect "failed".

**Variant Lookup (QUERY-02, QUERY-03):**

- **D-07: New `get_variant(variant_id: str) -> dict[str, Any] | None` in `app/core/database.py`.** Single indexed `SELECT … FROM variants WHERE variant_id = ? LIMIT 1`. Returns None on miss; route translates to HTTP 404.
- **D-08: `/api/variants/{variant_id}/explain` in `routes.py` drops the O(500) scan.** Current scan replaced by `row = get_variant(variant_id)` with a `None` → 404 branch.

**Query Pagination Determinism (QUERY-01):**

- **D-09: `variant_id ASC` is the final tiebreaker in the query ordering.** Appended after `is_high_impact DESC, qual DESC NULLS LAST, chrom, pos`.
- **D-10: `limit` is server-clamped to `[1, 500]`; `offset` is server-clamped to `[0, ∞)`.** `offset` becomes a new optional int parameter defaulting to 0, validated `>= 0` (HTTP 400 otherwise), passed through to a new `offset` kwarg on `query_variants`.

**Upload Size Limit (INGEST-02):**

- **D-11: Enforce 2 GB via header-check-then-stream-tally (defense in depth).** (1) If `file.size is not None and file.size > MAX_UPLOAD_BYTES`: raise 413 immediately. (2) Otherwise stream via bounded-copy helper that aborts when running byte count exceeds the cap, raising 413 and deleting the partial file.
- **D-12: `MAX_UPLOAD_BYTES` lives in `app/core/config.py`.** Default `2 * 1024 * 1024 * 1024`. Optional env var `HELIXARCHIVE_MAX_UPLOAD_BYTES` overrides for tests.
- **D-13: 413 response uses the FastAPI-default `{detail: "..."}` shape.** Body: `"Upload exceeds 2 GB limit. Try compressing with 'gzip your.vcf' to produce a '.vcf.gz' — gzip typically shrinks VCFs 3–5×."` Phase 6 standardizes envelopes.

**Schema Versioning (PLAT-01, PLAT-02):**

- **D-14: `schema_meta` table schema:** `CREATE TABLE IF NOT EXISTS schema_meta (schema_version INT NOT NULL, duckdb_version_at_create TEXT NOT NULL, applied_at TIMESTAMP NOT NULL DEFAULT now())`. Holds exactly one row at all times. `initialize_database()` reads it first.
- **D-15: `schema_version` starts at 1 in this phase.** No ALTER path needed; future bumps are out-of-scope for v1.
- **D-16: Verify refuse-to-start via a fixture that pre-populates `schema_meta`.** Creates a DuckDB file, CREATEs `schema_meta`, INSERTs `(1, '99.0.0-fake-future', now())`, then invokes `initialize_database()` and asserts `RuntimeError`/exit with the user-facing message. No monkeypatching of `duckdb.__version__`. This test is Phase 5's deliverable; Phase 1 writes the production code path + a smoke test.

### Claude's Discretion

- Exact exception class for version mismatch: `RuntimeError` vs. `DatabaseVersionError(RuntimeError)`. Either works — user-facing message is what matters.
- Whether `get_variant` returns JSON-parsed `info` dict or raw `info_json` string (current `query_variants` returns the raw string; recommendation: **keep raw** for parity with `query_variants`, matching specifics §"get_variant response includes info_json as a raw JSON string").
- Whether to wire `offset` into `query_variants` now or defer. **Recommendation: wire now** (one line; Phase 4's density-click-filter handoff is cleaner).
- Whether stream-tally helper lives in `routes.py` or a new `app/core/upload.py`. **Recommendation: new `app/core/upload.py`** — keeps `routes.py` thin and gives tests a clean import target.
- Bounded-copy chunk size. **Recommendation: 1 MiB** (`1024 * 1024`); reasonable default for a laptop.

### Deferred Ideas (OUT OF SCOPE)

- `offset` parameter validation error envelope → Phase 6 (UI-10)
- Auto-migrate on minor-version bump within an LTS series → V2-OPS-03 candidate
- `schema_version` bump machinery (real ALTER path) → future phase only if schema changes
- Compressed-stream-aware size check (decompressed size for `.vcf.gz`) → not needed; 2 GB cap is on uploaded bytes, ingest is row-by-row
- Per-upload rate limiting → local-only tool, not applicable
- Job Manager / `anyio.TaskGroup` → Phase 2 (INGEST-03, PLAT-03, PLAT-04)
- LLM prompt hardening → Phase 3 (AI-01…09, SAFE-02)
- SSE progress, density materialization, polling hardening, CORS removal → Phase 4
- Pytest/vitest suites → Phase 5
- Broader VCF record support (symbolic ALT, multi-sample, INFO typing, gzip-truncation) → Phase 6
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| **INGEST-02** | Server rejects uploads >2 GB with HTTP 413 and a `.vcf.gz` hint. | §"Upload Size Cap Implementation" + §"FastAPI `UploadFile.size` Behavior" — two-phase header+stream-tally pattern; bounded-copy helper with abort-and-unlink. |
| **INGEST-04** | Ingest runs inside a single long-lived DuckDB connection wrapped in explicit `BEGIN`/`COMMIT`; on exception, `ROLLBACK` leaves zero rows for that `upload_id`. | §"DuckDB Long-Lived Transaction Pattern" — empirically verified BEGIN/COMMIT/ROLLBACK + `executemany` behavior; §"Rewrite of `process_vcf_file`". |
| **INGEST-05** | Ingest is idempotent: `DELETE FROM variants WHERE upload_id = ?` runs before streaming so retries never leave duplicate rows. | §"DuckDB Long-Lived Transaction Pattern" — DELETE-at-top-of-txn idiom; atomic replace-on-success / restore-on-failure semantics. |
| **QUERY-01** | `GET /api/variants?upload_id=&high_impact_only=&limit=&offset=` returns paginated, deterministic, clamped-to-[1,500] results. | §"Deterministic Ordering with `variant_id` Tiebreaker" + §"`offset` Validation and Wiring". |
| **QUERY-02** | `app/core/database.py` exposes `get_variant(variant_id)` doing a single indexed `SELECT … FROM variants WHERE variant_id = ? LIMIT 1`. | §"`get_variant` Against Existing Schema" — exact SELECT + dict shape matching `query_variants`. |
| **QUERY-03** | `POST /api/variants/<variant_id>/explain` uses `get_variant` — not an O(500) scan. | §"`get_variant` Against Existing Schema" — single-line route refactor. |
| **PLAT-01** | On startup, DuckDB file version compared against running library; mismatch refuses to start with "move aside or export first" message. | §"Refuse-to-Start Lifespan Integration" + §"Version Compare — MAJOR.MINOR". |
| **PLAT-02** | `schema_meta(schema_version INT, duckdb_version_at_create TEXT, applied_at TIMESTAMP)` tracks both app schema and DuckDB file-format version. | §"`schema_meta` Table: Create, Seed, Read" — exact CREATE + idempotent seed pattern. |
</phase_requirements>

## Summary

Phase 1 is a **quality-of-implementation** phase, not an architectural phase. The scaffolding exists; the work is (1) turning connection-per-batch into connection-per-file with a wrapping transaction, (2) replacing one O(500) scan with one indexed SELECT, (3) adding a size check before the upload hits disk, and (4) extending schema bootstrap with a one-row version-metadata table plus a refuse-to-start gate. Everything else CONTEXT.md locks down is consequence of these four.

The DuckDB Python API turned out to be more cooperative than research SUMMARY.md §Phase 1 assumed: the installed `duckdb 1.5.2` exposes `con.begin()` / `con.commit()` / `con.rollback()` as direct methods **in addition to** the SQL form `con.execute("BEGIN TRANSACTION")`. Either works; either is atomic; ROLLBACK after a parse error inside a BEGIN block leaves zero rows. Critically, **autocommit is ON by default** — each `execute()` outside a BEGIN is its own transaction, which is why the current per-batch code commits partial data on failure. The fix is literally: wrap the whole file in one BEGIN/COMMIT.

`UploadFile.size` is `int | None` as locked in D-11 — confirmed by reading the installed Starlette class: populated by the multipart parser when the client sends Content-Length and the part fully buffers, `None` for streaming / chunked-encoded requests. The bounded-copy fallback is therefore the authoritative defense, with the header check as a fast-fail path.

**Primary recommendation:** Use the SQL form (`con.execute("BEGIN TRANSACTION")`) for the long-lived ingest transaction — it matches the existing codebase's "parameterised SQL only" convention and appears uniformly in DuckDB's own docs. Keep the Python-method form for Phase 5's tests if a cleaner fixture API is wanted. Everything else flows from the CONTEXT.md decisions.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| DuckDB long-lived ingest transaction | Truth Layer (`app/core/vcf_parser.py`) | DAL (`app/core/database.py`) | Transaction scope owned by the ingest orchestrator; DAL provides the connection factory. |
| Indexed variant lookup (`get_variant`) | DAL (`app/core/database.py`) | API (`app/api/routes.py`) | DAL owns schema knowledge (PRIMARY KEY → indexed lookup); route is a thin translator (None → 404). |
| Upload size cap (header + stream-tally) | API (`app/api/routes.py`) + helper (`app/core/upload.py` NEW) | Config (`app/core/config.py`) | Boundary enforcement at request edge; config provides the constant + env override. |
| Schema version check + seed | DAL (`app/core/database.py`) initialization | Lifespan (`main.py`) | DAL owns table creation and version check; lifespan orchestrates refuse-to-start. |
| Query ordering determinism | DAL (`app/core/database.py:query_variants`) | — | Pure DAL concern — ordering clause is SQL, not API. |
| `offset` pagination | DAL (`app/core/database.py:query_variants`) + API (`app/api/routes.py:variants`) | — | DAL receives new kwarg; API handler clamps and passes through. |

## Standard Stack

### Core — Already Pinned, No Additions in Phase 1

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `duckdb` | `>=1.4,<2` (installed: 1.5.2) | Transactional ingest, schema storage, indexed variant lookup | Project's locked DB engine; cp314 wheels; both `con.execute("BEGIN")` and `con.begin()` methods work `[VERIFIED: .venv python -c duckdb.__version__ → 1.5.2]` |
| `fastapi` | `>=0.115,<1.0` | HTTP handler, `UploadFile` with `size` attribute, `HTTPException` for 413 | Installed; `UploadFile` inherits Starlette's with `size: int \| None` `[VERIFIED: starlette.datastructures.UploadFile signature]` |
| `python-multipart` | `>=0.0.9` | Multipart form parsing that populates `UploadFile.size` | Already in `requirements.txt`; required by `UploadFile` |
| `duckdb.__version__` (module attr) | runtime | Running library version for MAJOR.MINOR compare | Empirically: `"1.5.2"` — a plain `MAJOR.MINOR.PATCH` string `[VERIFIED: duckdb.__version__]` |

**No new runtime dependencies in Phase 1.** The phase is pure code against existing pins.

### Supporting — Stdlib Only

| Import | Purpose | Where |
|--------|---------|-------|
| `logging` | `logger = logging.getLogger(__name__)` per module; `logger.warning()` / `logger.exception()` | New calls in `database.py` (schema-meta seed) and `vcf_parser.py` (ROLLBACK path) |
| `os` | `os.environ.get("HELIXARCHIVE_MAX_UPLOAD_BYTES")` for env override | `app/core/config.py` |
| `pathlib.Path` | `Path.relative_to(DATA_DIR)` for path hygiene before logging | `vcf_parser.py`, `routes.py`, `database.py` |
| `shutil` | keep existing `shutil.copyfileobj` usage as inner primitive of bounded copy helper; or replace | `app/core/upload.py` (NEW) |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `con.execute("BEGIN TRANSACTION")` SQL form | `con.begin()` Python method | Both work `[VERIFIED]`; SQL form matches project "parameterised SQL only" convention in CONVENTIONS.md and appears in DuckDB's own docs; Python method is less typing. Use SQL form for production; either is fine in tests. |
| `os.environ.get` + `int(...)` | `pydantic-settings` | Pydantic-settings is a phase-6-or-later candidate per SUMMARY.md. Stay on stdlib per CONVENTIONS.md §Configuration. |
| Streaming-tally via `iter_content` / `UploadFile.read(chunk)` loop | `aiofiles` + async copy | Async adds complexity and a new dep. Stay sync per CONVENTIONS.md §Things to Avoid ("Do not introduce `async def` in `app/core/*`"); FastAPI runs sync handlers in a threadpool. |
| `packaging.version.parse` for version compare | Hand-rolled `split(".")[:2]` | `packaging` is not in `requirements.txt`; version string is plain `"1.5.2"` with no pre-release complications in our pin range (`>=1.4,<2`). Hand-roll a 6-line helper. |

**Installation:** No new packages. Version verification:

```bash
.venv/bin/python -c "import duckdb; print(duckdb.__version__)"
# 1.5.2  [VERIFIED 2026-04-23]
```

## Architecture Patterns

### System Architecture Diagram (Phase 1 data flow changes only)

```
POST /api/variants     POST /api/uploads         GET /api/variants/{id}/explain
     │                       │                         │
     │                       │ (file stream)           │
     │                       ▼                         │
     │         ┌─────────────────────────────┐         │
     │         │ routes.upload_vcf           │         │
     │         │  1. filename validation     │         │
     │         │  2. file.size > CAP? → 413  │         │◄── D-11(1)
     │         │  3. bounded-copy stream     │         │◄── D-11(2)
     │         │     (abort on overflow,     │         │
     │         │      unlink partial)        │         │
     │         │  4. create_upload row       │         │
     │         │  5. bg_task process_vcf     │         │
     │         └──────────────┬──────────────┘         │
     │                        │                        │
     ▼                        ▼                        ▼
┌──────────────┐  ┌──────────────────────────┐  ┌────────────────────────┐
│ query_variants│  │ process_vcf_file (REWRITE)│  │ get_variant(id) [NEW]  │◄── D-07
│  + offset     │◄─│  update_upload_status    │  │  SELECT WHERE          │
│  + variant_id │  │   (short-lived conn)     │  │  variant_id=? LIMIT 1  │
│    tiebreaker │  │  ─── long-lived conn ─── │  │  returns dict|None     │
└───────┬───────┘  │  BEGIN TRANSACTION       │  └────────────┬───────────┘
        │          │  DELETE WHERE upload_id=?│◄── D-05       │
        │          │  FOR record in iter_vcf: │               │ None→404
        │          │    batch.append(annotate)│               ▼
        │          │    if batch>=1000:       │         explain_variant(row)
        │          │      executemany INSERT  │◄── D-04
        │          │  executemany INSERT tail │
        │          │  COMMIT                  │
        │          │  ─── on Exception ───    │
        │          │  ROLLBACK; re-raise      │◄── D-04
        │          │  ─── finally ───         │
        │          │  con.close()             │
        └────┬─────┴──────────┬───────────────┘
             │                │
             ▼                ▼
    ┌─────────────────────────────────────┐
    │  app/data/helixarchive.duckdb       │
    │                                     │
    │  ┌──────────────┐ ┌─────────────┐   │
    │  │ schema_meta  │ │ variants    │   │
    │  │  (1 row)     │ │ (txn-scoped │   │
    │  │  version=1   │ │   inserts)  │   │
    │  │  dver=1.5.2  │ │             │   │
    │  └──────────────┘ └─────────────┘   │
    └─────────────────────────────────────┘

Lifespan startup (main.py):
  initialize_database()
    │
    ├─ ensure_local_storage()
    ├─ CREATE TABLE IF NOT EXISTS uploads/variants/schema_meta  ◄── D-14
    ├─ CREATE INDEX IF NOT EXISTS variants_upload_idx
    ├─ Seed schema_meta if empty (brownfield fix-forward)        ◄── D-03
    │   └─ logger.warning("Seeded schema_meta for pre-versioning DB...")
    └─ Check schema_meta.duckdb_version_at_create vs duckdb.__version__
        └─ Mismatch (MAJOR.MINOR)? → raise DatabaseVersionError ◄── D-01/D-02
           (FastAPI startup halts; message goes to stderr)
```

### Recommended Project Structure (additions only)

```
Genown/
├── app/
│   ├── core/
│   │   ├── database.py        # + get_variant, + schema_meta CREATE/seed/check, + offset kwarg + tiebreaker
│   │   ├── vcf_parser.py      # process_vcf_file rewrite (long-lived conn, BEGIN/COMMIT/ROLLBACK, delete-at-top)
│   │   ├── config.py          # + MAX_UPLOAD_BYTES, + _env_int helper
│   │   └── upload.py          # NEW — copy_with_size_cap(src, dest, max_bytes, chunk=1MiB) → raises SizeCapExceeded
│   ├── api/
│   │   └── routes.py          # upload_vcf: size-cap pre-check + copy_with_size_cap; /explain: get_variant; /variants: offset
│   └── data/                  # unchanged
└── main.py                    # lifespan: ensure initialize_database() may raise; propagate exception for refuse-to-start
```

### Pattern 1: DuckDB Long-Lived Transaction Pattern (D-04, D-05)

**What:** Open one DuckDB connection at `process_vcf_file` entry. Drive the whole ingest inside one `BEGIN TRANSACTION` … `COMMIT` block. On any exception, `ROLLBACK` and re-raise after `update_upload_status(..., "failed", ...)`. Close connection in `finally`.

**When to use:** Any ingest path where "partial data on failure" is worse than "no data on failure." For HelixArchive this is table-stakes per REQ INGEST-04.

**Empirically verified** against `duckdb 1.5.2` in the project's `.venv`:

```
# verified 2026-04-23 via: .venv/bin/python -c "..."
duckdb version: 1.5.2
  con.begin()      is a method   [VERIFIED]
  con.commit()     is a method   [VERIFIED]
  con.rollback()   is a method   [VERIFIED]
  con.execute()    is a method   [VERIFIED]
  con.executemany() is a method  [VERIFIED]
  con.close()      is a method   [VERIFIED]
  con.cursor()     is a method   [VERIFIED]

# Autocommit is ON by default:
con.execute("ROLLBACK")   without prior BEGIN
  → TransactionException: TransactionContext Error: cannot rollback - no transaction is active
  [VERIFIED]

# BEGIN + INSERT(s) + ROLLBACK leaves table empty:
con.execute("BEGIN TRANSACTION")
con.execute("INSERT INTO t VALUES (2)")
con.execute("INSERT INTO t VALUES (3)")
con.execute("ROLLBACK")
SELECT COUNT(*) FROM t → (1,)   # only the pre-BEGIN row survives [VERIFIED]

# executemany() works INSIDE a transaction — all rows commit atomically:
con.execute("BEGIN TRANSACTION")
con.executemany("INSERT INTO t VALUES (?)", [[10],[20],[30]])
con.execute("COMMIT")
SELECT COUNT(*) FROM t → 4   # pre-BEGIN row + 3 new [VERIFIED]
```

**Example (production shape — replaces existing `process_vcf_file`):**

```python
# app/core/vcf_parser.py — REWRITE
import logging
import uuid
from pathlib import Path
from typing import Any, Iterator

import duckdb

from app.core.annotators import BaseAnnotator, DefaultAnnotator
from app.core.config import DB_PATH, DATA_DIR, ensure_local_storage
from app.core.database import update_upload_status

logger = logging.getLogger(__name__)


class VCFParseError(RuntimeError):
    pass


INSERT_VARIANTS_SQL = """
INSERT INTO variants (
    variant_id, upload_id, chrom, pos, record_id, ref, alt, qual, filter,
    gene, impact, is_high_impact, info_json
)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?::JSON)
"""


def process_vcf_file(
    upload_id: str,
    file_path: Path,
    annotator: BaseAnnotator | None = None,
    batch_size: int = 1000,
) -> None:
    annotator = annotator or DefaultAnnotator()
    processed = 0
    high_impact = 0
    batch: list[list[Any]] = []

    # Status update uses its OWN short-lived connection (D-06).
    update_upload_status(upload_id, "processing")

    ensure_local_storage()
    con = duckdb.connect(str(DB_PATH))
    in_txn = False
    try:
        con.execute("BEGIN TRANSACTION")
        in_txn = True

        # D-05: idempotency DELETE is the FIRST statement after BEGIN.
        con.execute("DELETE FROM variants WHERE upload_id = ?", [upload_id])

        for record in iter_vcf_records(file_path):
            annotation = annotator.annotate(record)
            for alt in record["alts"]:
                row = {
                    **record, **annotation,
                    "variant_id": str(uuid.uuid4()),
                    "upload_id": upload_id,
                    "alt": alt,
                }
                row.pop("alts", None)
                batch.append(_row_to_params(row))
                processed += 1
                if row["is_high_impact"]:
                    high_impact += 1

                if len(batch) >= batch_size:
                    con.executemany(INSERT_VARIANTS_SQL, batch)
                    batch.clear()
                    # D-06: status update is a SEPARATE short-lived connection.
                    update_upload_status(
                        upload_id, "processing",
                        processed_variants=processed,
                        high_impact_variants=high_impact,
                    )

        if batch:
            con.executemany(INSERT_VARIANTS_SQL, batch)

        con.execute("COMMIT")
        in_txn = False

        update_upload_status(
            upload_id, "completed",
            processed_variants=processed,
            total_variants=processed,
            high_impact_variants=high_impact,
        )

    except Exception as exc:
        if in_txn:
            try:
                con.execute("ROLLBACK")
            except Exception:
                # Path hygiene: never log absolute paths (CLAUDE.md).
                rel = _safe_relative(file_path)
                logger.exception("ROLLBACK failed for upload=%s file=%s", upload_id, rel)

        update_upload_status(
            upload_id, "failed",
            processed_variants=processed,
            high_impact_variants=high_impact,
            error_message=str(exc),
            next_steps=(
                "Confirm the file is a valid VCF/VCF.GZ with a #CHROM header, "
                "then try uploading it again. All partial rows were rolled back; "
                "no cleanup needed on your side."
            ),
        )
        raise
    finally:
        con.close()


def _row_to_params(row: dict[str, Any]) -> list[Any]:
    import json
    return [
        row["variant_id"], row["upload_id"], row["chrom"], row["pos"],
        row.get("record_id"), row["ref"], row["alt"], row.get("qual"),
        ",".join(row.get("filter") or []),
        row.get("gene"), row.get("impact"), row["is_high_impact"],
        json.dumps(row.get("info", {}), sort_keys=True),
    ]


def _safe_relative(p: Path) -> str:
    try:
        return str(p.relative_to(DATA_DIR))
    except ValueError:
        return p.name
```

**Key invariants this pattern guarantees:**

1. **Atomic replace-on-success (INGEST-05):** DELETE + INSERTs commit together or neither does. Re-ingesting the same `upload_id` never produces duplicates.
2. **Zero-rows-on-failure (INGEST-04):** ROLLBACK discards everything since BEGIN. The `uploads` row shows `failed` (written out-of-transaction on a different connection per D-06).
3. **Status update visible during long ingest:** D-06's separate connection is critical — DuckDB is single-writer per file but transactions isolate their own writes. Without D-06, polling `/api/uploads` during ingest would show stale `queued` status until COMMIT.
4. **`in_txn` flag prevents stray ROLLBACK calls:** attempting `ROLLBACK` when no transaction is active raises `TransactionException` `[VERIFIED]` — the `in_txn` boolean guards against this after a successful COMMIT-then-post-processing exception.
5. **`finally` closes the connection:** DuckDB Python connections must be closed; leaving them open holds the WAL lock.

### Pattern 2: `get_variant` Against Existing Schema (D-07, D-08)

**What:** Single parameterised SELECT against the `variants.variant_id` PRIMARY KEY. Return `dict[str, Any] | None`. The route translates `None` to HTTP 404.

**Existing schema** (`app/core/database.py:46-62` `[VERIFIED]`): `variant_id VARCHAR PRIMARY KEY` — the PRIMARY KEY means DuckDB backs it with an index (unique + not null). This is O(log n), not a scan.

**Return shape:** matches `query_variants` one-for-one so `/explain` can continue to call `explain_variant(row)` unchanged. Per CONTEXT.md §specifics, `info_json` stays a raw JSON string (not parsed to dict).

**Example:**

```python
# app/core/database.py — ADDITION
def get_variant(variant_id: str) -> dict[str, Any] | None:
    with get_connection() as con:
        result = con.execute(
            """
            SELECT variant_id, upload_id, chrom, pos, record_id, ref, alt, qual, filter,
                   gene, impact, is_high_impact, info_json
            FROM variants
            WHERE variant_id = ?
            LIMIT 1
            """,
            [variant_id],
        )
        rows = rows_to_dicts(result)
        return rows[0] if rows else None
```

**Route refactor** (`app/api/routes.py:85-96` → replaces the O(500) scan):

```python
@router.post("/variants/{variant_id}/explain")
def explain(variant_id: str) -> dict[str, Any]:
    row = get_variant(variant_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Variant not found.")

    try:
        explanation = explain_variant(row)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {"explanation": explanation, "disclaimer": RESEARCH_DISCLAIMER}
```

Import updates: add `get_variant` to the `app.core.database` import in `routes.py`; remove `query_variants` from the import IF no other route uses it (it's still used by `/variants`, so keep it).

### Pattern 3: Deterministic Ordering + `offset` Wiring (D-09, D-10)

**What:** Append `variant_id ASC` as the final tiebreaker to the existing `ORDER BY`. Add a new `offset: int = 0` kwarg to `query_variants`. Validate `offset >= 0` at the route; HTTP 400 otherwise.

**Why `variant_id ASC` makes ordering deterministic:** The existing `ORDER BY is_high_impact DESC, qual DESC NULLS LAST, chrom, pos` has no unique key in the sort columns. Two rows with identical `(is_high_impact, qual, chrom, pos)` — possible on duplicate variants or multi-sample splits sharing a coordinate — are sorted arbitrarily by DuckDB's executor. Appending `variant_id ASC` (on a PRIMARY KEY column, which is unique + not null) makes the ordering a **total order** — the guaranteed last tiebreaker since `variant_id` is unique per row. `[CITED: duckdb.org/docs/stable/sql/statements/transactions — standard ORDER BY semantics]`

**Gotcha:** `ORDER BY` on a PRIMARY KEY column still requires DuckDB to read all rows matching `WHERE` before sorting — the index does NOT eliminate the sort step here, since the primary sort keys are on non-indexed columns. The tiebreaker adds no measurable cost; the sort already happens.

**Example — DAL signature:**

```python
# app/core/database.py — EDIT query_variants
def query_variants(
    upload_id: str | None = None,
    *,
    high_impact_only: bool = False,
    limit: int = 100,
    offset: int = 0,              # NEW — D-10
) -> list[dict[str, Any]]:
    filters: list[str] = []
    params: list[Any] = []
    if upload_id:
        filters.append("upload_id = ?")
        params.append(upload_id)
    if high_impact_only:
        filters.append("is_high_impact = true")
    where = f"WHERE {' AND '.join(filters)}" if filters else ""
    params.append(limit)
    params.append(offset)

    with get_connection() as con:
        result = con.execute(
            f"""
            SELECT variant_id, upload_id, chrom, pos, record_id, ref, alt, qual, filter,
                   gene, impact, is_high_impact, info_json
            FROM variants
            {where}
            ORDER BY is_high_impact DESC, qual DESC NULLS LAST, chrom, pos, variant_id ASC
            LIMIT ? OFFSET ?
            """,
            params,
        )
        return rows_to_dicts(result)
```

**Route update:**

```python
@router.get("/variants")
def variants(
    upload_id: str | None = None,
    high_impact_only: bool = False,
    limit: int = 100,
    offset: int = 0,                        # NEW
) -> dict[str, Any]:
    if offset < 0:
        raise HTTPException(status_code=400, detail="offset must be >= 0.")
    return {
        "variants": query_variants(
            upload_id,
            high_impact_only=high_impact_only,
            limit=min(max(limit, 1), 500),
            offset=offset,
        )
    }
```

### Pattern 4: Upload Size Cap — Header + Stream-Tally (D-11, D-12, D-13)

**What:** Two-phase enforcement: (1) if `file.size` is a non-None int and > cap, fast-fail with 413 before opening the destination. (2) Otherwise, stream with a running byte counter; on overflow, abort, `unlink` the partial file, and raise 413.

**`UploadFile.size` behavior `[VERIFIED]`:** Direct construction with no args: `size is None`. With `size=5`: `size == 5`. Per Starlette (and inherited by FastAPI), the multipart parser populates `.size` from the parsed-body byte count for well-behaved multipart requests. For chunked-transfer requests or uploads where the size can't be known until fully read, `.size` is `None`. `[CITED: starlette.dev/requests/ — "calculated from request's contents, making it better choice than Content-Length header"]`

**Example — bounded-copy helper:**

```python
# app/core/upload.py — NEW FILE
import logging
from pathlib import Path
from typing import BinaryIO

logger = logging.getLogger(__name__)


class UploadSizeCapExceeded(Exception):
    pass


def copy_with_size_cap(
    src: BinaryIO,
    dest: Path,
    max_bytes: int,
    chunk_size: int = 1024 * 1024,   # 1 MiB (CONTEXT.md Claude's Discretion)
) -> int:
    """
    Stream `src` to `dest`, aborting if running total exceeds `max_bytes`.
    On abort, `dest` is deleted and `UploadSizeCapExceeded` is raised.
    Returns the total bytes written on success.
    """
    written = 0
    try:
        with dest.open("wb") as handle:
            while True:
                chunk = src.read(chunk_size)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    # Abort: truncate close, then unlink partial artifact.
                    handle.close()
                    dest.unlink(missing_ok=True)
                    raise UploadSizeCapExceeded(written)
                handle.write(chunk)
        return written
    except UploadSizeCapExceeded:
        raise
    except Exception:
        # Any other error: unlink the partial file too.
        dest.unlink(missing_ok=True)
        raise
```

**Config addition:**

```python
# app/core/config.py — ADDITION
import os
from pathlib import Path

# ... existing ...

def _env_int(name: str, default: int) -> int:
    """Read an int env var; fail-fast on non-numeric (no silent fallback)."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(
            f"Environment variable {name}={raw!r} is not a valid integer."
        ) from exc


MAX_UPLOAD_BYTES: int = _env_int(
    "HELIXARCHIVE_MAX_UPLOAD_BYTES",
    2 * 1024 * 1024 * 1024,   # 2 GiB
)
```

**Rationale for fail-fast on bad env var:** a silently-swallowed bad value (e.g. `HELIXARCHIVE_MAX_UPLOAD_BYTES=abc`) would give a user a cap of `default` when they thought they set something else. Stdlib `int()` + explicit `ValueError` → `RuntimeError` is 4 lines and debuggable.

**Route update — upload handler:**

```python
# app/api/routes.py — EDIT upload_vcf
from app.core.config import MAX_UPLOAD_BYTES  # new import
from app.core.upload import copy_with_size_cap, UploadSizeCapExceeded  # new imports

_SIZE_CAP_MESSAGE = (
    "Upload exceeds 2 GB limit. Try compressing with `gzip your.vcf` "
    "to produce a `.vcf.gz` — gzip typically shrinks VCFs 3–5x."
)


@router.post("/uploads")
def upload_vcf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
) -> dict[str, Any]:
    ensure_local_storage()
    if not file.filename:
        raise HTTPException(status_code=400, detail="A VCF filename is required.")
    if not (file.filename.endswith(".vcf") or file.filename.endswith(".vcf.gz")):
        raise HTTPException(status_code=400, detail="Upload a .vcf or .vcf.gz file.")

    # D-11(1): fast-fail on declared size.
    if file.size is not None and file.size > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=_SIZE_CAP_MESSAGE)

    upload_id = str(uuid.uuid4())
    safe_name = Path(file.filename).name
    destination = UPLOAD_DIR / f"{upload_id}_{safe_name}"

    # D-11(2): stream with tally; abort + unlink on overflow.
    try:
        copy_with_size_cap(file.file, destination, MAX_UPLOAD_BYTES)
    except UploadSizeCapExceeded:
        raise HTTPException(status_code=413, detail=_SIZE_CAP_MESSAGE)

    create_upload(upload_id, safe_name)
    background_tasks.add_task(process_vcf_file, upload_id, destination)
    return {"upload_id": upload_id, "filename": safe_name, "status": "queued"}
```

**Note on `file.size` edge cases:**

- `UploadFile.size` is set by `python-multipart` during body parsing. For a single-part multipart upload with a `Content-Length` header, it's the size of the decoded part body — typically correct `[VERIFIED: starlette UploadFile signature]`.
- For chunked-transfer encoding or large spool-to-disk scenarios, `size` may remain `None`.
- We do NOT rely on `Content-Length` directly (Starlette docs explicitly say `.size` is a better choice `[CITED: starlette.dev/requests/]`).
- The stream-tally is authoritative; the header check is just a fast-fail optimization that avoids writing any disk bytes when the client has been honest about size.

### Pattern 5: `schema_meta` Table + Refuse-to-Start (D-01 through D-03, D-14 through D-16)

**What:** `initialize_database()` grows to (a) create `schema_meta` if missing, (b) if no row exists, seed exactly one row with `(1, duckdb.__version__, now())` and emit a `logger.warning`, (c) read the one row and compare its `duckdb_version_at_create` MAJOR.MINOR against `duckdb.__version__` MAJOR.MINOR, (d) if mismatched, raise a `RuntimeError` with the refuse-to-start message.

**`schema_meta` table creation** (D-14):

```sql
CREATE TABLE IF NOT EXISTS schema_meta (
    schema_version INT NOT NULL,
    duckdb_version_at_create TEXT NOT NULL,
    applied_at TIMESTAMP NOT NULL DEFAULT now()
)
```

Note: no PRIMARY KEY; the invariant "exactly one row" is enforced by the read-then-insert logic, not by a column constraint. This matches CONTEXT.md D-14 verbatim.

**Version-compare helper (D-02):**

```python
# app/core/database.py — NEW HELPER
def _major_minor(version: str) -> tuple[int, int]:
    """
    Extract (MAJOR, MINOR) from a semver-ish string like '1.5.2' or '1.4.4'.
    Tolerates trailing pre-release/build metadata ('1.5.2-rc1', '1.5.2+abc').
    Raises ValueError on malformed input.
    """
    # Strip any '-suffix' or '+suffix' per semver 2.0.0
    core = version.split("-", 1)[0].split("+", 1)[0]
    parts = core.split(".")
    if len(parts) < 2:
        raise ValueError(f"Cannot parse MAJOR.MINOR from version: {version!r}")
    return int(parts[0]), int(parts[1])
```

`[VERIFIED: .venv python -c "import duckdb; print(duckdb.__version__)" → '1.5.2']` — the actual installed string is a plain three-part semver. Our pin `duckdb>=1.4,<2` bounds us to a range where no pre-release suffixes appear in stable releases, but the helper tolerates them defensively.

**`initialize_database()` rewrite:**

```python
# app/core/database.py — REWRITE initialize_database
import logging
import duckdb

logger = logging.getLogger(__name__)


class DatabaseVersionError(RuntimeError):
    """Raised when the on-disk DuckDB file was created by an incompatible library version."""


def initialize_database() -> None:
    ensure_local_storage()
    running_version = duckdb.__version__
    with get_connection() as con:
        # Create data tables.
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS uploads (
                upload_id VARCHAR PRIMARY KEY,
                filename VARCHAR NOT NULL,
                status VARCHAR NOT NULL,
                total_variants BIGINT DEFAULT 0,
                processed_variants BIGINT DEFAULT 0,
                high_impact_variants BIGINT DEFAULT 0,
                error_message VARCHAR,
                next_steps VARCHAR,
                created_at TIMESTAMP DEFAULT now(),
                completed_at TIMESTAMP
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS variants (
                variant_id VARCHAR PRIMARY KEY,
                upload_id VARCHAR NOT NULL,
                chrom VARCHAR NOT NULL,
                pos BIGINT NOT NULL,
                record_id VARCHAR,
                ref VARCHAR NOT NULL,
                alt VARCHAR NOT NULL,
                qual DOUBLE,
                filter VARCHAR,
                gene VARCHAR,
                impact VARCHAR,
                is_high_impact BOOLEAN NOT NULL,
                info_json JSON,
                created_at TIMESTAMP DEFAULT now()
            )
            """
        )
        con.execute(
            """
            CREATE INDEX IF NOT EXISTS variants_upload_idx
            ON variants(upload_id)
            """
        )

        # D-14: schema_meta table.
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_meta (
                schema_version INT NOT NULL,
                duckdb_version_at_create TEXT NOT NULL,
                applied_at TIMESTAMP NOT NULL DEFAULT now()
            )
            """
        )

        # Read the (expected) single row.
        rows = con.execute(
            "SELECT schema_version, duckdb_version_at_create FROM schema_meta LIMIT 1"
        ).fetchall()

        if not rows:
            # D-03: brownfield fix-forward seed.
            con.execute(
                "INSERT INTO schema_meta (schema_version, duckdb_version_at_create) "
                "VALUES (?, ?)",
                [1, running_version],
            )
            logger.warning(
                "Seeded schema_meta for pre-versioning database. "
                "Future mismatches will refuse to start per PLAT-01."
            )
            return  # Freshly seeded; by construction it matches.

        # D-01 / D-02: compare MAJOR.MINOR.
        stored_version = rows[0][1]
        try:
            if _major_minor(stored_version) != _major_minor(running_version):
                raise DatabaseVersionError(_refuse_to_start_message(stored_version, running_version))
        except ValueError as exc:
            # Malformed stored version; treat as refuse-to-start.
            raise DatabaseVersionError(
                f"Refusing to start: schema_meta.duckdb_version_at_create={stored_version!r} "
                f"is not a parsable version string. Move app/data/helixarchive.duckdb aside "
                f"or export first, then restart."
            ) from exc


def _refuse_to_start_message(stored: str, running: str) -> str:
    # Per CONTEXT.md §specifics: include exact path + concrete shell command.
    return (
        f"Refusing to start: `app/data/helixarchive.duckdb` was created with DuckDB "
        f"v{stored}; this process uses v{running}. File formats may not be compatible.\n"
        f"\n"
        f"To fix, either:\n"
        f"  1. Move the file aside (data will be recreated empty on next start):\n"
        f"     mv app/data/helixarchive.duckdb app/data/helixarchive.duckdb.bak-$(date -u +%Y%m%dT%H%M%SZ)\n"
        f"  2. Or export first with the matching DuckDB version, then upgrade:\n"
        f"     see https://duckdb.org/docs/current/sql/statements/export\n"
        f"\n"
        f"Then restart `python main.py`."
    )
```

**Lifespan wiring** (`main.py`):

```python
# main.py — EDIT lifespan
import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.database import initialize_database, DatabaseVersionError

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        initialize_database()
    except DatabaseVersionError as exc:
        # D-01: refuse to start. Print user-facing message directly to stderr
        # so the terminal shows the instruction without a noisy traceback.
        print(str(exc), file=sys.stderr)
        raise  # Propagates out of lifespan → FastAPI startup halts.
    yield
```

**Why `raise` after the `print`:** FastAPI's lifespan treats any exception raised before `yield` as a startup failure; uvicorn logs `ERROR: Application startup failed. Exiting.` and exits with a non-zero code. `[VERIFIED: empirical TestClient test 2026-04-23 — exceptions raised in lifespan before yield propagate out of startup]`. Printing the message to stderr first gives the user the copy-pasteable message *above* uvicorn's error line. Without the explicit `print`, the message is still visible in the exception traceback, but buried.

**Test fixture shape for D-16 (Phase 5 hand-off):**

```python
# tests/test_database.py — planned Phase 5 fixture
import pytest
import duckdb
from pathlib import Path


def test_initialize_database_refuses_on_version_mismatch(tmp_path, monkeypatch):
    """D-16: a schema_meta row with a fake-future duckdb version must refuse startup."""
    from app.core import config, database

    fake_db = tmp_path / "helixarchive.duckdb"
    monkeypatch.setattr(config, "DB_PATH", fake_db)
    monkeypatch.setattr(database, "DB_PATH", fake_db)

    # Pre-seed a DB with a future duckdb version string.
    con = duckdb.connect(str(fake_db))
    con.execute(
        "CREATE TABLE schema_meta ("
        " schema_version INT NOT NULL,"
        " duckdb_version_at_create TEXT NOT NULL,"
        " applied_at TIMESTAMP NOT NULL DEFAULT now())"
    )
    con.execute(
        "INSERT INTO schema_meta (schema_version, duckdb_version_at_create) "
        "VALUES (?, ?)",
        [1, "99.0.0-fake-future"],
    )
    con.close()

    with pytest.raises(database.DatabaseVersionError, match="Refusing to start"):
        database.initialize_database()
```

Phase 1 writes the production path; Phase 5 writes the test above. Phase 1 MAY optionally include a smoke test (same file, same shape) if CLAUDE-driven planning warrants it, but Phase 5 owns the full assertion.

### Anti-Patterns to Avoid

- **Per-batch short-lived connections inside `process_vcf_file`.** This is the status quo in `insert_variants` (`app/core/database.py:144-154`); each batch opens a new connection and commits. A parse failure at batch 500 leaves 499×1000 rows visible. Replaced by the long-lived-connection pattern above.
- **`DELETE` inside the `except` path instead of at top of txn.** If the process is killed between `raise` and the DELETE, partial rows persist. DELETE-at-top-of-txn + ROLLBACK-on-except is atomic both ways.
- **`con.execute("ROLLBACK")` when not in a transaction.** Raises `TransactionException: cannot rollback - no transaction is active` `[VERIFIED]`. Guard with an `in_txn` flag.
- **Reading `file.size` and streaming unbounded if it's `None`.** The current route does `shutil.copyfileobj(file.file, handle)` which loops until EOF — a chunked-transfer client can write terabytes. The bounded-copy helper is the required fallback.
- **`os.environ.get("HELIXARCHIVE_MAX_UPLOAD_BYTES", default)` without `int(...)` coercion.** Returns a string; `> MAX_UPLOAD_BYTES` comparison then compares `str > int` which raises `TypeError` in Python 3. Explicit coercion with fail-fast is 4 lines.
- **`ORDER BY` without a unique tiebreaker.** Two rows with identical `(is_high_impact, qual, chrom, pos)` swap freely between runs. Deterministic pagination requires a total order → append `variant_id ASC`.
- **Reaching into `app/core/ai.py` from `database.py`.** CLAUDE.md hard invariant. Phase 1 doesn't go near `ai.py`, but the planner should not be tempted to "improve `get_variant`" by having it pre-format for the LLM.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Transaction management for DuckDB ingest | Custom WAL / journal-file scheme | `con.execute("BEGIN TRANSACTION") / COMMIT / ROLLBACK` | DuckDB's MVCC guarantees atomicity `[CITED: duckdb.org/2024/09/25/changing-data-with-confidence-and-acid]` — all-or-nothing for bulk inserts; optimistic-write path avoids a giant memory buffer even on multi-GB transactions. |
| Multipart body parsing for upload size | Custom HTTP body reader | `python-multipart` (already installed) feeding FastAPI `UploadFile` | Already in `requirements.txt`; `UploadFile.size` is `int \| None` `[VERIFIED]`; the stream-tally is a 30-line helper on top. |
| Semver parsing for version compare | `packaging.version.Version(...)` | Hand-rolled 6-line `_major_minor()` split | `packaging` is not in `requirements.txt`; pin range `duckdb>=1.4,<2` only produces plain semver strings; adding a dep for 6 lines violates the "keep install surface identical" rule in STACK.md. |
| Env-var loading | `python-dotenv`, `pydantic-settings` | `os.environ.get` + `int(...)` + explicit `ValueError` | CONVENTIONS.md §Configuration locks in stdlib; `pydantic-settings` is explicitly a Phase-6-or-later candidate. |
| Connection pool for DuckDB | Custom pool / lock-per-handle | Short-lived connection per DAL call (existing `get_connection()` CM) + one long-lived for ingest | DuckDB is single-writer per file; for the single-user case, the per-call pattern already works. Phase 1's one exception (ingest) is explicit and scoped. |
| Path sanitization for logs | String replace hackery | `Path.relative_to(DATA_DIR)` with try/except `ValueError` | CLAUDE.md hard rule + PITFALLS.md §Pitfall 10. |

**Key insight:** Phase 1 is a refactor of an already-correct scaffold. The DuckDB, FastAPI, and stdlib primitives it leans on are all battle-tested; the phase's value comes from assembling them correctly, not from inventing new abstractions.

## Runtime State Inventory

Phase 1 is **not** a rename/refactor/migration phase — it is a greenfield extension within an existing brownfield structure. The `schema_meta` table is a **new** table, not a migration of existing data. No runtime state inventory is required beyond the following one verification:

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | `app/data/helixarchive.duckdb` (~2.3 MB, contains `uploads` + `variants` rows from previous sample.vcf runs per STRUCTURE.md). No `schema_meta` table exists yet. | D-03 brownfield seed — `initialize_database()` creates `schema_meta`, inserts `(1, duckdb.__version__, now())`, logs one warning. No manual data migration needed. |
| Live service config | None — FastAPI routes are code-only; no external service registrations. | None. |
| OS-registered state | None — `python main.py` is the only entry; no launchd/systemd/Task Scheduler entries. | None. |
| Secrets / env vars | `HELIXARCHIVE_OLLAMA_MODEL` (existing); **NEW:** `HELIXARCHIVE_MAX_UPLOAD_BYTES` (optional, default 2 GiB). Neither is a secret. | Document new env var in README (Phase 6 run-book verification is where this lands authoritatively; Phase 1 just defines it in `config.py`). |
| Build artifacts / installed packages | `.venv` (Python 3.14.3) — `duckdb==1.5.2`, `fastapi==0.115.x`, etc. per `requirements.txt`. No stale artifacts. | None. |

**The canonical question:** *After Phase 1's code changes land and `python main.py` runs once against an existing `helixarchive.duckdb`, what runtime systems still have stale state?*

**Answer:** None. The brownfield seed is idempotent (it no-ops on second start because the row exists), and `CREATE TABLE IF NOT EXISTS schema_meta` is a no-op on the second start too. The first start against a legacy DB logs exactly one `warning` line; subsequent starts are silent on the version check (they just read the row and compare).

## Common Pitfalls

### Pitfall 1: `con.execute("ROLLBACK")` after `COMMIT` succeeded

**What goes wrong:** Post-COMMIT exception triggers the `except` block → `con.execute("ROLLBACK")` → raises `TransactionException: cannot rollback - no transaction is active` `[VERIFIED]`. Two exceptions chained: the original + the misfired ROLLBACK.

**Why it happens:** COMMIT ends the transaction; subsequent work (like `update_upload_status` inside the same try) is outside any txn. An exception there falls into `except`, which assumes "we were in a txn because we BEGAN one."

**How to avoid:** `in_txn: bool = False` flag, set True after BEGIN, False after successful COMMIT. Guard the except-path ROLLBACK with `if in_txn:`.

**Warning signs:** Stack traces showing `TransactionException` chained onto the original `VCFParseError`.

### Pitfall 2: `shutil.copyfileobj` silently copies terabytes

**What goes wrong:** Current code uses `shutil.copyfileobj(file.file, handle)` which loops until EOF. For a chunked-transfer request, there is no EOF from `Content-Length` — the loop runs as long as the client writes. Disk fills; no 413.

**Why it happens:** `shutil.copyfileobj` is designed for arbitrary file-like objects and has no size limit. It's correct for internal copies, wrong for network-driven writes.

**How to avoid:** Bounded-copy helper with running tally + early abort (Pattern 4 above).

**Warning signs:** `app/data/uploads/` disk usage growing during a single upload, beyond the stated 2 GB cap; `free -h` dropping while the request is still in flight.

### Pitfall 3: Partial upload file left behind on 413

**What goes wrong:** Bounded-copy writes 1.5 GB before the 2 GB cap is crossed → raises → if the `unlink(missing_ok=True)` is not in the abort path, a 1.5 GB orphan sits in `app/data/uploads/`.

**Why it happens:** Exception between `open("wb")` and `close()` — without explicit cleanup, the destination file exists with partial bytes.

**How to avoid:** Pattern 4's helper has `dest.unlink(missing_ok=True)` before `raise UploadSizeCapExceeded`. Also in a generic `except Exception:` branch to catch IO errors mid-write.

**Warning signs:** `ls -la app/data/uploads/` showing multi-GB files for uploads that returned 413 in the API response.

### Pitfall 4: Absolute paths leak in error logs / `next_steps`

**What goes wrong:** `logger.exception(f"ROLLBACK failed for {file_path}")` writes `/Users/monty/.../app/data/uploads/abc_genome.vcf` to logs → PII in a support ticket screenshot per PITFALLS.md §Pitfall 10.

**Why it happens:** Default `str(Path)` is the absolute path.

**How to avoid:** `_safe_relative(file_path)` helper that falls back to `.name` on `ValueError`. Apply everywhere a `Path` is interpolated into a log / error message (CLAUDE.md hard rule).

**Warning signs:** `grep -r "/Users/" logs/` returning any hits.

### Pitfall 5: `schema_meta` accidentally grows past one row

**What goes wrong:** If some future (out-of-scope) migration code does `INSERT INTO schema_meta VALUES (2, ...)` without first deleting the old row, the `LIMIT 1` read might pick either. Non-deterministic behavior on startup.

**Why it happens:** D-14 explicitly says "exactly one row at all times" but the table has no constraint enforcing this.

**How to avoid:** Any future schema-bump code (out-of-scope for Phase 1) must `DELETE FROM schema_meta` before inserting the new row, OR use `UPDATE schema_meta SET ...`. Phase 1 only does INSERT-if-empty, so this is latent risk for a later phase.

**Warning signs:** `SELECT COUNT(*) FROM schema_meta` returning > 1.

### Pitfall 6: Version-compare false-positive on stripped pre-release

**What goes wrong:** `_major_minor("1.5.2-rc1")` returns `(1, 5)`; compared against running `"1.5.2"` → `(1, 5)` → match. If a user reports "my pre-release DB broke on the stable upgrade", the check said OK but the file may not be compatible.

**Why it happens:** D-02 locks MAJOR.MINOR compare explicitly, and our pin `duckdb>=1.4,<2` does not include pre-releases by default (pip excludes them unless `--pre` is passed), so this is theoretical. Documented for completeness.

**How to avoid:** If a future user runs `pip install duckdb --pre`, they accept the risk. Within the pin range, pre-releases don't appear. No code change needed; note in `Recommendation: production users stick with stable duckdb releases.`

**Warning signs:** A `duckdb.__version__` with `-rc`, `-alpha`, `-beta`, or `+build` suffix — worth surfacing in Diagnostics (Phase 6 concern).

## Code Examples

### Verified: DuckDB Python transaction round-trip (empirical, from this research session)

```python
# Source: .venv/bin/python empirical run 2026-04-23
import duckdb
con = duckdb.connect(":memory:")
con.execute("CREATE TABLE t (x INT)")

# BEGIN + INSERT + ROLLBACK → zero rows
con.execute("BEGIN TRANSACTION")
con.execute("INSERT INTO t VALUES (1)")
con.execute("INSERT INTO t VALUES (2)")
con.execute("ROLLBACK")
assert con.execute("SELECT COUNT(*) FROM t").fetchone() == (0,)

# BEGIN + executemany + COMMIT → all rows present
con.execute("BEGIN TRANSACTION")
con.executemany("INSERT INTO t VALUES (?)", [[10], [20], [30]])
con.execute("COMMIT")
assert con.execute("SELECT COUNT(*) FROM t").fetchone() == (3,)

con.close()
```

### Verified: Lifespan exception halts startup

```python
# Source: .venv/bin/python empirical run 2026-04-23
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.testclient import TestClient

class DatabaseVersionError(RuntimeError):
    pass

@asynccontextmanager
async def lifespan(app):
    raise DatabaseVersionError("refuse to start test message")
    yield

app = FastAPI(lifespan=lifespan)

# TestClient enters the lifespan, which raises. The exception propagates OUT
# of the `with TestClient(app) as client:` context.
try:
    with TestClient(app) as client:
        client.get("/")
except DatabaseVersionError as e:
    print("startup propagated DatabaseVersionError:", e)
# → prints: startup propagated DatabaseVersionError: refuse to start test message
```

### Verified: `UploadFile.size` type and defaults

```python
# Source: .venv/bin/python empirical run 2026-04-23
from starlette.datastructures import UploadFile
import io

uf1 = UploadFile(file=io.BytesIO(b"hello"))
assert uf1.size is None  # default

uf2 = UploadFile(file=io.BytesIO(b"hello"), size=5)
assert uf2.size == 5
# Type: `int | None` per the UploadFile __init__ signature
# [VERIFIED: encode/starlette datastructures.py]
```

### Cited: DuckDB ROLLBACK semantics

```python
# Source: https://duckdb.org/docs/stable/sql/statements/transactions
# "if you are not in an active transaction, the COMMIT statement will fail.
#  The same applies to ROLLBACK and ABORT."
# Empirically confirmed:
con.execute("ROLLBACK")
# → TransactionException: TransactionContext Error: cannot rollback - no transaction is active
# [VERIFIED]
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Short-lived connection per INSERT batch | Long-lived connection + one BEGIN/COMMIT per ingest file | Phase 1 (D-04) | Fixes CONCERNS.md H2 (partial-ingest rows never rolled back) |
| `[row for row in query_variants(limit=500) if row["variant_id"] == variant_id]` | `get_variant(variant_id)` via indexed PK lookup | Phase 1 (D-07/D-08) | Fixes CONCERNS.md H1 (O(500) scan silently returns 404 past rank 500) |
| `shutil.copyfileobj(file.file, handle)` with no size limit | `copy_with_size_cap(file.file, dest, MAX_UPLOAD_BYTES)` + header pre-check | Phase 1 (D-11) | Fixes CONCERNS.md H3 (unbounded uploads can fill disk) |
| `ORDER BY is_high_impact DESC, qual DESC NULLS LAST, chrom, pos` (non-total order) | `... , variant_id ASC` tiebreaker | Phase 1 (D-09) | Makes pagination deterministic (REQ QUERY-01) |
| `CREATE TABLE IF NOT EXISTS` with no schema-version tracking | `schema_meta` + MAJOR.MINOR check on startup | Phase 1 (D-14/D-01) | Fixes CONCERNS.md M1 + Pitfall 6 (DuckDB file-format mismatch on upgrade) |
| `limit` only on `query_variants`; `offset` absent | `offset: int = 0` added; server-validated `>= 0` | Phase 1 (D-10) | Enables stable pagination + Phase 4 density-click-filter handoff |

**Deprecated / outdated:**

- **`insert_variants()` as a public helper** — Phase 1 keeps it for backward compatibility / tests, but `process_vcf_file` no longer calls it (inline `executemany` on the long-lived conn). Consider marking with a `# Deprecated: use the long-lived-conn pattern in process_vcf_file` comment; removal is Phase 5 cleanup.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Stream-tally + header-check covers all multipart request types FastAPI will encounter in production | Pattern 4 | **LOW** — if a client bypasses both (e.g., raw Content-Length=0 chunked), the stream-tally still runs and terminates at the cap. Defense-in-depth is intentional. |
| A2 | The `_major_minor()` helper is sufficient for the `duckdb>=1.4,<2` pin range | Pattern 5 / Pitfall 6 | **LOW** — within that range, DuckDB uses `MAJOR.MINOR.PATCH` semver exclusively. A user installing `--pre` is out of the supported matrix per STACK.md. |
| A3 | `logger.warning(...)` on the brownfield seed is enough noise to be discoverable | Pattern 5 | **LOW** — uvicorn's default log level is INFO, which shows WARN. If users run with `--log-level error`, they won't see it; acceptable since the behavior is correct. |
| A4 | `print(message, file=sys.stderr)` inside the lifespan's `except` shows above uvicorn's error line in all terminal configs | Pattern 5 lifespan wiring | **LOW** — stderr is flushed before process exit; a user running `python main.py 2>/dev/null` would miss it, but that is an explicit opt-out. |

No `[ASSUMED]` tags appear in the main sections — every factual claim about DuckDB/FastAPI/Starlette behavior is either `[VERIFIED]` empirically or `[CITED]` to official docs. The assumptions above are about the **usability** of the chosen patterns, not about their correctness.

## Open Questions

None. CONTEXT.md resolved all 16 decisions; this research fills the implementation details.

One **pre-existing** open question from STATE.md §Blockers ("DuckDB migration policy") is now **resolved** by CONTEXT.md D-01/D-02/D-03 — flag can be closed in STATE.md after phase plan lands.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | All code | ✓ | 3.14.3 (.venv) | — |
| `duckdb` | DAL + ingest transaction | ✓ | 1.5.2 `[VERIFIED]` | — |
| `fastapi` | Routes, `UploadFile.size` | ✓ | Meets pin (exact not read) | — |
| `python-multipart` | `UploadFile.size` population | ✓ | Meets pin | — |
| `starlette` | `UploadFile` base class | ✓ | Transitive via fastapi | — |
| `uvicorn[standard]` | Lifespan halt on refuse-to-start | ✓ | Meets pin | — |
| Shell tools (`mv`, `date`, `gzip`) | Referenced in user-facing messages only | ✓ (POSIX baseline) | — | Message still readable if not present — users copy-paste. |
| `pytest` / `pytest-anyio` | Phase 5 test execution (D-16 fixture) | ✗ | — | Not needed in Phase 1; Phase 5 installs. |

**Missing dependencies with no fallback:** None.

**Missing dependencies with fallback:** None — all runtime deps already installed.

## Project Constraints (from CLAUDE.md)

These directives from `./CLAUDE.md` are authoritative and must not be violated by any Phase 1 plan:

1. **Truth ↔ Explanation boundary:** `app/core/ai.py` MUST NOT import from `app/core/database.py`. Phase 1 does not touch `ai.py`, but adding `get_variant` to `database.py` must not tempt any route change that breaks this. Verify via grep after implementation: `grep 'from app.core.database' app/core/ai.py` → must return zero matches.
2. **No egress:** Only `app/core/ai.py` may import `httpx` / `requests` / `urllib.request`, and only for `http://localhost:11434`. Phase 1 does not introduce any network call.
3. **No telemetry / analytics / Sentry.** Phase 1 adds logging via stdlib `logging` only.
4. **Safety copy non-negotiable:** Persistent footer + LLM system prompt forbid diagnostic language. Phase 1 does not touch UI or prompt.
5. **Temperature is reproducibility, not safety.** Phase 3 concern; not Phase 1.
6. **No `pydantic` response models in v1** — plain `dict[str, Any]` returns. `get_variant` returns `dict[str, Any] | None`. ✓
7. **DuckDB transactions:** ingest of one file in a single long-lived connection with explicit `BEGIN` / `COMMIT`. Idempotent re-ingest via `DELETE WHERE upload_id = ?`. Directly encoded by D-04 + D-05.
8. **Background work:** Phase 1 keeps `FastAPI BackgroundTasks` for ingest (Phase 2 replaces it). Not touched by Phase 1 — no conflict.
9. **Progress streaming:** SSE is Phase 4; read-aggregates on 3s polling. Phase 1 does not change polling cadence.
10. **Logging convention:** `logger = logging.getLogger(__name__)` per module. No `print` in backend source *except* the lifespan stderr print for refuse-to-start (which is deliberate and one line — arguably justifiable; alternative is to emit via `logger.critical(...)` with a custom formatter that hides the `ERROR: ...` prefix — but the lifespan message needs to land before uvicorn's auto-logged traceback, so `print(..., file=sys.stderr)` is simpler and survives any log-config).
11. **Path hygiene:** `Path.relative_to(DATA_DIR)` before logging absolute paths. Covered by `_safe_relative()` helper in the rewrite.
12. **Prometheus watermark:** UI concern, Phase 6 — not Phase 1.
13. **Comments:** No decorative docstrings; explain WHY only when non-obvious. New code in Phase 1 should add exactly one comment per non-obvious block (the `in_txn` flag, the brownfield seed, the MAJOR.MINOR rationale). Nothing more.

## Validation Architecture

Skipped per project config: `workflow.nyquist_validation: false` has not been set, but the current project operates without a test suite (Phase 5 introduces pytest/vitest). Phase 1 writes the production code paths that Phase 5's tests will pin down. A minimal smoke test for `get_variant` and `initialize_database` refuse-to-start is optional for Phase 1; the authoritative tests live in Phase 5 per ROADMAP.md and CONTEXT.md D-16.

## Sources

### Primary (HIGH confidence — verified against installed code or official docs)

- **Empirical verification against project `.venv` (2026-04-23):**
  - `duckdb.__version__` → `"1.5.2"`
  - `con.begin()` / `con.commit()` / `con.rollback()` are methods
  - `con.execute("BEGIN TRANSACTION")` / `COMMIT` / `ROLLBACK` also work
  - DuckDB autocommit is ON by default; `ROLLBACK` without BEGIN raises `TransactionException`
  - `executemany` inside a transaction commits atomically on COMMIT, discards on ROLLBACK
  - `starlette.datastructures.UploadFile.__init__(file, *, size=None, filename=None, headers=None)` — `size` defaults to `None`, type is `int | None`
  - Exceptions raised in a FastAPI `lifespan` before `yield` propagate out of startup

- [DuckDB Transaction Management SQL](https://duckdb.org/docs/current/sql/statements/transactions) — `BEGIN TRANSACTION` / `COMMIT` / `ROLLBACK` / `ABORT`; snapshot isolation; "cannot commit/rollback — no transaction is active" error
- [DuckDB Python DB API](https://duckdb.org/docs/current/clients/python/dbapi) — `duckdb.connect()`, `con.execute`, `con.executemany`, `con.close`
- [DuckDB: Changing Data with Confidence and ACID](https://duckdb.org/2024/09/25/changing-data-with-confidence-and-acid) — bulk-load atomicity, rollback discards local storage
- [Starlette Requests docs](https://www.starlette.io/requests/) — `UploadFile.size` is "calculated from request's contents, making it better choice than Content-Length header"
- [FastAPI Request Files tutorial](https://fastapi.tiangolo.com/tutorial/request-files/) — `UploadFile` usage, `File(...)` dependency
- [FastAPI Lifespan docs](https://fastapi.tiangolo.com/advanced/events/) — startup halt semantics
- `./CLAUDE.md` — project hard invariants (truth/explanation boundary, no-egress, logging, path hygiene)
- `.planning/codebase/CONVENTIONS.md` — Python style, DB patterns, FastAPI usage
- `.planning/phases/01-truth-layer-correctness/01-CONTEXT.md` — 16 locked decisions

### Secondary (MEDIUM confidence — cross-verified)

- [DuckDB discussion #20426: Python transaction context manager](https://github.com/duckdb/duckdb/discussions/20426) — confirms `conn.begin()` / `conn.commit()` / `conn.rollback()` exist as methods; context-manager form is a pending feature request
- `.planning/research/STACK.md` §DuckDB — MAJOR.MINOR pin rationale, LTS track, cp314 wheel availability
- `.planning/research/ARCHITECTURE.md` §Pattern 2 — connection-scoped transactional integrity; staging-table vs. BEGIN/COMMIT comparison
- `.planning/research/PITFALLS.md` §Pitfalls 6, 16, 17 — DuckDB upgrade mismatch, "completed ≠ durable", schema drift
- `.planning/codebase/CONCERNS.md` §H1/H2/H3/M1 — the four concerns Phase 1 closes

### Tertiary (LOW confidence — none used as authoritative)

None — every Phase 1 claim is grounded in either verified empirical behavior or primary-source docs.

## Metadata

**Confidence breakdown:**

- **Standard stack:** HIGH — all deps already pinned and installed; version verified empirically.
- **Architecture patterns:** HIGH — DuckDB transaction semantics, `UploadFile.size`, and lifespan exception propagation all verified against the installed `.venv`.
- **Pitfalls:** HIGH — every pitfall is either observed in the existing code or grounded in a reproduced DuckDB/Starlette behavior.
- **Version-compare helper:** HIGH — the algorithm is 6 lines; edge cases (pre-release suffix) are defensive and out-of-pin-range.
- **Refuse-to-start lifespan wiring:** HIGH — empirically verified via `TestClient` that pre-yield exceptions halt startup.

**Research date:** 2026-04-23
**Valid until:** 2026-05-23 (30 days — DuckDB and FastAPI are stable; re-verify if either is bumped before phase execution).
