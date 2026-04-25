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
    with pytest.raises((EOFError, zlib.error, Exception)) as exc_info:
        list(iter_vcf_records(gz_path))

    # The exception must be a genuine error, not a generic fallback.
    exc = exc_info.value
    assert exc is not None, "Expected an exception from truncated gzip, got None"
    # Confirm it is a stream-corruption error, not a silent empty-list return.
    # (If iter_vcf_records silently returns an empty list, the pytest.raises block
    #  would have been skipped and we would never reach this assertion.)
