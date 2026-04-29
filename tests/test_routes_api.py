"""Tests for API routes via FastAPI TestClient (REQ TEST-03).

Covers: upload happy path, 413 size-limit, explain happy-path (mocked LiteLLM),
explain 404 on unknown variant_id, health metadata shape.

LiteLLM is mocked via unittest.mock.patch — no live Ollama required.

Lifespan note: The TestClient wraps the lifespan context manager by default.
initialize_database() runs against the real DB at app/data/helixarchive.duckdb
(which is compatible with the installed DuckDB version). The lifespan DB calls
(reconcile, verify, sweep) are safe read/status-update operations that do not
corrupt test data.

Mock namespace note: routes.py uses 'from app.core.upload import copy_with_size_cap'
and 'from app.core.database import get_variant' — so mocks must target
'app.api.routes.copy_with_size_cap' and 'app.api.routes.get_variant', NOT the
source-module paths (standard Python mock "patch where it is used" rule).
"""
import io
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Module-level client fixture — starts lifespan once for the module.
# submit_ingest_job is mocked to prevent background ingest side-effects.
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def client():
    """Provide a TestClient with lifespan active.

    submit_ingest_job is patched for the entire module scope so upload tests
    do not trigger actual DuckDB writes or file-system operations beyond the
    copy_with_size_cap disk write (which is also mocked in upload tests).
    """
    import main as main_module  # noqa: PLC0415
    with patch("app.core.jobs.submit_ingest_job"):
        with TestClient(main_module.app) as c:
            yield c


# ---------------------------------------------------------------------------
# Minimal VCF content for upload fixture construction
# ---------------------------------------------------------------------------

_MINIMAL_VCF = (
    b"##fileformat=VCFv4.2\n"
    b"#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
    b"chr1\t1000\t.\tA\tT\t60\tPASS\t.\n"
)


# ---------------------------------------------------------------------------
# TEST-03.1 — Health endpoint returns ok
# ---------------------------------------------------------------------------

def test_health_endpoint_returns_ok(client):
    """GET /api/health must return 200 with ok=True."""
    response = client.get("/api/health")
    assert response.status_code == 200, (
        f"Expected 200 from /api/health, got {response.status_code}"
    )
    body = response.json()
    assert body.get("ok") is True, f"Expected ok=True in health response, got {body!r}"


# ---------------------------------------------------------------------------
# TEST-03.2 — Health metadata shape (PLAT-05)
# ---------------------------------------------------------------------------

def test_health_metadata_shape(client):
    """GET /api/health must return 6-field shape per REQ PLAT-05."""
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    required_fields = ("ok", "disclaimer", "version", "git_sha", "started_at", "build_id")
    missing_fields = [f for f in required_fields if f not in body]
    assert not missing_fields, f"Health response missing fields: {missing_fields!r}"
    assert body["ok"] is True
    assert isinstance(body["version"], str) and len(body["version"]) > 0
    assert isinstance(body["git_sha"], str) and len(body["git_sha"]) > 0
    assert isinstance(body["started_at"], str) and len(body["started_at"]) > 0
    assert isinstance(body["build_id"], str) and len(body["build_id"]) > 0


# ---------------------------------------------------------------------------
# TEST-03.3 — Upload happy path
# ---------------------------------------------------------------------------

def test_upload_happy_path(client):
    """POST /api/uploads with a minimal VCF must return 200 with an upload_id key."""
    # Patch copy_with_size_cap in routes' namespace — routes uses
    # 'from app.core.upload import copy_with_size_cap' so the bound name lives
    # in app.api.routes, not app.core.upload.
    with patch("app.core.jobs.submit_ingest_job"):
        with patch("app.api.routes.copy_with_size_cap", return_value=len(_MINIMAL_VCF)):
            response = client.post(
                "/api/uploads",
                files={"file": ("sample.vcf", io.BytesIO(_MINIMAL_VCF), "application/octet-stream")},
            )
    assert response.status_code == 200, (
        f"Expected 200 from POST /api/uploads, got {response.status_code}: {response.text!r}"
    )
    body = response.json()
    assert "upload_id" in body, f"Expected 'upload_id' key in upload response, got {body!r}"
    assert isinstance(body["upload_id"], str), (
        f"Expected upload_id to be a string, got {body['upload_id']!r}"
    )


# ---------------------------------------------------------------------------
# TEST-03.4 — Upload 413 on size cap exceeded
# ---------------------------------------------------------------------------

def test_upload_413_on_size_cap(client):
    """POST /api/uploads must return 413 when copy_with_size_cap raises UploadSizeCapExceeded."""
    from app.core.upload import UploadSizeCapExceeded  # noqa: PLC0415

    # Patch in routes' namespace — routes does 'from app.core.upload import copy_with_size_cap'
    with patch("app.api.routes.copy_with_size_cap", side_effect=UploadSizeCapExceeded("too large")):
        response = client.post(
            "/api/uploads",
            files={"file": ("sample.vcf", io.BytesIO(b"dummy"), "application/octet-stream")},
        )
    assert response.status_code == 413, (
        f"Expected 413 when upload exceeds size cap, got {response.status_code}: {response.text!r}"
    )
    detail = response.json().get("detail", "")
    assert isinstance(detail, str) and len(detail) > 0, (
        f"Expected non-empty 'detail' string in 413 response, got {response.json()!r}"
    )


# ---------------------------------------------------------------------------
# TEST-03.5 — Explain 404 on unknown variant
# ---------------------------------------------------------------------------

@patch("litellm.completion")
def test_explain_404_on_unknown_variant(mock_completion, client):
    """POST /api/variants/{id}/explain must return 404 for an unknown variant_id.

    LiteLLM must NOT be called when the variant is not found.
    """
    response = client.post("/api/variants/nonexistent-uuid-xyz-000/explain")
    assert response.status_code == 404, (
        f"Expected 404 for unknown variant, got {response.status_code}: {response.text!r}"
    )
    mock_completion.assert_not_called()


# ---------------------------------------------------------------------------
# TEST-03.6 — Explain happy path (mocked LLM)
# ---------------------------------------------------------------------------

@patch("litellm.completion")
def test_explain_happy_path_mocked_llm(mock_completion, client):
    """POST /api/variants/{id}/explain must return 200 with an 'explanation' key.

    get_variant is mocked in routes' namespace to return a synthetic variant dict
    so no real DB row is required. litellm.completion is mocked to return a benign
    explanation without any live Ollama connection.
    """
    synthetic_variant = {
        "variant_id": "test-variant-uuid-001",
        "upload_id": "test-upload-uuid-001",
        "chrom": "chr1",
        "pos": 1000,
        "record_id": None,
        "ref": "A",
        "alt": "T",
        "qual": 60.0,
        "filter": "PASS",
        "gene": "BRCA1",
        "impact": "MODERATE",
        "is_high_impact": False,
        "info_json": "{}",
    }
    mock_completion.return_value = {
        "choices": [
            {
                "message": {
                    "content": "This variant is associated with research interest."
                }
            }
        ]
    }

    # Patch get_variant in routes' namespace — routes uses
    # 'from app.core.database import get_variant'
    with patch("app.api.routes.get_variant", return_value=synthetic_variant):
        response = client.post(
            "/api/variants/test-variant-uuid-001/explain"
        )

    assert response.status_code == 200, (
        f"Expected 200 from explain endpoint, got {response.status_code}: {response.text!r}"
    )
    body = response.json()
    assert "explanation" in body, f"Expected 'explanation' key in explain response, got {body!r}"
    assert isinstance(body["explanation"], str) and len(body["explanation"]) > 0, (
        f"Expected non-empty explanation string, got {body['explanation']!r}"
    )


# ---------------------------------------------------------------------------
# TEST-06.5 — /api/diagnostics surfaces per-upload counter dict (D-06 / UI-06)
# ---------------------------------------------------------------------------

def test_diagnostics_includes_counters(client):
    """REQ INGEST-11 / UI-06 backend: /api/diagnostics returns uploads[*].diagnostics."""
    from app.core.database import get_connection  # noqa: PLC0415

    # Seed an upload row with a known diagnostics_json blob using the live DB.
    # The existing schema_meta refuse-to-start path is unaffected.
    with get_connection() as con:
        # Clean up any stale row from a prior run before re-seeding.
        con.execute("DELETE FROM uploads WHERE upload_id = ?", ["u-api-counters"])
        con.execute(
            "INSERT INTO uploads (upload_id, filename, status, diagnostics_json) "
            "VALUES (?, ?, ?, ?)",
            ["u-api-counters", "x.vcf", "completed", '{"qual_numeric": 5}'],
        )

    try:
        resp = client.get("/api/diagnostics")
        assert resp.status_code == 200
        body = resp.json()
        upload = next(
            (u for u in body["uploads"] if u["upload_id"] == "u-api-counters"),
            None,
        )
        assert upload is not None, (
            f"Expected upload row 'u-api-counters' in /api/diagnostics, "
            f"got upload_ids={[u['upload_id'] for u in body['uploads']]!r}"
        )
        assert upload["diagnostics"] == {"qual_numeric": 5}, (
            f"Expected diagnostics={{'qual_numeric': 5}}, got {upload.get('diagnostics')!r}"
        )
    finally:
        with get_connection() as con:
            con.execute("DELETE FROM uploads WHERE upload_id = ?", ["u-api-counters"])
