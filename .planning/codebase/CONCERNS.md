# CONCERNS

Last updated: 2026-04-23

Catalog of known issues, fragile areas, and risks found while mapping HelixArchive. Severity is informal: **High** = likely to bite before V1 ships, **Medium** = will hurt at scale or on unfriendly input, **Low** = tidy-up.

---

## High

### H1 — `/api/variants/<id>/explain` does an O(500) scan, not a lookup

**Where:** `app/api/routes.py:85-96`

```python
matches = [row for row in query_variants(limit=500) if row["variant_id"] == variant_id]
if not matches:
    raise HTTPException(status_code=404, detail="Variant not found.")
```

**Problem:** The "explain" endpoint loads up to 500 rows from DuckDB and then filters in Python. For any database larger than 500 variants the endpoint will return 404 for any variant outside the top 500 by `is_high_impact DESC, qual DESC`. A real VCF typically has thousands to millions of rows.

**Impact:** Feature silently stops working past the 500-row threshold. Users hitting `Explain Locally` on a lower-ranked variant card get an incorrect "Variant not found".

**Fix sketch:** Add `get_variant(variant_id)` to `app/core/database.py` doing `SELECT … FROM variants WHERE variant_id = ? LIMIT 1`. Replace the scan with a single indexed lookup. (`variant_id` is the `PRIMARY KEY` so it's already indexed.)

---

### H2 — Partial-ingest rows are never rolled back on failure

**Where:** `app/core/vcf_parser.py:43-73`

`process_vcf_file` inserts batches of 1000 rows inside the main `try`. If parsing fails partway (e.g. a malformed line hits `VCFParseError` on line 500,000), everything before that point is already committed. The `except` block marks the upload `failed` but leaves the partial rows in `variants`.

**Impact:** Users retrying an upload end up with duplicate/inconsistent data. Diagnostics will show wrong counts.

**Fix sketch:** Either (a) wrap each ingest in a transaction scoped to the whole file (open one connection for `process_vcf_file`, `BEGIN`/`COMMIT`/`ROLLBACK`), or (b) on failure, issue `DELETE FROM variants WHERE upload_id = ?` in the `except` path. (a) is cleaner but requires threading a connection through the batch loop.

---

### H3 — No request-size limit on VCF upload

**Where:** `app/api/routes.py:29-49`

`upload_vcf` accepts any `UploadFile` and streams it to disk via `shutil.copyfileobj`, unbounded. There is no check on content length. A local user can fill the disk by uploading a multi-GB file.

**Impact:** Low blast radius (loopback-only, single-user tool) but still a foot-gun. A user pointing the UI at the wrong file could silently exhaust `app/data/`.

**Fix sketch:** Check `file.size` (FastAPI populates it from the multipart part) before accepting. Reject >N GB with `HTTPException(413, ...)` and a "use .vcf.gz" hint in `detail`.

---

### H4 — LLM prompt injects raw DB values via Python f-string `str(payload)`

**Where:** `app/core/ai.py:40-46`

```python
"content": (
    "Summarize this structured variant JSON for research/education only: "
    f"{payload}"
),
```

`payload` is `dict[str, Any]` coming from DuckDB, stringified with the default `dict.__repr__`. If a VCF's `GENE` or `IMPACT` field contains adversarial text, the LLM will happily read it as instructions (prompt injection). Because the LLM is local and has no tools, the blast radius is limited to a manipulated **output** (e.g. a fake disclaimer, medical claim), which is exactly what the safety scope tries to prevent.

**Fix sketch:** `json.dumps(payload, ensure_ascii=True)` and wrap with a fixed delimiter (e.g. `<variant>…</variant>`). Harden the system prompt to treat anything inside the delimiter as **data, not instructions**.

---

## Medium

### M1 — Schema drift has no safety net

`initialize_database()` uses `CREATE TABLE IF NOT EXISTS` (`app/core/database.py:25-69`). If you change a column type or add a NOT NULL column, the table is not altered — existing DB files silently use the old schema, and `INSERT` will either fail at runtime or write nulls.

**Fix sketch:** Add a lightweight version column (e.g. `schema_meta(version INT)`) and, on mismatch, either run manual `ALTER`s or refuse to start with a clear message. For a local tool, "move `helixarchive.duckdb` aside, restart to recreate" is an acceptable policy — just make the failure mode obvious.

---

### M2 — Uploads directory grows forever

`app/api/routes.py:41-46` writes `app/data/uploads/<uuid>_<filename>` and nothing ever deletes them. The raw VCF file is only needed during ingest; afterwards the authoritative copy is in DuckDB.

**Fix sketch:** On `status: completed` or `failed`, delete the uploaded file (unless a "keep raw" setting is introduced later). Expose via `ensure_local_storage` housekeeping.

---

### M3 — VCF parser silently drops some record types

`app/core/vcf_parser.py:96-116` splits on tabs and requires ≥8 columns. It does **not** support:

- Structural variant records where `ALT` is a symbolic allele like `<DEL>` (stored as-is, no decoding).
- Multi-sample VCFs — columns 10+ (per-sample FORMAT fields) are dropped silently.
- BCF (binary) — correctly out of scope per the scope doc, but users may confuse `.bcf` with `.vcf`.

**Fix sketch:** Either document the subset supported (VCFv4.x, first 8 cols, standard ALTs) in the upload UI, or reach for `pysam`/`vcfpy` per the original scope. The current approach is a deliberate simplification — worth making explicit.

---

### M4 — `variant_density` has an O(all variants) GROUP BY per poll

`variant_density` (`app/core/database.py:216-235`) runs a full aggregate over `variants` every call. Because the UI polls `/api/density` every 3s (`app/web/src/main.tsx:42`), a medium-sized DB will re-aggregate constantly.

**Fix sketch:** Materialized aggregation (recompute into a small `density_summary` table when `process_vcf_file` completes) or cache the density response with an ETag/last-completed-upload key.

---

### M5 — Polling approach replaces state wholesale

`refresh()` in `main.tsx:20-38` does `setVariants(variantsJson.variants ?? [])`. If the fetch fails (network blip, backend restart), the UI is reset to empty and any in-progress explanation is preserved only because it lives in a separate `explanations` map.

**Fix sketch:** Wrap each fetch in a try/catch and skip state updates on error. Better: use an AbortController and cancel the in-flight batch before firing a new one.

---

### M6 — No cleanup of stale "processing" rows on restart

If the server crashes or is killed mid-ingest, the `uploads` row is left with `status: "processing"` forever. On restart, `initialize_database()` doesn't reconcile.

**Fix sketch:** In `initialize_database()` (or a dedicated cleanup step), `UPDATE uploads SET status = 'failed', error_message = 'Ingest interrupted by server restart.', next_steps = '…' WHERE status IN ('queued', 'processing')`.

---

### M7 — `class-variance-authority` is installed but unused

`app/web/package.json:13` lists `class-variance-authority` as a runtime dep, but no source file imports it (confirmed via `rg "class-variance-authority" app/web/src` returning nothing). Either adopt it in `Button` (and future variant components) or remove to keep the bundle clean.

---

### M8 — Prometheus branding watermark missing

The user's global CLAUDE.md requires "Every web UI deployed must include a 'Prometheus' watermark/label in the bottom-right corner of the page." `app/web/src/main.tsx` has a sticky disclaimer footer (`main.tsx:143-145`) but no Prometheus watermark element. This will fail the project-wide branding check.

**Fix sketch:** Add a fixed-position `<span>` with small font-size + low opacity in the bottom-right, either inside the main root or the footer. One component, no logic.

---

## Low

### L1 — Docstrings are minimal and inconsistent

Only `annotators.py` classes carry docstrings. Modules under `app/core/*.py` have no module-level docstring beyond the `__init__.py` one-liners. Not a bug — matches the CONVENTIONS.md "don't add decorative docstrings" rule — but anyone onboarding will appreciate a one-line `"""VCF streaming ingest pipeline."""` atop each module.

### L2 — `/api/health` is missing standard metadata

The health endpoint returns `{ok, disclaimer}` but not `version`, `git_sha`, or `started_at`. Harmless today; useful the moment anyone deploys multiple copies side-by-side.

### L3 — `parse_qual` silently swallows non-numeric values as `None`

`app/core/vcf_parser.py:119-125` treats `"x"` or `"nan"` the same as `"."`. This is forgiving, and matches most real-world VCFs, but there is no log line when a row's `QUAL` is dropped. A counter in the `processing` status would help diagnostics.

### L4 — TS types are hand-maintained from Python contracts

`app/web/src/types/api.ts` duplicates the shapes returned by FastAPI (`UploadStatus`, `Variant`, `DensityBin`, `Diagnostics`). Any new field on the backend requires a parallel edit here, with no compiler help. If pydantic is adopted later, an OpenAPI → TS codegen step would remove this drift risk.

### L5 — `allow_methods=["*"]` + `allow_headers=["*"]` on CORS is broad

`main.py:35-36` allows all methods and headers from the Vite dev origin. Fine for dev, but a future migration to a stricter environment should tighten this (or remove CORS altogether once the frontend is always served same-origin).

### L6 — No logging

The backend uses `print` (none in source) and `raise` exclusively — no `logging` module usage. `uvicorn` gives HTTP access logs but nothing from `app.core.*`. Adding a single `logger = logging.getLogger(__name__)` per module and INFO-level lines at ingest milestones would help debugging without disturbing the design.

### L7 — `strict=False` is the default in Python's `zip`

`app/core/database.py:12` uses `zip(columns, row, strict=False)`. Works today because `con.description` is always in lockstep with `fetchall()` rows. Setting `strict=True` would surface DuckDB driver bugs early.

---

## Intentional design choices (not concerns)

These stand out on review but are **deliberate**:

- **No `pysam`/`vcfpy`** — kept out to avoid C-extension build headaches on the target (hobbyist) audience.
- **No auth, no egress** — required by the local-only safety constraint in the scope.
- **Plain dicts instead of pydantic models** — fast to iterate; the TS types compensate on the client.
- **Temperature 0.2** in `explain_variant` — favours reproducible, conservative summaries over creative ones.
- **Lazy imports of `litellm` / `httpx`** — graceful degradation when an optional package is missing.

These should only be revisited if a future phase changes the underlying assumption (e.g. shipping a packaged installer would make a `pysam` dep more defensible).
