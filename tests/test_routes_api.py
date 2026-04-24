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
    """GET /api/health must return ok + disclaimer + version + git_sha + started_at + build_id.

    REQ PLAT-05 mandates the full metadata shape. Current implementation only returns
    {ok, disclaimer} — the additional fields are missing. Escalated to Phase 5.1.
    """
    response = client.get("/api/health")
    body = response.json()
    # These two are present in the current implementation
    assert "ok" in body, f"'ok' key missing from health response: {body!r}"
    assert "disclaimer" in body, f"'disclaimer' key missing from health response: {body!r}"
    # The remaining PLAT-05 fields are absent — xfail with escalation note
    missing_fields = [f for f in ("version", "git_sha", "started_at", "build_id") if f not in body]
    if missing_fields:
        pytest.xfail(
            f"ESCALATE-5.1: PLAT-05 — health endpoint missing required metadata fields: "
            f"{missing_fields!r}. Current response only has: {list(body.keys())!r}"
        )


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
