"""
Tests for 01-01: /explain uses get_variant; /variants accepts offset (RED phase).

These tests assert the route behaviors added in plan 01-01:
  - /explain handler calls get_variant (not the O(500) scan)
  - /variants handler accepts offset query param
  - /variants rejects offset < 0 with HTTP 400
"""
import inspect

import pytest


def test_get_variant_imported_in_routes():
    """routes.py must import get_variant from app.core.database."""
    import app.api.routes as routes_module
    assert hasattr(routes_module, "get_variant"), (
        "get_variant not found in routes module namespace — import missing"
    )


def test_explain_handler_uses_get_variant_not_scan():
    """The old O(500) scan must be gone; get_variant must appear in /explain source."""
    import inspect
    import app.api.routes as routes_module
    source = inspect.getsource(routes_module.explain)
    assert "get_variant(variant_id)" in source, (
        "get_variant(variant_id) not found in explain handler source"
    )
    assert "query_variants(limit=500)" not in source, (
        "Old O(500) scan is still present in explain handler"
    )


def test_variants_handler_has_offset_param():
    """variants() handler must have an offset: int = 0 parameter."""
    import app.api.routes as routes_module
    sig = inspect.signature(routes_module.variants)
    assert "offset" in sig.parameters, "offset param missing from variants handler"
    default = sig.parameters["offset"].default
    assert default == 0, f"offset default must be 0, got {default!r}"


def test_variants_handler_rejects_negative_offset():
    """GET /api/variants?offset=-1 must return HTTP 400."""
    from fastapi.testclient import TestClient
    from main import create_app
    app = create_app()
    client = TestClient(app)
    response = client.get("/api/variants?offset=-1")
    assert response.status_code == 400, (
        f"Expected 400 for offset=-1, got {response.status_code}"
    )
    assert "offset" in response.json().get("detail", "").lower(), (
        f"400 detail should mention 'offset', got: {response.json()}"
    )


def test_variants_handler_offset_zero_ok():
    """GET /api/variants?offset=0 must return HTTP 200."""
    from fastapi.testclient import TestClient
    from main import create_app
    app = create_app()
    client = TestClient(app)
    response = client.get("/api/variants?offset=0")
    assert response.status_code == 200, (
        f"Expected 200 for offset=0, got {response.status_code}: {response.text}"
    )
    assert "variants" in response.json(), "Response missing 'variants' key"
