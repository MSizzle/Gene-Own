import json
import logging
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

import duckdb

from app.core.config import DB_PATH, ensure_local_storage

logger = logging.getLogger(__name__)


class DatabaseVersionError(RuntimeError):
    pass


def _major_minor(version: str) -> tuple[int, int]:
    parts = version.split(".")
    return int(parts[0]), int(parts[1])


def rows_to_dicts(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    columns = [item[0] for item in con.description]
    return [dict(zip(columns, row, strict=False)) for row in con.fetchall()]


@contextmanager
def get_connection() -> Iterator[duckdb.DuckDBPyConnection]:
    ensure_local_storage()
    con = duckdb.connect(str(DB_PATH))
    try:
        yield con
    finally:
        con.close()


def initialize_database() -> None:
    ensure_local_storage()
    with get_connection() as con:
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

        # PLAT-02: schema_meta table (D-14)
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_meta (
                schema_version INT NOT NULL,
                duckdb_version_at_create TEXT NOT NULL,
                applied_at TIMESTAMP NOT NULL DEFAULT now()
            )
            """
        )

        # Phase 4 D-11: density_summary — pre-materialized bins for O(bins) reads.
        # Additive DDL; schema_version stays at 1 (Phase 1 D-15). Idempotent.
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS density_summary (
                upload_id    VARCHAR  NOT NULL,
                chrom        VARCHAR  NOT NULL,
                megabase_bin BIGINT   NOT NULL,
                count        BIGINT   NOT NULL,
                updated_at   TIMESTAMP NOT NULL DEFAULT now(),
                PRIMARY KEY (upload_id, chrom, megabase_bin)
            )
            """
        )

        # PLAT-01 + D-03: read schema_meta, seed if absent (brownfield), refuse on mismatch.
        rows = con.execute(
            "SELECT schema_version, duckdb_version_at_create FROM schema_meta LIMIT 1"
        ).fetchall()

        if not rows:
            # New DB or pre-versioning DB: seed once (D-03).
            con.execute(
                "INSERT INTO schema_meta (schema_version, duckdb_version_at_create) VALUES (?, ?)",
                [1, duckdb.__version__],
            )
            logger.warning(
                "Seeded schema_meta for pre-versioning database. "
                "Future mismatches will refuse to start per PLAT-01."
            )
        else:
            stored_version = rows[0][1]
            if _major_minor(stored_version) != _major_minor(duckdb.__version__):
                ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                raise DatabaseVersionError(
                    f"Refusing to start: app/data/helixarchive.duckdb was created with "
                    f"DuckDB v{stored_version}; this process uses v{duckdb.__version__}. "
                    f"Move the file aside "
                    f"(mv app/data/helixarchive.duckdb app/data/helixarchive.duckdb.bak-{ts}) "
                    f"or export first, then restart."
                )

        # Phase 6 D-06: diagnostics_json — per-upload counter dict (INGEST-11 remainder).
        # Forward-only ALTER (DuckDB ≥0.9 supports IF NOT EXISTS — idempotent across all
        # three startup states: fresh / schema_v1 / schema_v2). Column default '{}' so
        # legacy rows render an empty dict on read, never null.
        con.execute(
            "ALTER TABLE uploads ADD COLUMN IF NOT EXISTS diagnostics_json TEXT DEFAULT '{}'"
        )
        # Schema_version bump 1 → 2 — idempotent because WHERE filters out already-bumped
        # rows. Runs AFTER the seed-or-refuse block so a fresh DB (just seeded at v1) is
        # bumped to v2 in the same startup. Does NOT trigger PLAT-01 refuse-to-start
        # (Phase 1 D-01 fires only on DuckDB-library MAJOR.MINOR mismatch, not app
        # schema_version bumps within the same library version — Phase 6 D-06 policy).
        con.execute("UPDATE schema_meta SET schema_version = 2 WHERE schema_version = 1")


def create_upload(upload_id: str, filename: str) -> None:
    with get_connection() as con:
        con.execute(
            """
            INSERT INTO uploads (upload_id, filename, status)
            VALUES (?, ?, 'queued')
            """,
            [upload_id, filename],
        )


def update_upload_status(
    upload_id: str,
    status: str,
    *,
    processed_variants: int | None = None,
    high_impact_variants: int | None = None,
    total_variants: int | None = None,
    error_message: str | None = None,
    next_steps: str | None = None,
) -> None:
    assignments = ["status = ?"]
    params: list[Any] = [status]
    if processed_variants is not None:
        assignments.append("processed_variants = ?")
        params.append(processed_variants)
    if high_impact_variants is not None:
        assignments.append("high_impact_variants = ?")
        params.append(high_impact_variants)
    if total_variants is not None:
        assignments.append("total_variants = ?")
        params.append(total_variants)
    if error_message is not None:
        assignments.append("error_message = ?")
        params.append(error_message)
    if next_steps is not None:
        assignments.append("next_steps = ?")
        params.append(next_steps)
    if status in {"completed", "failed"}:
        assignments.append("completed_at = now()")

    params.append(upload_id)
    with get_connection() as con:
        con.execute(
            f"UPDATE uploads SET {', '.join(assignments)} WHERE upload_id = ?",
            params,
        )


def insert_variants(rows: list[dict[str, Any]]) -> None:
    if not rows:
        return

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

    with get_connection() as con:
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


def _parse_diagnostics_blob(raw: Any) -> dict[str, Any]:
    """Parse uploads.diagnostics_json TEXT into a dict. Phase 6 D-06.

    Column default is '{}' so a missing/empty value yields {}, never None.
    Malformed JSON (corrupted blob) also yields {} — empty dict beats None for
    the non-nullable Record<str, int> contract on the TS side.
    """
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def list_uploads() -> list[dict[str, Any]]:
    with get_connection() as con:
        result = con.execute(
            """
            SELECT upload_id, filename, status, total_variants, processed_variants,
                   high_impact_variants, error_message, next_steps,
                   diagnostics_json, created_at, completed_at
            FROM uploads
            ORDER BY created_at DESC
            """
        )
        rows = rows_to_dicts(result)
    # Phase 6 D-06: rename diagnostics_json TEXT → diagnostics dict in the API
    # contract. Renamed (not just parsed) because the TS type is Record<str,int>,
    # not a JSON string.
    for row in rows:
        row["diagnostics"] = _parse_diagnostics_blob(row.pop("diagnostics_json", None))
    return rows


def get_upload(upload_id: str) -> dict[str, Any] | None:
    with get_connection() as con:
        result = con.execute(
            """
            SELECT upload_id, filename, status, total_variants, processed_variants,
                   high_impact_variants, error_message, next_steps,
                   diagnostics_json, created_at, completed_at
            FROM uploads
            WHERE upload_id = ?
            """,
            [upload_id],
        )
        rows = rows_to_dicts(result)
    if not rows:
        return None
    row = rows[0]
    row["diagnostics"] = _parse_diagnostics_blob(row.pop("diagnostics_json", None))
    return row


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


def query_variants(
    upload_id: str | None = None,
    *,
    high_impact_only: bool = False,
    limit: int = 100,
    offset: int = 0,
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


def variant_density(upload_id: str | None = None) -> list[dict[str, Any]]:
    # Phase 4 D-13: reads only from density_summary (O(bins)), never re-aggregates variants.
    with get_connection() as con:
        if upload_id is None:
            # SUM across all uploads — distinct observations per upload.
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


def storage_stats() -> dict[str, Any]:
    with get_connection() as con:
        upload_count = con.execute("SELECT count(*) FROM uploads").fetchone()[0]
        variant_count = con.execute("SELECT count(*) FROM variants").fetchone()[0]
        high_impact_count = con.execute(
            "SELECT count(*) FROM variants WHERE is_high_impact = true"
        ).fetchone()[0]

    size_mb = DB_PATH.stat().st_size / (1024 * 1024) if DB_PATH.exists() else 0
    return {
        "database_path": str(DB_PATH),
        "database_size_mb": round(size_mb, 3),
        "upload_count": upload_count,
        "variant_count": variant_count,
        "high_impact_count": high_impact_count,
    }
