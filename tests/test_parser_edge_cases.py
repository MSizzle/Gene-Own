"""Tests for VCF parser edge cases (REQ TEST-01).

Covers: symbolic ALT (<DEL>, <INS>, <DUP>, <INV>), breakend ALT ([chr:pos[),
multi-sample FORMAT columns, QUAL=. / QUAL=nan / QUAL=inf, INFO flag-only keys,
truncated .vcf.gz stream.
"""
import gzip
import io
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_vcf_line(alt: str, qual: str = "60", info: str = ".") -> str:
    return f"chr1\t1000\t.\tA\t{alt}\t{qual}\tPASS\t{info}"


def _parse_line(line: str) -> dict:
    from app.core.vcf_parser import parse_vcf_line  # noqa: PLC0415
    return parse_vcf_line(line)


# ---------------------------------------------------------------------------
# TEST-01.1 — Symbolic ALT
# ---------------------------------------------------------------------------

def test_symbolic_alt_parsed():
    """ALT=<DEL> must be preserved verbatim, not dropped or None."""
    result = _parse_line(_make_vcf_line("<DEL>"))
    alts = result["alts"]
    assert alts == ["<DEL>"], f"Expected ['<DEL>'], got {alts!r}"


# ---------------------------------------------------------------------------
# TEST-01.2 — Breakend ALT
# ---------------------------------------------------------------------------

def test_breakend_alt_parsed():
    """ALT=[chr2:1000[A (breakend notation) must be preserved non-empty."""
    result = _parse_line(_make_vcf_line("[chr2:1000[A"))
    alts = result["alts"]
    assert alts, f"Expected non-empty alts list for breakend ALT, got {alts!r}"
    assert alts[0] != "", f"Expected non-empty string for breakend ALT, got {alts[0]!r}"


# ---------------------------------------------------------------------------
# TEST-01.3 — Multi-sample FORMAT
# ---------------------------------------------------------------------------

def test_multi_sample_format_preserved():
    """FORMAT + sample columns must be preserved as JSON-serializable structure."""
    from app.core.vcf_parser import parse_vcf_line  # noqa: PLC0415
    vcf_line = "chr1\t1000\t.\tA\tT\t60\tPASS\t.\tGT:DP\t0/1:30\t1/1:25\t0/0:42"
    sample_names = ["SampleA", "SampleB", "SampleC"]
    result = parse_vcf_line(vcf_line, sample_names=sample_names)
    assert result["format"] == "GT:DP", f"Expected format 'GT:DP', got {result.get('format')!r}"
    assert len(result["samples"]) == 3, f"Expected 3 samples, got {len(result['samples'])}"
    assert result["samples"][0] == {"SampleA": {"GT": "0/1", "DP": "30"}}
    assert result["samples"][1] == {"SampleB": {"GT": "1/1", "DP": "25"}}
    assert result["samples"][2] == {"SampleC": {"GT": "0/0", "DP": "42"}}


# ---------------------------------------------------------------------------
# TEST-01.4 — QUAL=.
# ---------------------------------------------------------------------------

def test_qual_missing_dot():
    """QUAL=. must parse to None, not crash."""
    result = _parse_line(_make_vcf_line("A", qual="."))
    assert result["qual"] is None, f"Expected None for QUAL='.', got {result['qual']!r}"


# ---------------------------------------------------------------------------
# TEST-01.5 — QUAL=nan
# ---------------------------------------------------------------------------

def test_qual_nan_coerced():
    """QUAL=nan must coerce to None — float('nan') is not JSON-serializable."""
    from app.core.vcf_parser import parse_qual  # noqa: PLC0415
    assert parse_qual("nan") is None, f"Expected None for QUAL='nan', got {parse_qual('nan')!r}"


# ---------------------------------------------------------------------------
# TEST-01.6 — QUAL=inf
# ---------------------------------------------------------------------------

def test_qual_inf_coerced():
    """QUAL=inf and QUAL=-inf must coerce to None — non-finite floats are not DuckDB DOUBLE valid."""
    from app.core.vcf_parser import parse_qual  # noqa: PLC0415
    assert parse_qual("inf") is None, f"Expected None for QUAL='inf', got {parse_qual('inf')!r}"
    assert parse_qual("-inf") is None, f"Expected None for QUAL='-inf', got {parse_qual('-inf')!r}"


def test_qual_neg_inf_coerced():
    """QUAL=-inf must coerce to None — symmetric with +inf coercion (D-04)."""
    from app.core.vcf_parser import parse_qual  # noqa: PLC0415
    assert parse_qual("-inf") is None, f"Expected None for QUAL='-inf', got {parse_qual('-inf')!r}"


# ---------------------------------------------------------------------------
# TEST-01.7 — INFO flag-only key
# ---------------------------------------------------------------------------

def test_info_flag_only_key():
    """INFO=DB (flag key with no =value) must be stored as True in the info dict."""
    result = _parse_line(_make_vcf_line("A", info="DB"))
    info = result["info"]
    assert "DB" in info, f"Expected 'DB' key in info dict, got {info!r}"
    assert info["DB"] is True, (
        f"Expected info['DB'] is True for flag-only key, got {info['DB']!r}"
    )


# ---------------------------------------------------------------------------
# TEST-01.8 — Truncated .vcf.gz
# ---------------------------------------------------------------------------

def test_truncated_gzip_raises_or_marks_failed(tmp_path: Path):
    """A truncated gzip file must raise (EOFError / zlib.error), not silently succeed."""
    from app.core.vcf_parser import iter_vcf_records  # noqa: PLC0415

    vcf_content = (
        b"##fileformat=VCFv4.2\n"
        b"#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        b"chr1\t1000\t.\tA\tT\t60\tPASS\t.\n"
    )
    gz_path = tmp_path / "truncated.vcf.gz"
    with gzip.open(str(gz_path), "wb") as fh:
        fh.write(vcf_content)

    # Remove last 4 bytes to corrupt the gzip end-of-stream marker.
    with open(gz_path, "r+b") as fh:
        fh.seek(-4, 2)
        fh.truncate()

    import zlib  # noqa: PLC0415
    # Phase 6 D-05: iter_vcf_records no longer raises on truncation — it yields a
    # `__truncated__` sentinel record. Run the iterator to exhaustion and assert
    # at least one sentinel was yielded (the previous Phase 5 RED contract was
    # "raises or marks failed"; Phase 6 D-05 strengthens to "marks failed via
    # sentinel — never raises in iter_vcf_records").
    records = list(iter_vcf_records(gz_path))
    truncated = [r for r in records if isinstance(r, dict) and r.get("__truncated__")]
    assert truncated, (
        f"Expected at least one __truncated__ sentinel from truncated gzip, "
        f"got records={records!r}"
    )


# ---------------------------------------------------------------------------
# Phase 6 D-01..D-04 — ALT classification + INFO header registry + flag-only
# ---------------------------------------------------------------------------

def test_symbolic_alt_classified():
    """REQ INGEST-06 / D-01: <DEL> ALT classifies as symbolic with span from INFO/END."""
    from app.core.vcf_parser import parse_vcf_line  # noqa: PLC0415
    line = "chr1\t1000\t.\tA\t<DEL>\t60\tPASS\tEND=2000"
    info_types = {"END": "Integer"}
    record = parse_vcf_line(line, info_types=info_types)
    assert record["_alt_class"] == "symbolic", (
        f"Expected _alt_class='symbolic' for <DEL>, got {record.get('_alt_class')!r}"
    )
    # _alt_span = END - pos = 2000 - 1000 = 1000
    assert record["_alt_span"] == 1000, (
        f"Expected _alt_span=1000 (END-pos), got {record.get('_alt_span')!r}"
    )


def test_breakend_classified():
    """REQ INGEST-06 / D-01: G[chr2:321682[ ALT classifies as breakend."""
    from app.core.vcf_parser import parse_vcf_line  # noqa: PLC0415
    line = "chr1\t1000\t.\tG\tG[chr2:321682[\t60\tPASS\t."
    record = parse_vcf_line(line)
    assert record["_alt_class"] == "breakend", (
        f"Expected _alt_class='breakend' for G[chr2:321682[, "
        f"got {record.get('_alt_class')!r}"
    )


def test_multiallelic_worst_class_wins():
    """REQ INGEST-06 / D-01: A→T,<DEL> classifies as symbolic (worst class wins)."""
    from app.core.vcf_parser import parse_vcf_line  # noqa: PLC0415
    line = "chr1\t1000\t.\tA\tT,<DEL>\t60\tPASS\t."
    record = parse_vcf_line(line)
    assert record["_alt_class"] == "symbolic", (
        f"Expected _alt_class='symbolic' (worst class wins), "
        f"got {record.get('_alt_class')!r}"
    )


def test_symbolic_span_from_end():
    """REQ INGEST-06 / D-02: <DEL> with INFO/END produces _alt_span = END - pos."""
    from app.core.vcf_parser import parse_vcf_line  # noqa: PLC0415
    line = "chr1\t100\t.\tA\t<DEL>\t60\tPASS\tEND=500"
    info_types = {"END": "Integer"}
    record = parse_vcf_line(line, info_types=info_types)
    assert record["_alt_span"] == 400, (
        f"Expected _alt_span=400 (500-100), got {record.get('_alt_span')!r}"
    )


def test_typed_info_via_header_registry():
    """REQ INGEST-09 / D-03: typed INFO Float coerced via header registry."""
    from app.core.vcf_parser import parse_vcf_line, parse_info_header  # noqa: PLC0415
    info_types = parse_info_header(
        ['##INFO=<ID=AF,Number=A,Type=Float,Description="Allele frequency">']
    )
    assert info_types == {"AF": "Float"}, (
        f"Expected info_types={{'AF': 'Float'}}, got {info_types!r}"
    )
    line = "chr1\t1000\t.\tA\tT\t60\tPASS\tAF=0.5"
    record = parse_vcf_line(line, info_types=info_types)
    assert record["info"]["AF"] == 0.5, (
        f"Expected info['AF'] == 0.5 (float), got {record['info']['AF']!r}"
    )
    assert isinstance(record["info"]["AF"], float), (
        f"Expected info['AF'] to be float, got {type(record['info']['AF']).__name__}"
    )


def test_flag_only_info_true():
    """REQ INGEST-08 / D-04: bare INFO key (no =) coerces to True."""
    from app.core.vcf_parser import parse_vcf_line  # noqa: PLC0415
    line = "chr1\t1000\t.\tA\tT\t60\tPASS\tDB;SOMATIC"
    record = parse_vcf_line(line)
    assert record["info"]["DB"] is True, (
        f"Expected info['DB'] is True (flag-only), got {record['info']['DB']!r}"
    )
    assert record["info"]["SOMATIC"] is True, (
        f"Expected info['SOMATIC'] is True (flag-only), got {record['info']['SOMATIC']!r}"
    )


def test_info_float_nan_filtered():
    """REQ INGEST-09 / D-03: Float type with non-finite value coerces to None (math.isfinite)."""
    from app.core.vcf_parser import parse_vcf_line  # noqa: PLC0415
    info_types = {"AF": "Float"}
    line = "chr1\t1000\t.\tA\tT\t60\tPASS\tAF=nan"
    record = parse_vcf_line(line, info_types=info_types)
    assert record["info"]["AF"] is None, (
        f"Expected info['AF'] is None (nan filtered via math.isfinite), "
        f"got {record['info']['AF']!r}"
    )
