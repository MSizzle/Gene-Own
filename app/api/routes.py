import shutil
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from app.core.ai import explain_variant, ollama_status
from app.core.config import RESEARCH_DISCLAIMER, UPLOAD_DIR, ensure_local_storage
from app.core.database import (
    create_upload,
    get_upload,
    get_variant,
    list_uploads,
    query_variants,
    storage_stats,
    variant_density,
)
from app.core.vcf_parser import process_vcf_file


router = APIRouter()


@router.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "disclaimer": RESEARCH_DISCLAIMER}


@router.post("/uploads")
def upload_vcf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
) -> dict[str, Any]:
    ensure_local_storage()
    if not file.filename:
        raise HTTPException(status_code=400, detail="A VCF filename is required.")
    if not (file.filename.endswith(".vcf") or file.filename.endswith(".vcf.gz")):
        raise HTTPException(status_code=400, detail="Upload a .vcf or .vcf.gz file.")

    upload_id = str(uuid.uuid4())
    safe_name = Path(file.filename).name
    destination = UPLOAD_DIR / f"{upload_id}_{safe_name}"

    with destination.open("wb") as handle:
        shutil.copyfileobj(file.file, handle)

    create_upload(upload_id, safe_name)
    background_tasks.add_task(process_vcf_file, upload_id, destination)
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
        explanation = explain_variant(row)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {"explanation": explanation, "disclaimer": RESEARCH_DISCLAIMER}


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
