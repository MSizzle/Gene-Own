# Phase 1: Truth-Layer Correctness - Pattern Map

**Mapped:** 2026-04-23
**Files analyzed:** 6 (5 modified, 1 new)
**Analogs found:** 6 / 6

This map resolves "what existing code should each Phase 1 file copy patterns from?" For a small self-contained codebase like HelixArchive, the closest analogs are almost always *intra-file* — a sibling function in the same module that already solves a structurally similar problem. Where intra-file analogs exist, they are preferred over RESEARCH.md's worked-out shapes, because they encode project conventions (quote style, parameter ordering, `dict[str, Any]` returns, `with get_connection() as con:` CM pattern) that the RESEARCH.md examples re-derive.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `app/core/database.py` (MOD) — add `get_variant` | DAL read helper | single-row SELECT | `app/core/database.py:170-182` `get_upload` | exact — same signature shape, same module, same read-one-row pattern |
| `app/core/database.py` (MOD) — extend `initialize_database` + `_major_minor` + `DatabaseVersionError` | DAL schema bootstrap | CREATE/SELECT/INSERT inside `get_connection` CM | `app/core/database.py:25-69` `initialize_database` (current body) | exact — extend same function, same CM pattern |
| `app/core/database.py` (MOD) — add `offset` kwarg + `variant_id ASC` tiebreaker to `query_variants` | DAL paginated read | SELECT with ORDER BY + LIMIT | `app/core/database.py:185-213` `query_variants` (current body) | exact — modify same function |
| `app/core/vcf_parser.py` (MOD) — rewrite `process_vcf_file` to long-lived conn + BEGIN/COMMIT/ROLLBACK | Ingest orchestrator | stream-read → batched INSERT inside txn | `app/core/database.py:121-154` `insert_variants` (executemany payload shape) + current `process_vcf_file` try/except skeleton | role-match — reuse payload-shape builder from `insert_variants`, reuse status-update scaffolding from current function |
| `app/api/routes.py` (MOD) — `/explain` scan → `get_variant`; `/uploads` size-cap; `/variants` offset | Route handlers | request-response | `app/api/routes.py:57-62` `upload_status` (get-one-or-404 pattern); `app/api/routes.py:44-45` current `shutil.copyfileobj` block (replace target) | exact — 404 pattern is identical; upload handler is a targeted edit |
| `app/core/config.py` (MOD) — add `MAX_UPLOAD_BYTES` + `_env_int` | Config | module-level constant | `app/core/config.py:10-11` `DEFAULT_OLLAMA_MODEL = os.getenv(...)` | role-match — same env-var pattern, but new helper for int coercion with fail-fast (no pre-existing int-env analog) |
| `main.py` (MOD) — wire refuse-to-start into lifespan | Lifespan hook | startup exception propagation | `main.py:17-20` current `lifespan` | exact — extend same function; `initialize_database()` already called, only add try/except |
| `app/core/upload.py` (NEW) — `copy_with_size_cap` + `UploadSizeCapExceeded` | Utility (streaming I/O) | file-I/O (bounded copy) | `app/api/routes.py:44-45` current `with destination.open("wb") as handle: shutil.copyfileobj(...)` block | role-match — wraps/replaces the existing unbounded copy; no pre-existing bounded-copy helper exists |

## Pattern Assignments

### `app/core/database.py` — add `get_variant()` (D-07)

**Analog:** `app/core/database.py:170-182` `get_upload` (same module, same role, same return shape).

**Imports pattern** (already present, lines 1-7) — no new imports needed:
```python
import json
from contextlib import contextmanager
from typing import Any, Iterator

import duckdb

from app.core.config import DB_PATH, ensure_local_storage
```

**Core pattern to copy — `get_upload` body** (lines 170-182):
```python
def get_upload(upload_id: str) -> dict[str, Any] | None:
    with get_connection() as con:
        result = con.execute(
            """
            SELECT upload_id, filename, status, total_variants, processed_variants,
                   high_impact_variants, error_message, next_steps, created_at, completed_at
            FROM uploads
            WHERE upload_id = ?
            """,
            [upload_id],
        )
        rows = rows_to_dicts(result)
        return rows[0] if rows else None
```

**What to mimic for `get_variant`:**
- Signature: `def get_variant(variant_id: str) -> dict[str, Any] | None:`
- Body structure: `with get_connection() as con:` → `con.execute(..., [variant_id])` → `rows_to_dicts(result)` → `rows[0] if rows else None`
- Column list must match `query_variants`' SELECT (database.py:204-205) one-for-one so `explain_variant(row)` reads the same keys — copy that column list verbatim.
- Add `LIMIT 1` to the SELECT (authoritative shape from RESEARCH.md Pattern 2).

**Helper to reuse — `rows_to_dicts`** (lines 10-12):
```python
def rows_to_dicts(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    columns = [item[0] for item in con.description]
    return [dict(zip(columns, row, strict=False)) for row in con.fetchall()]
```
No change; `get_variant` calls it as-is.

---

### `app/core/database.py` — extend `initialize_database()` + `schema_meta` gate (D-01, D-02, D-03, D-14, D-15)

**Analog:** `app/core/database.py:25-69` `initialize_database` (same function, extend in place).

**Core pattern to copy — existing CREATE block** (lines 25-69):
```python
def initialize_database() -> None:
    ensure_local_storage()
    with get_connection() as con:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS uploads (
                ...
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS variants (
                ...
            )
            """
        )
        con.execute(
            """
            CREATE INDEX IF NOT EXISTS variants_upload_idx
            ON variants(upload_id)
            """
        )
```

**What to mimic:**
- Keep `ensure_local_storage()` as the first statement.
- Keep `with get_connection() as con:` wrapping — the whole extension stays inside the same CM.
- Append a new `con.execute("""CREATE TABLE IF NOT EXISTS schema_meta (...)""")` block immediately after the variants index CREATE, before closing the `with` block (D-14 schema verbatim).
- After the CREATEs, add the read-then-seed-or-compare logic (D-03 + D-01 + D-02). Structure: `rows = con.execute("SELECT ... FROM schema_meta LIMIT 1").fetchall()` → `if not rows: INSERT + logger.warning + return` else → `_major_minor` compare → `raise DatabaseVersionError(...)` on mismatch.

**New module-level additions (top of file, below imports):**
- `import logging` and `logger = logging.getLogger(__name__)` — first logger in the codebase; follow CLAUDE.md convention (§Conventions "No `print`, use `logger = logging.getLogger(__name__)` per module").
- `class DatabaseVersionError(RuntimeError): pass` — follows the precedent set by `VCFParseError(RuntimeError)` in `app/core/vcf_parser.py:10-11`:
```python
# vcf_parser.py:10-11 — exception class analog
class VCFParseError(RuntimeError):
    pass
```
- `_major_minor(version: str) -> tuple[int, int]` helper — pattern from RESEARCH.md §Pattern 5 (6-line stdlib-only helper; no analog in codebase because no version parsing exists yet).

**Refuse-to-start message** — copy verbatim from RESEARCH.md lines 799-813 (`_refuse_to_start_message`); it already contains the exact path + shell command per CONTEXT.md §specifics.

**Logger usage for the brownfield seed** — single `logger.warning(...)` call per D-03. This is one of only two new `logger.*` lines in Phase 1; there is no existing logger analog in the codebase to copy from, so RESEARCH.md's example is the authoritative shape.

---

### `app/core/database.py` — `query_variants` extension (D-09, D-10)

**Analog:** `app/core/database.py:185-213` `query_variants` (current body — edit in place).

**Core pattern to copy — existing function** (lines 185-213):
```python
def query_variants(
    upload_id: str | None = None,
    *,
    high_impact_only: bool = False,
    limit: int = 100,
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

    with get_connection() as con:
        result = con.execute(
            f"""
            SELECT variant_id, upload_id, chrom, pos, record_id, ref, alt, qual, filter,
                   gene, impact, is_high_impact, info_json
            FROM variants
            {where}
            ORDER BY is_high_impact DESC, qual DESC NULLS LAST, chrom, pos
            LIMIT ?
            """,
            params,
        )
        return rows_to_dicts(result)
```

**What to modify (two surgical edits):**
1. Add `offset: int = 0` kwarg to signature (after `limit: int = 100`).
2. Append `params.append(offset)` after the existing `params.append(limit)` line.
3. Change the ORDER BY clause from `chrom, pos` to `chrom, pos, variant_id ASC` (D-09).
4. Change `LIMIT ?` to `LIMIT ? OFFSET ?` (D-10).

Everything else — the filter-builder logic, the `with get_connection() as con:` CM, `rows_to_dicts(result)` return — stays byte-for-byte.

---

### `app/core/vcf_parser.py` — rewrite `process_vcf_file` (D-04, D-05, D-06)

**Primary analog:** `app/core/vcf_parser.py:14-73` `process_vcf_file` (current body — scaffolding to preserve) + `app/core/database.py:121-154` `insert_variants` (payload-shape helper to inline).

**Scaffolding to preserve from current `process_vcf_file`** (lines 14-73):
```python
def process_vcf_file(
    upload_id: str,
    file_path: Path,
    annotator: BaseAnnotator | None = None,
    batch_size: int = 1000,
) -> None:
    annotator = annotator or DefaultAnnotator()
    processed = 0
    high_impact = 0
    batch: list[dict[str, Any]] = []

    update_upload_status(upload_id, "processing")
    try:
        for record in iter_vcf_records(file_path):
            annotation = annotator.annotate(record)
            for alt in record["alts"]:
                row = {
                    **record,
                    **annotation,
                    "variant_id": str(uuid.uuid4()),
                    "upload_id": upload_id,
                    "alt": alt,
                }
                row.pop("alts", None)
                batch.append(row)
                processed += 1
                if row["is_high_impact"]:
                    high_impact += 1

                if len(batch) >= batch_size:
                    insert_variants(batch)
                    batch.clear()
                    update_upload_status(
                        upload_id,
                        "processing",
                        processed_variants=processed,
                        high_impact_variants=high_impact,
                    )

        insert_variants(batch)
        update_upload_status(
            upload_id,
            "completed",
            processed_variants=processed,
            total_variants=processed,
            high_impact_variants=high_impact,
        )
    except Exception as exc:
        update_upload_status(
            upload_id,
            "failed",
            processed_variants=processed,
            high_impact_variants=high_impact,
            error_message=str(exc),
            next_steps=(
                "Confirm the file is a valid VCF/VCF.GZ with a #CHROM header, "
                "then try uploading it again."
            ),
        )
        raise
```

**What to keep verbatim:**
- Signature (`upload_id`, `file_path`, `annotator`, `batch_size=1000`).
- The counters (`processed`, `high_impact`) and the `batch.clear()` pattern.
- The `annotator = annotator or DefaultAnnotator()` idiom.
- The record-expansion loop (`for alt in record["alts"]:` and the `row = {**record, **annotation, ...}` merge).
- The `update_upload_status(upload_id, "processing")` priming call — remains out-of-txn (D-06).
- The mid-batch progress `update_upload_status(...)` calls — remain out-of-txn (D-06).
- The terminal `update_upload_status(upload_id, "completed", ...)` call — remains out-of-txn (D-06).
- The `except Exception as exc:` handler's `update_upload_status(upload_id, "failed", ...)` call — remains out-of-txn (D-06).
- The `next_steps=` text — per CONTEXT.md §specifics line 191, just append the sentence `"All partial rows were rolled back; no cleanup needed on your side."` to the existing template.
- The terminal `raise` re-raise.

**Payload-shape to inline from `insert_variants`** (database.py:121-154):
```python
payload = [
    [
        row["variant_id"],
        row["upload_id"],
        row["chrom"],
        row["pos"],
        row.get("record_id"),
        row["ref"],
        row["alt"],
        row.get("qual"),
        ",".join(row.get("filter") or []),
        row.get("gene"),
        row.get("impact"),
        row["is_high_impact"],
        json.dumps(row.get("info", {}), sort_keys=True),
    ]
    for row in rows
]

con.executemany(
    """
    INSERT INTO variants (
        variant_id, upload_id, chrom, pos, record_id, ref, alt, qual, filter,
        gene, impact, is_high_impact, info_json
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?::JSON)
    """,
    payload,
)
```

**What to mimic for the rewrite:**
- Module-level `INSERT_VARIANTS_SQL` constant holding the INSERT string (literal column list copied from `insert_variants`).
- Module-level `_row_to_params(row)` helper returning the 13-element list per row — lift the list-comprehension body from `insert_variants` lines 125-141 into a single-row function. The `json.dumps(row.get("info", {}), sort_keys=True)` call is the key contract to preserve.
- Drive `executemany(INSERT_VARIANTS_SQL, [_row_to_params(r) for r in batch])` inside the long-lived `con` per RESEARCH.md §Pattern 1.

**Structural change (D-04, D-05) — entire body is wrapped:**
Per RESEARCH.md §Pattern 1 lines 296-399 (empirically-verified shape against duckdb 1.5.2):
- Open `con = duckdb.connect(str(DB_PATH))` at entry (after `update_upload_status("processing")`).
- `con.execute("BEGIN TRANSACTION")` → set `in_txn = True`.
- `con.execute("DELETE FROM variants WHERE upload_id = ?", [upload_id])` as the **first** statement after BEGIN (D-05).
- Drive the existing loop, replacing each `insert_variants(batch)` with `con.executemany(INSERT_VARIANTS_SQL, [_row_to_params(r) for r in batch])`.
- After the loop's tail-flush and the "completed" status update, `con.execute("COMMIT")` → set `in_txn = False`.
- In `except`: if `in_txn`: try `con.execute("ROLLBACK")` (guard with `in_txn` per Pitfall 1 — RESEARCH.md line 929); wrap in its own try/except so a ROLLBACK failure is logged but does not mask the original exception.
- `finally: con.close()`.

**Path hygiene helper** (new; no existing analog — CLAUDE.md §Conventions rule):
```python
def _safe_relative(p: Path) -> str:
    try:
        return str(p.relative_to(DATA_DIR))
    except ValueError:
        return p.name
```
Called in the ROLLBACK-failure `logger.exception(...)` line only — this is the second of the two new logger lines in Phase 1.

**New imports needed** (add to the existing `import gzip`, `import uuid`, etc.):
```python
import json
import logging
import duckdb

from app.core.config import DB_PATH, DATA_DIR
```
- `json` — `_row_to_params` inlines `json.dumps(row.get("info", {}), sort_keys=True)`.
- `logging` + module-level `logger = logging.getLogger(__name__)` — for the one ROLLBACK-failure `logger.exception(...)` line.
- `duckdb` — for `duckdb.connect(str(DB_PATH))`.
- `DB_PATH`, `DATA_DIR` — for the connect call and `_safe_relative` respectively.

**What to leave alone in `vcf_parser.py`:**
- `VCFParseError`, `iter_vcf_records`, `parse_vcf_line`, `parse_qual`, `parse_filter`, `parse_info` are all unchanged.
- The `from app.core.database import insert_variants, update_upload_status` import — remove `insert_variants` (no longer used in this file per D-04; keep `insert_variants` alive in `database.py` for back-compat per RESEARCH.md §State of the Art "Deprecated / outdated"), keep `update_upload_status`.

---

### `app/api/routes.py` — `/explain` refactor (D-08)

**Primary analog:** `app/api/routes.py:57-62` `upload_status` (identical get-one-or-404 shape, one route above the target).

**Core pattern to copy — `upload_status`** (lines 57-62):
```python
@router.get("/uploads/{upload_id}")
def upload_status(upload_id: str) -> dict[str, Any]:
    upload = get_upload(upload_id)
    if upload is None:
        raise HTTPException(status_code=404, detail="Upload not found.")
    return {"upload": upload}
```

**What to mimic for `/explain`:**
- Replace the current scan `matches = [row for row in query_variants(limit=500) if row["variant_id"] == variant_id]` with `row = get_variant(variant_id)`.
- Replace `if not matches:` with `if row is None:`.
- Pass `row` (not `matches[0]`) into `explain_variant(row)`.
- The `try: explanation = explain_variant(row) except Exception as exc: raise HTTPException(status_code=503, ...) from exc` block stays byte-for-byte.
- The terminal `return {"explanation": explanation, "disclaimer": RESEARCH_DISCLAIMER}` stays byte-for-byte.

**Import update (routes.py:10-17):**
- Add `get_variant` to the `from app.core.database import (...)` block.
- Keep `query_variants` in the import — `/variants` still uses it.

---

### `app/api/routes.py` — `/uploads` size-cap (D-11, D-12, D-13)

**Primary analog:** `app/api/routes.py:29-49` `upload_vcf` (same handler, edit in place) + new `app/core/upload.py` helper.

**Core pattern to preserve — existing `upload_vcf`** (lines 29-49):
```python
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

    upload_id = str(uuid.uuid4())
    safe_name = Path(file.filename).name
    destination = UPLOAD_DIR / f"{upload_id}_{safe_name}"

    with destination.open("wb") as handle:
        shutil.copyfileobj(file.file, handle)

    create_upload(upload_id, safe_name)
    background_tasks.add_task(process_vcf_file, upload_id, destination)
    return {"upload_id": upload_id, "filename": safe_name, "status": "queued"}
```

**What to keep verbatim:**
- `ensure_local_storage()` call.
- Both filename validators (empty-name → 400; extension → 400).
- `upload_id = str(uuid.uuid4())`.
- `safe_name = Path(file.filename).name`.
- `destination = UPLOAD_DIR / f"{upload_id}_{safe_name}"`.
- `create_upload(upload_id, safe_name)`.
- `background_tasks.add_task(process_vcf_file, upload_id, destination)`.
- Return dict shape `{"upload_id": ..., "filename": ..., "status": "queued"}`.

**What to change (two surgical edits per RESEARCH.md §Pattern 4):**
1. After the extension validator (immediately before `upload_id = str(uuid.uuid4())`), add D-11(1) fast-fail:
   ```python
   if file.size is not None and file.size > MAX_UPLOAD_BYTES:
       raise HTTPException(status_code=413, detail=_SIZE_CAP_MESSAGE)
   ```
2. Replace the `with destination.open("wb") as handle: shutil.copyfileobj(file.file, handle)` block with:
   ```python
   try:
       copy_with_size_cap(file.file, destination, MAX_UPLOAD_BYTES)
   except UploadSizeCapExceeded:
       raise HTTPException(status_code=413, detail=_SIZE_CAP_MESSAGE)
   ```

**Module-level additions (routes.py):**
- `_SIZE_CAP_MESSAGE = "Upload exceeds 2 GB limit. Try compressing with `gzip your.vcf` to produce a `.vcf.gz` — gzip typically shrinks VCFs 3–5x."` — top of file with other module constants (there are none currently; place above `router = APIRouter()`).
- Import additions:
  - `from app.core.config import MAX_UPLOAD_BYTES` (add to existing config import block, lines 9)
  - `from app.core.upload import copy_with_size_cap, UploadSizeCapExceeded` (new line)
- Drop `import shutil` (no longer used once `copy_with_size_cap` replaces `shutil.copyfileobj`).

---

### `app/api/routes.py` — `/variants` offset param (D-10)

**Analog:** `app/api/routes.py:65-77` current `variants` handler (edit in place).

**Core pattern to copy — current handler** (lines 65-77):
```python
@router.get("/variants")
def variants(
    upload_id: str | None = None,
    high_impact_only: bool = False,
    limit: int = 100,
) -> dict[str, Any]:
    return {
        "variants": query_variants(
            upload_id,
            high_impact_only=high_impact_only,
            limit=min(max(limit, 1), 500),
        )
    }
```

**What to modify:**
- Add `offset: int = 0` kwarg to signature (after `limit: int = 100`).
- Before the `return`, add validation:
  ```python
  if offset < 0:
      raise HTTPException(status_code=400, detail="offset must be >= 0.")
  ```
- Pass `offset=offset` to the `query_variants(...)` call (no clamping at the top — validation-only, per D-10 lower bound).
- Keep the existing `limit=min(max(limit, 1), 500)` clamp verbatim.

---

### `app/core/config.py` — `MAX_UPLOAD_BYTES` + `_env_int` (D-12)

**Analog:** `app/core/config.py:10-11` existing env-var pattern.

**Pattern to copy — existing env lookup** (lines 10-11):
```python
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = os.getenv("HELIXARCHIVE_OLLAMA_MODEL", "llama3")
```

**What to mimic:**
- Same `HELIXARCHIVE_*` env-var naming prefix.
- Same module-level constant convention.
- Same "default lives at call site" idiom.

**What to add (no prior int-env analog exists — RESEARCH.md Pattern 4 is the authoritative shape; lines 587-603):**
```python
def _env_int(name: str, default: int) -> int:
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

**Placement:** `_env_int` helper before `MAX_UPLOAD_BYTES`, both before `ensure_local_storage()`. `import os` is already present at line 2 — no new imports.

**Known bug in current config.py** (unrelated to Phase 1 scope but worth flagging to the planner):
Line 5 reads `APP_ROOT = Path(__file__).resolve().parents[2]`. `app/core/config.py` → `.parents[2]` gives `<repo-root-parent>`, not `<repo-root>`. The DB file currently lands one level above the project root. This is pre-existing; do NOT "fix" it in Phase 1 — it affects every existing path and is out of scope. Flag it and leave it.

---

### `main.py` — lifespan refuse-to-start wiring (D-01)

**Analog:** `main.py:17-20` current `lifespan` (edit in place).

**Pattern to copy — current lifespan** (lines 17-20):
```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    yield
```

**What to modify (per RESEARCH.md §Pattern 5 lifespan wiring, lines 830-840):**
```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        initialize_database()
    except DatabaseVersionError as exc:
        print(str(exc), file=sys.stderr)
        raise
    yield
```

**What to keep verbatim:**
- The `@asynccontextmanager` decorator.
- The `async def lifespan(app: FastAPI):` signature.
- The trailing `yield` (still needed for the success path).
- Everything in `create_app()` lines 23-44 (the `CORSMiddleware` block stays in Phase 1 — Phase 4 removes it per CLAUDE.md §GSD Workflow; do NOT touch it here).

**New imports:**
- `import sys` (for `sys.stderr`).
- Update `from app.core.database import initialize_database` → `from app.core.database import initialize_database, DatabaseVersionError`.

**Note on `print` vs `logger`:** CLAUDE.md §Conventions forbids `print` in backend source. RESEARCH.md lines 842 and 1127 explicitly justify this one `print` as deliberate — the refuse-to-start message must land **above** uvicorn's auto-logged traceback, and `logger.critical(...)` lands **below** it. This is the single documented exception; the planner should surface this as a deliberate decision in the plan's notes.

---

### `app/core/upload.py` (NEW) — `copy_with_size_cap` + `UploadSizeCapExceeded`

**Analog:** `app/api/routes.py:44-45` current `with destination.open("wb") as handle: shutil.copyfileobj(file.file, handle)` block (the code this helper replaces).

**Exception-class precedent** — `app/core/vcf_parser.py:10-11`:
```python
class VCFParseError(RuntimeError):
    pass
```
Follow the same shape for `UploadSizeCapExceeded` (use `Exception` base per RESEARCH.md Pattern 4 line 540, since this is a control-flow signal not a runtime error from a subsystem).

**Module header pattern** — `app/core/vcf_parser.py:1-11` as the module-template analog:
```python
import gzip
import uuid
from pathlib import Path
from typing import Any, Iterator

from app.core.annotators import BaseAnnotator, DefaultAnnotator
from app.core.database import insert_variants, update_upload_status


class VCFParseError(RuntimeError):
    pass
```
Note the ordering: stdlib imports → blank line → local imports → blank line → module-level class/constants. Mirror this in `upload.py`.

**Core pattern (no intra-project analog — RESEARCH.md §Pattern 4 lines 531-575 is the authoritative shape):**
```python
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
    chunk_size: int = 1024 * 1024,
) -> int:
    written = 0
    try:
        with dest.open("wb") as handle:
            while True:
                chunk = src.read(chunk_size)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    handle.close()
                    dest.unlink(missing_ok=True)
                    raise UploadSizeCapExceeded(written)
                handle.write(chunk)
        return written
    except UploadSizeCapExceeded:
        raise
    except Exception:
        dest.unlink(missing_ok=True)
        raise
```

**What to mimic from the existing codebase:**
- `with dest.open("wb") as handle:` — exact same CM style used in `routes.py:44`.
- Chunk-read loop style — parallels `vcf_parser.py:79-93`'s `with opener(...) as handle: for line in handle:` loop, adapted to `while True: chunk = src.read(chunk_size); if not chunk: break`.
- Stdlib-only imports (no new dependencies — CLAUDE.md §Technology Stack and §Conventions both lock this in).

**Why this file is standalone (not in `routes.py`):** RESEARCH.md Claude's Discretion (line 55) explicitly recommends `app/core/upload.py` over inlining in `routes.py`, so the helper has a clean import target for Phase 5 tests.

---

## Shared Patterns

### Pattern A — Short-lived DuckDB connection via context manager
**Source:** `app/core/database.py:15-22`:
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

**Apply to:**
- `get_variant` body (new).
- Extended `initialize_database` body (existing).
- Extended `query_variants` body (existing).
- `update_upload_status` calls inside `process_vcf_file` — stay on this CM per D-06 (the variants txn is the *only* exception).

**Do NOT apply to:** the new long-lived `con = duckdb.connect(str(DB_PATH))` inside `process_vcf_file`. That connection is explicitly **not** wrapped in `get_connection()` — it's opened directly because the CM would close it too eagerly mid-transaction. Planner should surface this in the plan's notes as a deliberate deviation per D-04.

### Pattern B — 404-on-None route idiom
**Source:** `app/api/routes.py:57-62` (`upload_status`):
```python
upload = get_upload(upload_id)
if upload is None:
    raise HTTPException(status_code=404, detail="Upload not found.")
return {"upload": upload}
```

**Apply to:** `/explain` handler after swapping the scan → `get_variant` call. The structural match is one-for-one; only the detail-string and the return envelope key differ.

### Pattern C — `RuntimeError` subclass for domain exceptions
**Source:** `app/core/vcf_parser.py:10-11`:
```python
class VCFParseError(RuntimeError):
    pass
```

**Apply to:** new `DatabaseVersionError(RuntimeError)` in `database.py`. (Do NOT apply to `UploadSizeCapExceeded` — it's a control-flow signal per RESEARCH.md Pattern 4, not a runtime error; use base `Exception`.)

### Pattern D — Payload-shape builder for DuckDB `executemany`
**Source:** `app/core/database.py:125-141` (inside `insert_variants`):
```python
payload = [
    [
        row["variant_id"],
        row["upload_id"],
        row["chrom"],
        row["pos"],
        row.get("record_id"),
        row["ref"],
        row["alt"],
        row.get("qual"),
        ",".join(row.get("filter") or []),
        row.get("gene"),
        row.get("impact"),
        row["is_high_impact"],
        json.dumps(row.get("info", {}), sort_keys=True),
    ]
    for row in rows
]
```

**Apply to:** new module-level `_row_to_params(row)` helper in `vcf_parser.py` (lifts the single-row body into a named function for reuse inside the long-lived-conn loop). The 13-element parameter order must match the INSERT statement's column order — copy that order verbatim; changing it silently corrupts data.

### Pattern E — `dict[str, Any]` return, no pydantic
**Source:** Every function in `database.py`, every handler in `routes.py`.
**Apply to:** `get_variant` return type (`dict[str, Any] | None`); `/variants` handler with new `offset`; `/explain` with new `get_variant` wiring. No new TS types in `app/web/src/types/api.ts` (the response shapes are unchanged from the caller's POV — CONTEXT.md §code_context line 167).

### Pattern F — Env-var lookup with `HELIXARCHIVE_` prefix
**Source:** `app/core/config.py:11`:
```python
DEFAULT_OLLAMA_MODEL = os.getenv("HELIXARCHIVE_OLLAMA_MODEL", "llama3")
```
**Apply to:** new `HELIXARCHIVE_MAX_UPLOAD_BYTES` via the new `_env_int` helper (which adds fail-fast int coercion — no analog exists for int-typed envs).

### Pattern G — Logger setup (NEW to the codebase)
**Source:** None in existing code. Authoritative shape from CLAUDE.md §Conventions + RESEARCH.md §Pattern 5.
**Apply to:** every module that Phase 1 adds `logger.*` calls to (two modules total):
```python
import logging

logger = logging.getLogger(__name__)
```
- `app/core/database.py` — one `logger.warning(...)` in the brownfield seed path.
- `app/core/vcf_parser.py` — one `logger.exception(...)` in the ROLLBACK-failure path.
- `app/core/upload.py` — helper module; logger declared for symmetry even if Phase 1 has no `logger.*` calls there (Phase 5 tests may add some).

No other module gains a logger in Phase 1. `main.py`'s lifespan uses the deliberate-exception `print(str(exc), file=sys.stderr)` — no logger needed.

### Pattern H — Path hygiene before logging absolute paths (NEW to the codebase)
**Source:** None in existing code (the codebase currently has zero logger calls per CONCERNS.md §L6). Authoritative shape from CLAUDE.md §Conventions and RESEARCH.md §Pattern 1 lines 394-398.
**Apply to:** `vcf_parser.py`'s `_safe_relative(p: Path) -> str` helper; invoked from the ROLLBACK-failure `logger.exception(...)` line only. Never interpolate a raw `Path` into a log string elsewhere in Phase 1.

## No Analog Found

Files with no close match in the existing codebase (planner uses RESEARCH.md patterns as authoritative):

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `app/core/upload.py` (NEW) | utility | file-I/O (bounded copy) | No bounded-copy / streaming-tally helper exists; current upload code uses `shutil.copyfileobj` directly. RESEARCH.md §Pattern 4 lines 531-575 is the authoritative shape. |
| `_major_minor(version: str)` in `database.py` | utility | string → tuple transform | No version parsing exists anywhere in the codebase. RESEARCH.md §Pattern 5 lines 676-690 is the authoritative shape. |
| `_env_int(name, default)` in `config.py` | utility | env-var → int with fail-fast | Only string env-vars exist today (`HELIXARCHIVE_OLLAMA_MODEL`). RESEARCH.md §Pattern 4 lines 587-597 is the authoritative shape. |
| `logger = logging.getLogger(__name__)` + `logger.warning/exception(...)` | logging | stdlib logging | Codebase has zero logger calls today (CONCERNS.md §L6). Authoritative shape from CLAUDE.md §Conventions ("`logger = logging.getLogger(__name__)` per module. No `print`."). |
| `DatabaseVersionError(RuntimeError)` | exception class | raise/catch | Only `VCFParseError(RuntimeError)` exists as precedent — use as structural analog; the exception's *purpose* (lifespan halt) has no analog. |
| The new long-lived `duckdb.connect(...)` inside `process_vcf_file` | ingest orchestration | explicit BEGIN/COMMIT/ROLLBACK outside any CM | `get_connection()` is the only existing connection-management pattern and it's a short-lived CM. The long-lived + txn + in_txn-flag pattern has no analog; authoritative shape from RESEARCH.md §Pattern 1 lines 265-399 (empirically verified against installed duckdb 1.5.2). |

## Metadata

**Analog search scope:**
- `<repo>/app/core/*.py` (database.py, vcf_parser.py, config.py, annotators.py, ai.py — ai.py not read due to CLAUDE.md boundary, confirmed absent from search)
- `<repo>/app/api/routes.py`
- `<repo>/main.py`

**Files scanned:** 6 Python modules (all of `app/**/*.py` excluding `__init__.py` stubs and `ai.py`) + `main.py` root.

**Pattern extraction date:** 2026-04-23

**Pattern confidence:** HIGH for all intra-file analogs (Patterns A-F are direct copies of verified production code). HIGH for RESEARCH.md-sourced patterns (Pattern G, H, and all "No Analog Found" entries are empirically verified in RESEARCH.md against installed duckdb 1.5.2 / Starlette).

**Downstream signal for the planner:** every Phase 1 file has at minimum a role-matching analog and most have an exact intra-file analog. The planner should lean on "modify function X in the same way sibling function Y is already written" language rather than "follow RESEARCH.md Pattern Z" language — the codebase's internal consistency is the authority wherever it applies.
