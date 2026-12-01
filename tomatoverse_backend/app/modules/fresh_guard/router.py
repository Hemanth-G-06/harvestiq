from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.auth import require_roles
from app.db.database import get_db, utc_now_iso
from app.modules.fresh_guard.risk_engine import get_user_thresholds
from app.modules.fresh_guard.service import (
    get_batch_freshguard_detail,
    get_freshguard_overview,
    link_device_to_batch,
    register_device,
    submit_manual_freshguard_reading,
    update_user_thresholds,
)
from app.schemas.models import (
    AlertThresholdUpdate,
    DeviceBatchLinkRequest,
    DeviceCreateRequest,
    ManualFreshGuardReading,
)
from app.services.sensor_bridge import bridge_state

router = APIRouter(prefix="/fresh-guard", tags=["FreshGuard"])


@router.get("/overview")
async def api_freshguard_overview(user: Dict[str, Any] = Depends(require_roles("farmer", "admin"))) -> Dict[str, Any]:
    data = get_freshguard_overview(user)
    return {
        "success": True,
        **data,
        "bridge_status": {
            "url": "http://localhost:5001",
            "connected": bridge_state.connected,
            "last_error": bridge_state.error,
            "last_payload": bridge_state.last_payload,
        },
    }


@router.get("/batches/{batch_id}")
async def api_freshguard_batch(
    batch_id: str,
    range: str = Query(default="24h", pattern="^(1h|6h|24h|7d|all)$"),
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        detail = get_batch_freshguard_detail(batch_id, user=user, time_range=range)
        return {"success": True, **detail}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/devices")
async def api_register_device(
    payload: DeviceCreateRequest,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    res = register_device(payload, uid=user["uid"])
    return {"success": True, **res}


@router.post("/links")
async def api_link_device(
    payload: DeviceBatchLinkRequest,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        link = link_device_to_batch(payload, uid=user["uid"], role=user["role"])
        return {"success": True, "link": link}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/readings/manual")
async def api_manual_reading(
    payload: ManualFreshGuardReading,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        res = submit_manual_freshguard_reading(payload, user=user)
        return {"success": True, **res}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/thresholds")
async def api_get_thresholds(user: Dict[str, Any] = Depends(require_roles("farmer", "admin"))) -> Dict[str, Any]:
    return {"success": True, "thresholds": get_user_thresholds(user["uid"])}


@router.put("/thresholds")
async def api_update_thresholds(
    payload: AlertThresholdUpdate,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    updated = update_user_thresholds(user["uid"], payload)
    return {"success": True, "thresholds": updated}


@router.post("/alerts/{alert_id}/ack")
async def api_ack_alert(
    alert_id: str,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    db = get_db()
    al = db.query_one("SELECT * FROM alerts WHERE alert_id = ?", (alert_id,))
    if not al:
        raise HTTPException(status_code=404, detail="Alert not found")
    if user["role"] != "admin" and al["uid"] != user["uid"]:
        raise HTTPException(status_code=403, detail="Access denied")
    db.execute(
        "UPDATE alerts SET acknowledged = 1, acknowledged_by = ?, acknowledged_at = ? WHERE alert_id = ?",
        (user["uid"], utc_now_iso(), alert_id),
    )
    updated = db.query_one("SELECT * FROM alerts WHERE alert_id = ?", (alert_id,))
    if updated:
        updated["acknowledged"] = bool(updated["acknowledged"])
    return {"success": True, "alert": updated}
