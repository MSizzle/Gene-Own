import gzip
import json
import logging
import math
import uuid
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


def _row_to_params(row: dict) -> list:
    info_dict = dict(row.get("info", {}))  # shallow copy — do not mutate caller's dict

    # D-01: Inject FORMAT + samples into info_json under reserved keys
    if "format" in row:
        info_dict["_format"] = row["format"]
    if "samples" in row:
        info_dict["_samples"] = row["samples"]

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
        # Status update is out-of-transaction (D-06).
        update_upload_status(
            upload_id,
            "failed",
            processed_variants=processed,
            high_impact_variants=high_impact,
            error_message=str(exc),
            next_steps=(
                "Confirm the file is a valid VCF/VCF.GZ with a #CHROM header, "
                "then try uploading it again. "
                "All partial rows were rolled back; no cleanup needed on your side."
            ),
        )
        # Publish point 4: failed (D-06).
        publish(upload_id, {"status": "failed", "processed": processed, "total": None, "high_impact": high_impact})
        raise
    finally:
        con.close()


def iter_vcf_records(file_path: Path) -> Iterator[dict[str, Any]]:
    opener = gzip.open if file_path.suffix == ".gz" else open
    saw_header = False
    sample_names: list[str] = []
    with opener(file_path, "rt", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            if line.startswith("##"):
                continue
            if line.startswith("#CHROM"):
                # D-03: Capture sample names from header for parse_vcf_line
                sample_names = line.split("\t")[9:]
                saw_header = True
                continue
            if line.startswith("#"):
                continue
            if not saw_header:
                raise VCFParseError("VCF header row '#CHROM' was not found before records.")
            yield parse_vcf_line(line, sample_names=sample_names or None)


def parse_vcf_line(line: str, sample_names: list[str] | None = None) -> dict[str, Any]:
    columns = line.split("\t")
    if len(columns) < 8:
        raise VCFParseError("VCF record has fewer than 8 columns.")

    chrom, pos, record_id, ref, alt, qual, filters, info = columns[:8]
    try:
        parsed_pos = int(pos)
    except ValueError as exc:
        raise VCFParseError(f"Invalid VCF position: {pos}") from exc

    result: dict[str, Any] = {
        "chrom": chrom,
        "pos": parsed_pos,
        "record_id": None if record_id == "." else record_id,
        "ref": ref,
        "alts": [item for item in alt.split(",") if item],
        "qual": parse_qual(qual),
        "filter": parse_filter(filters),
        "info": parse_info(info),
    }

    # D-01/D-02/D-03: Capture FORMAT + sample columns only when present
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
