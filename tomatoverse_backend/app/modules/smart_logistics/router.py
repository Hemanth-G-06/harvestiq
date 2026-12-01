from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.core.auth import require_roles
from app.modules.smart_logistics.service import (
    add_transport_option,
    create_transport_request,
    estimate_transport_cost,
    export_sales_and_deliveries_csv,
    find_shared_delivery_matches,
    list_sales,
    list_transport_options,
    list_transport_requests,
    record_completed_sale,
    transition_transport_status,
)
from app.schemas.models import (
    CompletedSaleCreate,
    TransportOptionCreateRequest,
    TransportRequestCreate,
    TransportStatusUpdate,
)

router = APIRouter(prefix="/smart-logistics", tags=["SmartLogistics"])


@router.get("/options")
async def api_list_transport_options(_: Dict[str, Any] = Depends(require_roles("farmer", "admin"))) -> Dict[str, Any]:
    return {"success": True, "options": list_transport_options()}


@router.post("/options")
async def api_add_transport_option(
    payload: TransportOptionCreateRequest,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        opt = add_transport_option(payload, uid=user["uid"])
        return {"success": True, "option": opt}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/cost-estimate")
async def api_cost_estimate(
    distance_km: float = Query(..., gt=0.0, le=1000.0),
    vehicle_id: Optional[str] = Query(default=None),
    _: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    vehicle = None
    if vehicle_id:
        opts = list_transport_options()
        vehicle = next((o for o in opts if o["vehicle_id"] == vehicle_id), None)
        if not vehicle:
            raise HTTPException(status_code=404, detail="Selected vehicle option not found")
    return {"success": True, "estimate": estimate_transport_cost(distance_km, vehicle)}


@router.get("/requests")
async def api_list_requests(user: Dict[str, Any] = Depends(require_roles("farmer", "admin"))) -> Dict[str, Any]:
    return {"success": True, "requests": list_transport_requests(uid=user["uid"], role=user["role"])}


@router.post("/requests")
async def api_create_request(
    payload: TransportRequestCreate,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        req = create_transport_request(payload, uid=user["uid"], role=user["role"])
        return {"success": True, "request": req}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/requests/{request_id}/status")
async def api_update_request_status(
    request_id: str,
    payload: TransportStatusUpdate,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        req = transition_transport_status(request_id, payload, uid=user["uid"], role=user["role"])
        return {"success": True, "request": req}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/shared-matches")
async def api_shared_matches(_: Dict[str, Any] = Depends(require_roles("farmer", "admin"))) -> Dict[str, Any]:
    return {"success": True, **find_shared_delivery_matches()}


@router.get("/sales")
async def api_list_sales(
    q: Optional[str] = Query(default=None),
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    rows = list_sales(uid=user["uid"], role=user["role"], q=q)
    return {"success": True, "sales": rows, "count": len(rows)}


@router.post("/sales")
async def api_record_sale(
    payload: CompletedSaleCreate,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        res = record_completed_sale(payload, uid=user["uid"], role=user["role"])
        return {"success": True, **res}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/export/csv")
async def api_export_csv(user: Dict[str, Any] = Depends(require_roles("farmer", "admin"))) -> Response:
    csv_text = export_sales_and_deliveries_csv(uid=user["uid"], role=user["role"])
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="harvestiq_logistics_sales_{user["uid"]}.csv"'},
    )
