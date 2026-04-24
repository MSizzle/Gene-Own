import gzip
import uuid
from pathlib import Path
from typing import Any, Iterator

from app.core.annotators import BaseAnnotator, DefaultAnnotator
from app.core.database import insert_variants, update_upload_status


class VCFParseError(RuntimeError):
    pass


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


def iter_vcf_records(file_path: Path) -> Iterator[dict[str, Any]]:
    opener = gzip.open if file_path.suffix == ".gz" else open
    saw_header = False
    with opener(file_path, "rt", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            if line.startswith("##"):
                continue
            if line.startswith("#CHROM"):
                saw_header = True
                continue
            if line.startswith("#"):
                continue
            if not saw_header:
                raise VCFParseError("VCF header row '#CHROM' was not found before records.")
            yield parse_vcf_line(line)


def parse_vcf_line(line: str) -> dict[str, Any]:
    columns = line.split("\t")
    if len(columns) < 8:
        raise VCFParseError("VCF record has fewer than 8 columns.")

    chrom, pos, record_id, ref, alt, qual, filters, info = columns[:8]
    try:
        parsed_pos = int(pos)
    except ValueError as exc:
        raise VCFParseError(f"Invalid VCF position: {pos}") from exc

    return {
        "chrom": chrom,
        "pos": parsed_pos,
        "record_id": None if record_id == "." else record_id,
        "ref": ref,
        "alts": [item for item in alt.split(",") if item],
        "qual": parse_qual(qual),
        "filter": parse_filter(filters),
        "info": parse_info(info),
    }


def parse_qual(value: str) -> float | None:
    if value in {"", "."}:
        return None
    try:
        return float(value)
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
