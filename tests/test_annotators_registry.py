"""Tests for BaseAnnotator ABC, DefaultAnnotator, and annotator registry (REQ TEST-04).

Covers:
  - BaseAnnotator is abstract (cannot instantiate directly)
  - DefaultAnnotator.annotate() round-trip returns gene, impact, is_high_impact
  - @register('name') adds class to ANNOTATORS dict
  - get_annotator('name') returns instantiated BaseAnnotator
  - Duplicate @register raises ValueError("Annotator already registered: {name}")
  - get_annotator('unknown') raises KeyError with "Unknown annotator" message
"""
import inspect
from pathlib import Path

import pytest


_REPO_ROOT = Path(__file__).resolve().parents[1]
_ANNOTATORS_SRC = _REPO_ROOT / "app" / "core" / "annotators.py"


def test_annotators_module_defines_registry():
    """ANNOTATORS dict and register/get_annotator must be defined at module level in annotators.py."""
    source = _ANNOTATORS_SRC.read_text(encoding="utf-8")
    assert "ANNOTATORS: dict[str, type[" in source, (
        "ANNOTATORS module-level dict missing from app/core/annotators.py"
    )
    assert "def register(" in source, "register() decorator missing from app/core/annotators.py"
    assert "def get_annotator(" in source, "get_annotator() factory missing from app/core/annotators.py"


def test_base_annotator_is_abstract():
    """BaseAnnotator.annotate() is abstract — direct instantiation must raise TypeError."""
    from app.core.annotators import BaseAnnotator  # noqa: PLC0415
    with pytest.raises(TypeError):
        BaseAnnotator()  # type: ignore[abstract]


def test_default_annotator_roundtrip():
    """DefaultAnnotator.annotate() returns dict with gene, impact, is_high_impact keys."""
    from app.core.annotators import DefaultAnnotator  # noqa: PLC0415
    record = {
        "chrom": "1",
        "pos": 1000,
        "ref": "A",
        "alt": "T",
        "qual": 60,
        "filter": ["PASS"],
        "info": {"GENE": "BRCA1", "IMPACT": "HIGH"},
    }
    result = DefaultAnnotator().annotate(record)
    assert "gene" in result, f"Expected 'gene' key in result, got: {list(result.keys())}"
    assert "impact" in result, f"Expected 'impact' key in result, got: {list(result.keys())}"
    assert "is_high_impact" in result, f"Expected 'is_high_impact' key in result, got: {list(result.keys())}"
    assert result["gene"] == "BRCA1", f"Expected gene='BRCA1', got: {result['gene']!r}"
    assert result["is_high_impact"] is True, f"Expected is_high_impact=True for IMPACT=HIGH, got: {result['is_high_impact']}"


def test_register_adds_class_to_annotators():
    """@register('name') side-effects ANNOTATORS dict at import time."""
    from app.core.annotators import ANNOTATORS, BaseAnnotator, register  # noqa: PLC0415

    @register("test_reg_add")
    class MyAnnotator(BaseAnnotator):
        def annotate(self, record):
            return record

    assert "test_reg_add" in ANNOTATORS, (
        f"Expected 'test_reg_add' in ANNOTATORS after @register, found: {list(ANNOTATORS.keys())}"
    )
    assert ANNOTATORS["test_reg_add"] is MyAnnotator


def test_get_annotator_returns_instance():
    """get_annotator('default') returns an instantiated BaseAnnotator."""
    from app.core.annotators import BaseAnnotator, get_annotator  # noqa: PLC0415
    result = get_annotator("default")
    assert isinstance(result, BaseAnnotator), (
        f"Expected BaseAnnotator instance, got: {type(result)}"
    )


def test_duplicate_registration_raises():
    """Duplicate @register('name') raises ValueError with the name in the message (D-02)."""
    from app.core.annotators import BaseAnnotator, register  # noqa: PLC0415

    @register("dup_test")
    class AnnotatorA(BaseAnnotator):
        def annotate(self, record):
            return record

    with pytest.raises(ValueError, match="Annotator already registered: dup_test"):
        @register("dup_test")
        class AnnotatorB(BaseAnnotator):
            def annotate(self, record):
                return record


def test_get_annotator_unknown_raises_key_error_with_message():
    """get_annotator('no_such') raises KeyError with 'Unknown annotator' message listing known names (D-04)."""
    from app.core.annotators import get_annotator  # noqa: PLC0415
    with pytest.raises(KeyError, match="Unknown annotator"):
        get_annotator("no_such_annotator_xyz_123")
