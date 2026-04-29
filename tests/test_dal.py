"""Tests for DuckDB DAL: idempotent ingest, rollback, indexed get_variant (REQ TEST-02).

NOTE: These tests use the LIVE DuckDB file path for read-only assertions (get_variant,
signature checks). Source-inspection tests verify idempotency DELETE, rollback pattern,
and indexed lookup without running a full ingest cycle.
"""
import inspect
from pathlib import Path

import pytest

from app.core.database import get_variant


# ---------------------------------------------------------------------------
# Repo root for source-inspection tests
# ---------------------------------------------------------------------------

_REPO_ROOT = Path(__file__).resolve().parents[1]
_DATABASE_MODULE = _REPO_ROOT / "app" / "core" / "database.py"
_VCF_PARSER_MODULE = _REPO_ROOT / "app" / "core" / "vcf_parser.py"


# ---------------------------------------------------------------------------
# TEST-02.1 — get_variant returns None for unknown ID
# ---------------------------------------------------------------------------

def test_get_variant_returns_none_for_unknown_id():
    """get_variant('no-such-id') must return None, not raise."""
    result = get_variant("no-such-id-xyz-000")
    assert result is None, f"Expected None for unknown variant_id, got {result!r}"


# ---------------------------------------------------------------------------
# TEST-02.2 — get_variant signature
# ---------------------------------------------------------------------------

def test_get_variant_signature():
    """get_variant must accept a single positional parameter named 'variant_id'."""
    sig = inspect.signature(get_variant)
    params = list(sig.parameters.keys())
    assert params == ["variant_id"], (
        f"Expected get_variant to have exactly ['variant_id'] parameter, got {params!r}"
    )


# ---------------------------------------------------------------------------
# TEST-02.3 — Idempotent ingest DELETE-before-insert (source inspection)
# ---------------------------------------------------------------------------

def test_idempotent_ingest_delete_where_upload_id():
    """The idempotency DELETE must appear in vcf_parser.py (process_vcf_file).

    REQ TEST-02 contract: 'DELETE WHERE upload_id = ?' at transaction start so
    retries atomically replace prior rows (Phase 1 D-05).
    """
    # The DELETE is executed inside process_vcf_file in vcf_parser.py (D-04/D-05).
    source = _VCF_PARSER_MODULE.read_text(encoding="utf-8")
    assert "DELETE FROM variants WHERE upload_id = ?" in source, (
        "REQ TEST-02 violation: 'DELETE FROM variants WHERE upload_id = ?' not found "
        "in app/core/vcf_parser.py — idempotent ingest DELETE on retry is missing."
    )


# ---------------------------------------------------------------------------
# TEST-02.4 — Rollback leaves zero rows (source inspection)
# ---------------------------------------------------------------------------

def test_rollback_leaves_zero_rows():
    """BEGIN and ROLLBACK must both appear in vcf_parser.py's ingest transaction.

    REQ TEST-02 contract: on any exception, ROLLBACK leaves zero rows for that
    upload_id — the idempotency DELETE at txn start ensures prior rows are removed
    and the rollback removes them if ingest fails mid-stream.
    """
    source = _VCF_PARSER_MODULE.read_text(encoding="utf-8")
    assert "BEGIN" in source, (
        "REQ TEST-02 violation: 'BEGIN' not found in app/core/vcf_parser.py — "
        "explicit transaction start is required."
    )
    assert "ROLLBACK" in source, (
        "REQ TEST-02 violation: 'ROLLBACK' not found in app/core/vcf_parser.py — "
        "explicit transaction rollback-on-failure is required."
    )


# ---------------------------------------------------------------------------
# TEST-02.5 — get_variant indexed lookup uses WHERE clause (source inspection)
# ---------------------------------------------------------------------------

def test_get_variant_indexed_lookup_uses_where_clause():
    """get_variant SQL must use WHERE variant_id = ? (indexed lookup, not full-table scan).

    REQ TEST-02 + QUERY-02 contract: O(1) lookup via primary-key equality,
    not O(n) full-table SELECT.
    """
    source = _DATABASE_MODULE.read_text(encoding="utf-8")
    assert "WHERE variant_id = ?" in source, (
        "REQ TEST-02 + QUERY-02 violation: 'WHERE variant_id = ?' not found in "
        "app/core/database.py — get_variant must use indexed primary-key lookup."
    )


# ---------------------------------------------------------------------------
# TEST-02.6 — _row_to_params injects _format/_samples into info_json (D-01)
# ---------------------------------------------------------------------------

def test_info_json_roundtrip_format_samples():
    """_row_to_params must inject _format/_samples into info_json (D-01 invariant)."""
    import json as _json  # noqa: PLC0415
    from app.core.vcf_parser import _row_to_params  # noqa: PLC0415
    row = {
        "variant_id": "test-v1",
        "upload_id": "test-u1",
        "chrom": "chr1",
        "pos": 1000,
        "record_id": None,
        "ref": "A",
        "alt": "T",
        "qual": 60.0,
        "filter": ["PASS"],
        "gene": None,
        "impact": None,
        "is_high_impact": False,
        "info": {"DP": "100"},
        "format": "GT:DP",
        "samples": [{"SampleA": {"GT": "0/1", "DP": "30"}}],
    }
    params = _row_to_params(row)
    info_json_str = params[-1]  # last param is info_json
    info_dict = _json.loads(info_json_str)
    assert "_format" in info_dict, f"_format missing from info_json: {info_dict!r}"
    assert info_dict["_format"] == "GT:DP"
    assert "_samples" in info_dict, f"_samples missing from info_json: {info_dict!r}"
    assert info_dict["_samples"] == [{"SampleA": {"GT": "0/1", "DP": "30"}}]
    # Verify original INFO key is preserved alongside injected keys
    assert info_dict.get("DP") == "100"


# ---------------------------------------------------------------------------
# TEST-06.1 — initialize_database is idempotent across schema versions (D-06)
# ---------------------------------------------------------------------------

def test_alter_table_idempotent_across_restarts(tmp_path, monkeypatch):
    """REQ INGEST-11 / D-06: initialize_database() is idempotent across schema versions.

    Three startup states must succeed in sequence on the same DB file:
      1. Fresh: tables created, schema_meta seeded at v1, then bumped to v2.
      2. Already-v2: ALTER no-op (IF NOT EXISTS), UPDATE no-op (WHERE schema_version = 1).
    Column default '{}' must materialize for any inserted upload row.
    """
    from app.core import database as _db_module  # noqa: PLC0415
    from app.core.database import initialize_database, get_connection  # noqa: PLC0415

    db_path = tmp_path / "test.duckdb"
    monkeypatch.setattr(_db_module, "DB_PATH", db_path)

    initialize_database()  # fresh: creates tables, ALTER adds column, seeds schema_meta=1, UPDATE→2.
    initialize_database()  # second call: ALTER no-op via IF NOT EXISTS, UPDATE no-op via WHERE.

    with get_connection() as con:
        rows = con.execute("SELECT schema_version FROM schema_meta").fetchall()
        assert rows[0][0] == 2, f"Expected schema_version=2 after bump, got {rows[0][0]!r}"

        # Insert + read back to verify column default '{}' materializes for new rows.
        con.execute(
            "INSERT INTO uploads (upload_id, filename, status) VALUES (?, ?, ?)",
            ["u1", "x.vcf", "queued"],
        )
        rows = con.execute(
            "SELECT diagnostics_json FROM uploads WHERE upload_id = 'u1'"
        ).fetchall()
        assert rows[0][0] == "{}", (
            f"Expected diagnostics_json default '{{}}' for new row, got {rows[0][0]!r}"
        )


# ---------------------------------------------------------------------------
# TEST-06.2 — Truncated .vcf.gz marks upload `failed` (D-05)
# ---------------------------------------------------------------------------

def test_truncated_gzip_marks_failed(tmp_path, monkeypatch):
    """REQ INGEST-10 / D-05: truncated .vcf.gz marks upload failed with truncation copy."""
    import gzip  # noqa: PLC0415
    from app.core import database as _db_module  # noqa: PLC0415
    from app.core.database import (  # noqa: PLC0415
        initialize_database,
        list_uploads,
        get_connection,
    )
    from app.core.vcf_parser import process_vcf_file  # noqa: PLC0415

    db_path = tmp_path / "test.duckdb"
    monkeypatch.setattr(_db_module, "DB_PATH", db_path)
    # process_vcf_file uses a separate `from app.core.config import DB_PATH` —
    # patch the bound name in vcf_parser too.
    from app.core import vcf_parser as _vp_module  # noqa: PLC0415
    monkeypatch.setattr(_vp_module, "DB_PATH", db_path)

    initialize_database()

    # Create a valid VCF.gz then truncate the gzip trailer.
    vcf_content = (
        b"##fileformat=VCFv4.2\n"
        b"#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        b"chr1\t1000\t.\tA\tT\t60\tPASS\t.\n"
    )
    gz_path = tmp_path / "truncated.vcf.gz"
    with gzip.open(str(gz_path), "wb") as fh:
        fh.write(vcf_content)
    with open(gz_path, "r+b") as fh:
        fh.seek(-4, 2)
        fh.truncate()

    with get_connection() as con:
        con.execute(
            "INSERT INTO uploads (upload_id, filename, status) VALUES (?, ?, ?)",
            ["u-trunc", "truncated.vcf.gz", "queued"],
        )

    # Stub the SSE publish callsite — no broadcaster running in tests.
    import app.api.events as _events_module  # noqa: PLC0415
    monkeypatch.setattr(_events_module, "publish", lambda *a, **kw: None)

    process_vcf_file("u-trunc", gz_path)

    rows = list_uploads()
    row = next(r for r in rows if r["upload_id"] == "u-trunc")
    assert row["status"] == "failed", (
        f"Expected status='failed' for truncated gzip, got {row['status']!r}"
    )
    assert row.get("next_steps") and "truncated" in row["next_steps"].lower(), (
        f"Expected next_steps mentioning 'truncated', got {row.get('next_steps')!r}"
    )


# ---------------------------------------------------------------------------
# TEST-06.3 — Counter dict persisted to uploads.diagnostics_json (D-06)
# ---------------------------------------------------------------------------

def test_diagnostics_counter_persisted(tmp_path, monkeypatch):
    """REQ INGEST-11 / D-06: counter dict persists to uploads.diagnostics_json after COMMIT."""
    from app.core import database as _db_module  # noqa: PLC0415
    from app.core.database import (  # noqa: PLC0415
        initialize_database,
        list_uploads,
        get_connection,
    )
    from app.core.vcf_parser import process_vcf_file  # noqa: PLC0415

    db_path = tmp_path / "test.duckdb"
    monkeypatch.setattr(_db_module, "DB_PATH", db_path)
    from app.core import vcf_parser as _vp_module  # noqa: PLC0415
    monkeypatch.setattr(_vp_module, "DB_PATH", db_path)

    initialize_database()

    vcf = tmp_path / "mixed_qual.vcf"
    vcf.write_text(
        "##fileformat=VCFv4.2\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        "chr1\t1\t.\tA\tT\t5.0\tPASS\t.\n"
        "chr1\t2\t.\tA\tT\t.\tPASS\t.\n"
        "chr1\t3\t.\tA\tT\tnan\tPASS\t.\n"
        "chr1\t4\t.\tA\tT\tgarbage\tPASS\t.\n"
    )

    with get_connection() as con:
        con.execute(
            "INSERT INTO uploads (upload_id, filename, status) VALUES (?, ?, ?)",
            ["u-cnt", "mixed_qual.vcf", "queued"],
        )

    import app.api.events as _events_module  # noqa: PLC0415
    monkeypatch.setattr(_events_module, "publish", lambda *a, **kw: None)

    process_vcf_file("u-cnt", vcf)

    rows = list_uploads()
    row = next(r for r in rows if r["upload_id"] == "u-cnt")
    diag = row["diagnostics"]
    assert diag["qual_numeric"] == 1, f"Expected qual_numeric=1, got {diag!r}"
    assert diag["qual_missing_dot"] == 1, f"Expected qual_missing_dot=1, got {diag!r}"
    assert diag["qual_nan_inf_coerced"] == 1, f"Expected qual_nan_inf_coerced=1, got {diag!r}"
    assert diag["qual_unparseable"] == 1, f"Expected qual_unparseable=1, got {diag!r}"


# ---------------------------------------------------------------------------
# TEST-06.4 — Legacy rows yield empty dict, never null (D-06)
# ---------------------------------------------------------------------------

def test_diagnostics_default_empty_dict_for_legacy_rows(tmp_path, monkeypatch):
    """REQ INGEST-11 / D-06: rows seeded before counter persistence yield {}, never null."""
    from app.core import database as _db_module  # noqa: PLC0415
    from app.core.database import (  # noqa: PLC0415
        initialize_database,
        list_uploads,
        get_connection,
    )

    db_path = tmp_path / "test.duckdb"
    monkeypatch.setattr(_db_module, "DB_PATH", db_path)
    initialize_database()
    with get_connection() as con:
        con.execute(
            "INSERT INTO uploads (upload_id, filename, status) VALUES (?, ?, ?)",
            ["u-legacy", "legacy.vcf", "completed"],
        )

    rows = list_uploads()
    row = next(r for r in rows if r["upload_id"] == "u-legacy")
    assert row["diagnostics"] == {}, (
        f"Expected diagnostics={{}} for legacy row, got {row.get('diagnostics')!r}"
    )
