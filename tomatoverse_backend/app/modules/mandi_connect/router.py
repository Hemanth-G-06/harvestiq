from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.auth import get_current_user, require_roles
from app.db.database import get_db
from app.modules.mandi_connect.service import (
    add_manual_price,
    calculate_net_return_comparison,
    get_price_history,
    list_buyers,
    list_mandis_and_prices,
    list_offers,
    register_buyer,
    submit_offer,
)
from app.schemas.models import (
    BuyerCreateRequest,
    ManualMarketPriceRequest,
    NetReturnCalcRequest,
    OfferCreateRequest,
)

router = APIRouter(prefix="/mandi-connect", tags=["MandiConnect"])


@router.get("/markets")
async def api_list_markets(
    location: Optional[str] = Query(default=None),
    market_id: Optional[str] = Query(default=None),
    grade: Optional[str] = Query(default=None),
    _: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    res = list_mandis_and_prices(location=location, market_id=market_id, grade=grade)
    return {"success": True, **res}


@router.get("/prices/history")
async def api_price_history(
    market_id: Optional[str] = Query(default=None),
    grade: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    rows = get_price_history(market_id=market_id, grade=grade, limit=limit)
    return {"success": True, "history": rows, "count": len(rows)}


@router.post("/prices/manual")
async def api_add_manual_price(
    payload: ManualMarketPriceRequest,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        price = add_manual_price(payload, entered_by=user["uid"])
        return {"success": True, "price": price}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/buyers")
async def api_list_buyers(
    location: Optional[str] = Query(default=None),
    _: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    return {"success": True, "buyers": list_buyers(location=location)}


@router.post("/buyers")
async def api_register_buyer(
    payload: BuyerCreateRequest,
    user: Dict[str, Any] = Depends(require_roles("buyer", "admin", "farmer")),
) -> Dict[str, Any]:
    buyer = register_buyer(payload, uid=user["uid"])
    return {"success": True, "buyer": buyer}


@router.get("/offers")
async def api_list_offers(
    grade: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    _: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    return {"success": True, "offers": list_offers(grade=grade, location=location)}


@router.post("/offers")
async def api_submit_offer(
    payload: OfferCreateRequest,
    _: Dict[str, Any] = Depends(require_roles("buyer", "admin")),
) -> Dict[str, Any]:
    try:
        offer = submit_offer(payload)
        return {"success": True, "offer": offer}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/net-return")
async def api_calc_net_return(
    payload: NetReturnCalcRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    qty = payload.quantity_kg
    grade = payload.grade
    risk = payload.risk_level

    if payload.batch_id:
        db = get_db()
        batch = db.query_one("SELECT * FROM batches WHERE batch_id = ?", (payload.batch_id,))
        if not batch:
            raise HTTPException(status_code=404, detail="Batch not found")
        if user["role"] != "admin" and batch["uid"] != user["uid"]:
            raise HTTPException(status_code=403, detail="Access denied")
        qty = float(batch["remaining_weight_kg"] or batch["initial_weight_kg"])
        grade = batch["grade"]
        from app.modules.fresh_guard.risk_engine import assess_batch_freshness

        fg = assess_batch_freshness(batch, user=user, db=db, persist=False)
        risk = fg["risk_level"]

    res = calculate_net_return_comparison(
        quantity_kg=qty,
        grade=grade,
        risk_level=risk,
        transport_rate_per_km=payload.transport_rate_per_km or user.get("transport_rate_override_inr_km"),
        shared_trips_count=payload.shared_trips_count,
    )
    return {"success": True, **res}
