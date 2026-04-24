"""Shared pytest fixtures for Phase 5 test suite."""
import importlib
import pytest


@pytest.fixture(autouse=True)
def reset_annotator_registry():
    """Clear and reload the annotator registry before each test.

    Prevents cross-test contamination when test functions define ad-hoc annotators
    via @register (Pitfall 1: Python module cache retains registry state across tests).
    """
    import app.core.annotators as _ann_module  # noqa: PLC0415
    _ann_module.ANNOTATORS.clear()
    importlib.reload(_ann_module)
    yield
    _ann_module.ANNOTATORS.clear()
