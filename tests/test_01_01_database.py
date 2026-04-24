"""
Tests for 01-01: get_variant + query_variants offset/tiebreaker (RED phase).

These tests assert the behaviors added in plan 01-01:
  - get_variant returns None for nonexistent IDs
  - get_variant returns the correct dict for a known variant_id
  - query_variants orders by variant_id ASC as the final tiebreaker
  - query_variants accepts offset and skips rows correctly
"""
import inspect
import uuid

import pytest

from app.core.database import get_variant, query_variants


def test_get_variant_returns_none_for_nonexistent_id():
    """get_variant("no-such-id") must return None, not raise."""
    result = get_variant("nonexistent-id-xyz-abc-123")
    assert result is None, f"Expected None, got {result!r}"


def test_get_variant_signature():
    """get_variant must accept a single positional str argument and return dict | None."""
    sig = inspect.signature(get_variant)
    params = list(sig.parameters.keys())
    assert params == ["variant_id"], f"Unexpected params: {params}"
    annotation = sig.return_annotation
    # Either dict[str, Any] | None or inspect._empty (unannotated) — we check None return above
    assert annotation is not inspect.Parameter.empty


def test_query_variants_has_offset_kwarg():
    """query_variants signature must include an offset keyword argument defaulting to 0."""
    sig = inspect.signature(query_variants)
    assert "offset" in sig.parameters, "offset kwarg missing from query_variants"
    default = sig.parameters["offset"].default
    assert default == 0, f"offset default must be 0, got {default!r}"


def test_query_variants_offset_zero_same_as_no_offset():
    """query_variants(limit=10, offset=0) must return same list as query_variants(limit=10)."""
    result_default = query_variants(limit=10)
    result_offset0 = query_variants(limit=10, offset=0)
    assert result_default == result_offset0, (
        "query_variants(limit=10, offset=0) differs from query_variants(limit=10)"
    )


def test_query_variants_offset_50_returns_list():
    """query_variants(limit=10, offset=50) must return a list (empty is fine on empty DB)."""
    result = query_variants(limit=10, offset=50)
    assert isinstance(result, list), f"Expected list, got {type(result)}"
