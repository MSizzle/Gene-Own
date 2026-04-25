import uuid
from pathlib import Path
from typing import Any

import anyio
from fastapi import APIRouter, File, HTTPException, UploadFile

from app.core.ai import explain_variant, ollama_status
from app.core.build_info import VERSION, GIT_SHA, STARTED_AT, BUILD_ID
from app.core.config import MAX_UPLOAD_BYTES, RESEARCH_DISCLAIMER, UPLOAD_DIR, ensure_local_storage
from app.core.database import (
    create_upload,
    get_upload,
    get_variant,
    list_uploads,
    query_variants,
    storage_stats,
    variant_density,
)
from app.core.jobs import submit_ingest_job
from app.core.upload import UploadSizeCapExceeded, copy_with_size_cap

_SIZE_CAP_MESSAGE = (
    "Upload exceeds 2 GB limit. Try compressing with `gzip your.vcf` to produce "
    "a `.vcf.gz` — gzip typically shrinks VCFs 3–5x."
)

router = APIRouter()


@router.get("/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "disclaimer": RESEARCH_DISCLAIMER,
        "version": VERSION,
        "git_sha": GIT_SHA,
        "started_at": STARTED_AT,
        "build_id": BUILD_ID,
    }


@router.post("/uploads")
async def upload_vcf(
    file: UploadFile = File(...),
) -> dict[str, Any]:
    # async def (not sync def) so submit_ingest_job runs on the event loop
    # thread — anyio's TaskGroup.start_soon calls asyncio.get_running_loop()
    # which raises RuntimeError in a worker thread. The blocking disk copy is
    # pushed to a worker thread via anyio.to_thread.run_sync to keep the event
    # loop responsive during multi-GB uploads.
    ensure_local_storage()
    if not file.filename:
        raise HTTPException(status_code=400, detail="A VCF filename is required.")
    if not (file.filename.endswith(".vcf") or file.filename.endswith(".vcf.gz")):
        raise HTTPException(status_code=400, detail="Upload a .vcf or .vcf.gz file.")

    if file.size is not None and file.size > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=_SIZE_CAP_MESSAGE)

    upload_id = str(uuid.uuid4())
    safe_name = Path(file.filename).name
    destination = UPLOAD_DIR / f"{upload_id}_{safe_name}"

    try:
        await anyio.to_thread.run_sync(
            copy_with_size_cap, file.file, destination, MAX_UPLOAD_BYTES,
        )
    except UploadSizeCapExceeded:
        raise HTTPException(status_code=413, detail=_SIZE_CAP_MESSAGE)

    create_upload(upload_id, safe_name)
    submit_ingest_job(upload_id, destination)
    return {"upload_id": upload_id, "filename": safe_name, "status": "queued"}


@router.get("/uploads")
def uploads() -> dict[str, Any]:
    return {"uploads": list_uploads()}


@router.get("/uploads/{upload_id}")
def upload_status(upload_id: str) -> dict[str, Any]:
    upload = get_upload(upload_id)
    if upload is None:
        raise HTTPException(status_code=404, detail="Upload not found.")
    return {"upload": upload}


@router.get("/variants")
def variants(
    upload_id: str | None = None,
    high_impact_only: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    if offset < 0:
        raise HTTPException(status_code=400, detail="offset must be >= 0.")
    return {
        "variants": query_variants(
            upload_id,
            high_impact_only=high_impact_only,
            limit=min(max(limit, 1), 500),
            offset=offset,
        )
    }


@router.get("/density")
def density(upload_id: str | None = None) -> dict[str, Any]:
    return {"density": variant_density(upload_id)}


@router.post("/variants/{variant_id}/explain")
def explain(variant_id: str) -> dict[str, Any]:
    row = get_variant(variant_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Variant not found.")

    try:
        result = explain_variant(row)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return result


@router.get("/diagnostics")
def diagnostics() -> dict[str, Any]:
    uploads = list_uploads()
    return {
        "ollama": ollama_status(),
        "storage": storage_stats(),
        "uploads": uploads,
        "errors": [
            {
                "upload_id": row["upload_id"],
                "filename": row["filename"],
                "what_went_wrong": row.get("error_message"),
                "next_steps": row.get("next_steps")
                or "No action needed. The latest processing state is informational.",
            }
            for row in uploads
            if row.get("status") == "failed"
        ],
    }
