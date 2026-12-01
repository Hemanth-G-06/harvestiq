from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile

from app.core.auth import require_roles
from app.core.config import settings
from app.db.database import get_db
from app.modules.harvest_vision.qr_service import extract_batch_id_from_scan
from app.modules.harvest_vision.service import (
    apply_manual_grade,
    get_batch_detail,
    list_batches,
    process_batch_image_upload,
    publish_batch_for_buyers,
    register_batch,
    update_batch,
)
from app.schemas.models import BatchCreateRequest, BatchPublishRequest, BatchUpdateRequest, ManualGradeRequest

router = APIRouter(prefix="/harvest-vision", tags=["HarvestVision"])


@router.get("/batches")
async def api_list_batches(
    q: Optional[str] = Query(default=None),
    variety: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    harvest_date: Optional[str] = Query(default=None),
    grade: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    rows = list_batches(
        uid=user["uid"],
        role=user["role"],
        q=q,
        variety=variety,
        location=location,
        harvest_date=harvest_date,
        grade=grade,
        status=status,
    )
    return {"success": True, "batches": rows, "count": len(rows)}


@router.post("/batches")
async def api_register_batch(
    payload: BatchCreateRequest,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        detail = register_batch(payload, uid=user["uid"])
        return {"success": True, **detail}
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/batches/{batch_id}")
async def api_get_batch(
    batch_id: str,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        detail = get_batch_detail(batch_id, uid=user["uid"], role=user["role"])
        return {"success": True, **detail}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.patch("/batches/{batch_id}")
async def api_update_batch(
    batch_id: str,
    payload: BatchUpdateRequest,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        detail = update_batch(batch_id, payload, uid=user["uid"], role=user["role"])
        return {"success": True, **detail}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/batches/{batch_id}/publish")
async def api_publish_batch(
    batch_id: str,
    payload: BatchPublishRequest,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        detail = publish_batch_for_buyers(
            batch_id=batch_id,
            published=payload.published,
            published_quantity_kg=payload.published_quantity_kg,
            asking_price_per_kg_inr=payload.asking_price_per_kg_inr,
            uid=user["uid"],
            role=user["role"],
        )
        return {"success": True, **detail}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/batches/{batch_id}/images")
async def api_upload_batch_image(
    batch_id: str,
    file: UploadFile = File(...),
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    file_bytes = await file.read()
    try:
        res = process_batch_image_upload(
            batch_id=batch_id,
            filename=file.filename or "upload.jpg",
            content_type=file.content_type or "application/octet-stream",
            file_bytes=file_bytes,
            uid=user["uid"],
            role=user["role"],
        )
        return {"success": True, **res}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/batches/{batch_id}/manual-grade")
async def api_manual_grade(
    batch_id: str,
    payload: ManualGradeRequest,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        detail = apply_manual_grade(batch_id, payload, uid=user["uid"], role=user["role"])
        return {"success": True, **detail}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/batches/{batch_id}/qr")
async def api_get_batch_qr(
    batch_id: str,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        detail = get_batch_detail(batch_id, uid=user["uid"], role=user["role"])
        return {"success": True, "batch": detail["batch"], "qr": detail["qr"]}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/scan")
async def api_scan_qr(
    code: str = Query(..., min_length=3),
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    batch_id = extract_batch_id_from_scan(code)
    if not batch_id:
        raise HTTPException(status_code=400, detail="Invalid QR code or Batch ID")
    try:
        detail = get_batch_detail(batch_id, uid=user["uid"], role=user["role"])
        return {"success": True, **detail}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found") from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/images/{image_id}")
async def api_serve_batch_image(
    image_id: str,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Response:
    db = get_db()
    row = db.query_one("SELECT uid, file_path, content_type FROM batch_images WHERE image_id = ?", (image_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Image not found")
    if user["role"] != "admin" and row["uid"] != user["uid"]:
        raise HTTPException(status_code=403, detail="Access denied")
    full_path = settings.UPLOAD_DIR / Path(row["file_path"])
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="Image file missing on disk")
    return Response(content=full_path.read_bytes(), media_type=row["content_type"])
