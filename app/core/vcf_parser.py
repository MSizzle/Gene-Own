import gzip
import json
import logging
import math
import os
import uuid
import zlib
from pathlib import Path
from typing import Any, Iterator

import duckdb

from app.core.annotators import BaseAnnotator, DefaultAnnotator
from app.core.config import DATA_DIR, DB_PATH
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


# Phase 6 D-01: ALT classification taxonomy — worst-class wins on multi-allelic.
_ALT_CLASS_PRIORITY = {"symbolic": 5, "breakend": 4, "complex": 3, "indel": 2, "snv": 1}

# Phase 6 D-06: counter taxonomy — 8 fixed keys. `alt_snv` and `alt_indel` are
# NOT counted (Open Question 2: implied by total - sum(others)).
_COUNTER_KEYS = (
    "qual_numeric",
    "qual_missing_dot",
    "qual_nan_inf_coerced",
    "qual_unparseable",
    "info_unparseable",
    "alt_symbolic",
    "alt_breakend",
    "alt_complex",
)

_TRUNCATION_NEXT_STEPS = "File appears truncated. Re-download and retry."


def _classify_alt(ref: str, alt: str) -> str:
    """Classify a single ALT allele per Phase 6 D-01 taxonomy."""
    if alt.startswith("<"):
        return "symbolic"
    if "[" in alt or "]" in alt:
        return "breakend"
    if len(ref) == 1 and len(alt) == 1:
        return "snv"
    if len(ref) != len(alt):
        return "indel"
    return "complex"


def _classify_multiallelic(ref: str, alt_field: str) -> str:
    """Worst-class-wins across comma-split ALT field. Phase 6 D-01."""
    classes = [_classify_alt(ref, a) for a in alt_field.split(",") if a]
    if not classes:
        return "complex"
    return max(classes, key=lambda c: _ALT_CLASS_PRIORITY[c])


def parse_info_header(header_lines: list[str]) -> dict[str, str]:
    """Parse ##INFO=<ID=…,Type=…> declarations into {ID: Type}. Phase 6 D-03.

    Returns a dict mapping INFO key → declared Type
    (Integer/Float/Flag/Character/String). Malformed declarations are skipped
    silently — VCF headers in the wild are routinely incomplete.
    """
    info_types: dict[str, str] = {}
    for line in header_lines:
        if not line.startswith("##INFO="):
            continue
        body = line[len("##INFO=<"):].rstrip()
        if body.endswith(">"):
            body = body[:-1]
        if not body:
            continue
        id_val: str | None = None
        type_val: str | None = None
        for part in body.split(","):
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            if k.strip() == "ID":
                id_val = v.strip().strip('"')
            elif k.strip() == "Type":
                type_val = v.strip().strip('"')
        if id_val and type_val:
            info_types[id_val] = type_val
    return info_types


def _coerce_info_value(
    raw: Any,
    type_decl: str,
    counters: dict[str, int] | None = None,
) -> Any:
    """Coerce a parsed-INFO value per its declared Type. Phase 6 D-03.

    `raw` is either a string (single-valued) or list[str] (comma-split). Returns
    a coerced primitive or list of primitives. Float non-finite values filter to
    None via math.isfinite (Phase 5.1 D-04 pattern).
    Coercion failures keep the raw string AND bump info_unparseable.
    """
    if type_decl == "Flag":
        # Spec §1.6.2: Flag=Number=0 — value-presence implies True regardless of payload.
        return True

    def _coerce_one(v: str) -> Any:
        try:
            if type_decl == "Integer":
                return int(v)
            if type_decl == "Float":
                f = float(v)
                return f if math.isfinite(f) else None
            if type_decl == "Character":
                return v[:1] if v else ""
            # String / unknown → no-op
            return v
        except (ValueError, TypeError):
            if counters is not None:
                counters["info_unparseable"] += 1
            return v

    if isinstance(raw, list):
        return [_coerce_one(x) for x in raw]
    if isinstance(raw, str):
        return _coerce_one(raw)
    # Bool/True (already coerced flag) or other non-string — passthrough
    return raw


def _row_to_params(row: dict) -> list:
    info_dict = dict(row.get("info", {}))  # shallow copy — do not mutate caller's dict

    # D-01: Inject FORMAT + samples into info_json under reserved keys
    if "format" in row:
        info_dict["_format"] = row["format"]
    if "samples" in row:
        info_dict["_samples"] = row["samples"]

    # Phase 6 D-01/D-02: fold ALT classification + symbolic span into info_json.
    if "_alt_class" in row:
        info_dict["_alt_class"] = row["_alt_class"]
    if "_alt_span" in row:
        info_dict["_alt_span"] = row["_alt_span"]

    return [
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
        json.dumps(info_dict, sort_keys=True),
    ]


def _safe_relative(p: Path) -> str:
    try:
        return str(p.relative_to(DATA_DIR))
    except ValueError:
        return p.name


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
    # Phase 6 D-06: 8-key counter taxonomy threaded through the record loop.
    counters: dict[str, int] = {key: 0 for key in _COUNTER_KEYS}
    truncation_reason: str | None = None

    # Lazy import — Truth Layer does not hard-depend on API layer (Phase 2 D-11).
    from app.api.events import publish  # noqa: PLC0415

    # Status writes are OUT-OF-TRANSACTION on a separate short-lived connection (D-06).
    update_upload_status(upload_id, "processing")
    # Publish point 1: entering processing (D-06).
    publish(upload_id, {"status": "processing", "processed": 0, "total": None, "high_impact": 0})

    # Long-lived connection: one connection, one transaction, one file (D-04).
    con = duckdb.connect(str(DB_PATH))
    in_txn = False
    try:
        con.execute("BEGIN TRANSACTION")
        in_txn = True
        # Idempotent: DELETE at top of txn so retries replace atomically (D-05).
        con.execute("DELETE FROM variants WHERE upload_id = ?", [upload_id])

        for record in iter_vcf_records(file_path):
            # Phase 6 D-05: truncation sentinel — break and route to failed.
            if record.get("__truncated__"):
                truncation_reason = record.get("reason") or "Truncated stream"
                break

            # Phase 6 D-06: bump counters per record.
            _bump_record_counters(record, counters)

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
                    con.executemany(INSERT_VARIANTS_SQL, [_row_to_params(r) for r in batch])
                    batch.clear()
                    # Progress update is out-of-transaction (D-06).
                    update_upload_status(
                        upload_id,
                        "processing",
                        processed_variants=processed,
                        high_impact_variants=high_impact,
                    )
                    # Publish point 2: per-batch milestone (D-06).
                    publish(upload_id, {"status": "processing", "processed": processed, "total": None, "high_impact": high_impact})

        # Phase 6 D-05: truncation detected — ROLLBACK and mark failed.
        if truncation_reason is not None:
            raise VCFParseError(truncation_reason)

        # Tail flush for the last partial batch.
        if batch:
            con.executemany(INSERT_VARIANTS_SQL, [_row_to_params(r) for r in batch])

        # Phase 4 D-12: populate density_summary inside same transaction as variants.
        # ROLLBACK undoes both tables atomically. Idempotent on retry (pairs with D-05 DELETE).
        con.execute("DELETE FROM density_summary WHERE upload_id = ?", [upload_id])
        con.execute(
            """
            INSERT INTO density_summary (upload_id, chrom, megabase_bin, count, updated_at)
            SELECT upload_id,
                   chrom,
                   floor(pos / 1000000)::BIGINT AS megabase_bin,
                   count(*)                     AS count,
                   now()
            FROM variants
            WHERE upload_id = ?
            GROUP BY upload_id, chrom, floor(pos / 1000000)::BIGINT
            """,
            [upload_id],
        )

        # Phase 6 D-06: persist counter dict to uploads.diagnostics_json INSIDE the
        # long-lived transaction — atomic with variant insert / ROLLBACK. Pairs with
        # the Phase 1 D-04 transactional-ingest pattern (Plan 01-03).
        con.execute(
            "UPDATE uploads SET diagnostics_json = ?::JSON WHERE upload_id = ?",
            [json.dumps(counters, sort_keys=True), upload_id],
        )

        con.execute("COMMIT")
        in_txn = False

        # Completed status is out-of-transaction (D-06).
        update_upload_status(
            upload_id,
            "completed",
            processed_variants=processed,
            total_variants=processed,
            high_impact_variants=high_impact,
        )
        # Publish point 3: completed (D-06).
        publish(upload_id, {"status": "completed", "processed": processed, "total": processed, "high_impact": high_impact})

    except Exception as exc:
        if in_txn:
            try:
                con.execute("ROLLBACK")
            except Exception as rb_exc:
                logger.exception(
                    "ROLLBACK failed for upload %s at %s: %s",
                    upload_id,
                    _safe_relative(file_path),
                    rb_exc,
                )
        # Phase 6 D-05: truncation gets a distinct user-facing next_steps message;
        # all other failures keep the generic "valid VCF/VCF.GZ" copy.
        if truncation_reason is not None:
            failure_next_steps = _TRUNCATION_NEXT_STEPS
            failure_error_message = truncation_reason
        else:
            failure_next_steps = (
                "Confirm the file is a valid VCF/VCF.GZ with a #CHROM header, "
                "then try uploading it again. "
                "All partial rows were rolled back; no cleanup needed on your side."
            )
            failure_error_message = str(exc)
        # Status update is out-of-transaction (D-06).
        update_upload_status(
            upload_id,
            "failed",
            processed_variants=processed,
            high_impact_variants=high_impact,
            error_message=failure_error_message,
            next_steps=failure_next_steps,
        )
        # Publish point 4: failed (D-06).
        publish(upload_id, {"status": "failed", "processed": processed, "total": None, "high_impact": high_impact})
        # Phase 6 D-05: truncation is an expected outcome (user re-uploads), not a
        # programmer error — swallow VCFParseError raised from the sentinel branch.
        if truncation_reason is None:
            raise
    finally:
        con.close()


def _bump_record_counters(record: dict[str, Any], counters: dict[str, int]) -> None:
    """Update the 8-key counter dict from a single parsed record. Phase 6 D-06.

    Keeps `parse_qual` signature stable by re-inspecting the raw QUAL disposition
    via the parsed `record["qual"]` field. Tracks ALT class distribution (only
    the three "interesting" classes per Open Question 2 — snv/indel implied).
    """
    # QUAL disposition — derived from raw inspection captured in record (None means
    # missing/dot OR non-finite OR unparseable). We can't tell those apart from the
    # parsed record alone, so we re-check via parse_qual sentinel logic on a
    # `_qual_raw` field if present; otherwise fall back to coarse classification.
    qual_raw = record.get("_qual_raw")
    if qual_raw is not None:
        if qual_raw in {"", "."}:
            counters["qual_missing_dot"] += 1
        else:
            try:
                f = float(qual_raw)
                if math.isfinite(f):
                    counters["qual_numeric"] += 1
                else:
                    counters["qual_nan_inf_coerced"] += 1
            except ValueError:
                counters["qual_unparseable"] += 1

    alt_class = record.get("_alt_class")
    if alt_class == "symbolic":
        counters["alt_symbolic"] += 1
    elif alt_class == "breakend":
        counters["alt_breakend"] += 1
    elif alt_class == "complex":
        counters["alt_complex"] += 1


def iter_vcf_records(file_path: Path) -> Iterator[dict[str, Any]]:
    """Stream VCF records, capturing header context. Phase 6 D-03/D-05.

    Captures `##INFO=` declarations into an in-memory `info_types` registry and
    threads it through `parse_vcf_line`. On stream-corruption (gzip truncation)
    OR clean-EOF where bytes-consumed < 99% of input size for plain `.vcf`,
    yields a sentinel `{"__truncated__": True, "reason": ...}` so
    `process_vcf_file` can ROLLBACK and mark the upload `failed` with the
    canonical `next_steps`.
    """
    opener = gzip.open if file_path.suffix == ".gz" else open
    saw_header = False
    sample_names: list[str] = []
    info_types: dict[str, str] = {}
    header_lines: list[str] = []
    file_size = os.path.getsize(file_path)
    bytes_consumed = 0
    truncated_reason: str | None = None
    # Phase 6 D-05: bytes-consumed sentinel only for plain .vcf — for .gz the
    # decoded byte count > on-disk byte count, so the comparison is meaningless.
    # The exception path (EOFError / OSError / zlib.error) is the .gz signal.
    apply_bytes_sentinel = file_path.suffix != ".gz"

    try:
        with opener(file_path, "rt", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                bytes_consumed += len(line.encode("utf-8", errors="replace"))
                stripped = line.strip()
                if not stripped:
                    continue
                if stripped.startswith("##"):
                    header_lines.append(stripped)
                    continue
                if stripped.startswith("#CHROM"):
                    # D-03: Capture sample names + INFO type registry from header
                    sample_names = stripped.split("\t")[9:]
                    info_types = parse_info_header(header_lines)
                    saw_header = True
                    continue
                if stripped.startswith("#"):
                    continue
                if not saw_header:
                    raise VCFParseError("VCF header row '#CHROM' was not found before records.")
                yield parse_vcf_line(
                    stripped,
                    sample_names=sample_names or None,
                    info_types=info_types or None,
                )
    except (EOFError, OSError, zlib.error) as exc:
        truncated_reason = f"Stream error during read: {type(exc).__name__}: {exc}"

    # Bytes-consumed sentinel: clean-EOF on plain .vcf but consumed < 99% of input.
    if (
        truncated_reason is None
        and apply_bytes_sentinel
        and file_size > 0
        and bytes_consumed < 0.99 * file_size
    ):
        truncated_reason = (
            f"Bytes consumed ({bytes_consumed}) < 99% of input ({file_size}). "
            f"Likely truncated stream."
        )

    if truncated_reason:
        yield {"__truncated__": True, "reason": truncated_reason}


def parse_vcf_line(
    line: str,
    sample_names: list[str] | None = None,
    info_types: dict[str, str] | None = None,
) -> dict[str, Any]:
    columns = line.split("\t")
    if len(columns) < 8:
        raise VCFParseError("VCF record has fewer than 8 columns.")

    chrom, pos, record_id, ref, alt, qual, filters, info = columns[:8]
    try:
        parsed_pos = int(pos)
    except ValueError as exc:
        raise VCFParseError(f"Invalid VCF position: {pos}") from exc

    info_parsed = parse_info(info)
    # Phase 6 D-03: typed coercion via header registry. Bare flag-only keys
    # already coerced to True by parse_info; coercion below applies only to
    # string/list values.
    if info_types:
        for key, raw in list(info_parsed.items()):
            if raw is True:
                continue
            type_decl = info_types.get(key)
            if type_decl is None:
                continue
            info_parsed[key] = _coerce_info_value(raw, type_decl)

    result: dict[str, Any] = {
        "chrom": chrom,
        "pos": parsed_pos,
        "record_id": None if record_id == "." else record_id,
        "ref": ref,
        "alts": [item for item in alt.split(",") if item],
        "qual": parse_qual(qual),
        # Phase 6 D-06: preserve the raw QUAL string so process_vcf_file can bump
        # the right counter (qual_numeric / qual_missing_dot / qual_nan_inf_coerced
        # / qual_unparseable) without changing parse_qual's signature.
        "_qual_raw": qual,
        "filter": parse_filter(filters),
        "info": info_parsed,
    }

    # Phase 6 D-01: ALT classification — worst-class-wins across multi-allelic.
    if result["alts"]:
        alt_class = _classify_multiallelic(ref, alt)
        result["_alt_class"] = alt_class
        # Phase 6 D-02: span derivation for symbolic ALT.
        if alt_class == "symbolic":
            end_val = info_parsed.get("END")
            try:
                if end_val is not None:
                    end_int = int(end_val) if not isinstance(end_val, int) else end_val
                    span = end_int - parsed_pos
                else:
                    span = max(len(ref), len(result["alts"][0]))
            except (TypeError, ValueError):
                span = max(len(ref), len(result["alts"][0]))
            result["_alt_span"] = span

    # Phase 5.1 D-01/D-03: Capture FORMAT + sample columns only when present
    if len(columns) >= 10:
        result["format"] = columns[8]
        fmt_keys = columns[8].split(":")
        samples = []
        for i, sample_col in enumerate(columns[9:], start=1):
            name = sample_names[i - 1] if sample_names and i - 1 < len(sample_names) else f"sample_{i}"
            samples.append({name: dict(zip(fmt_keys, sample_col.split(":")))})
        result["samples"] = samples
    elif len(columns) == 9:
        # FORMAT present, no sample columns
        result["format"] = columns[8]
        result["samples"] = []

    return result


def parse_qual(value: str) -> float | None:
    if value in {"", "."}:
        return None
    try:
        result = float(value)
        # D-04: Coerce non-finite floats (nan, +inf, -inf) to None.
        # Non-finite values break JSON serialization and DuckDB DOUBLE semantics.
        return result if math.isfinite(result) else None
    except ValueError:
        return None


def parse_filter(value: str) -> list[str]:
    if value in {"", ".", "PASS"}:
        return ["PASS"] if value == "PASS" else []
    return [item for item in value.split(";") if item]


def parse_info(value: str) -> dict[str, Any]:
    if value in {"", "."}:
        return {}

    info: dict[str, Any] = {}
    for item in value.split(";"):
        if not item:
            continue
        if "=" not in item:
            info[item] = True
            continue
        key, raw_value = item.split("=", 1)
        values = raw_value.split(",")
        info[key] = values if len(values) > 1 else raw_value
    return info
