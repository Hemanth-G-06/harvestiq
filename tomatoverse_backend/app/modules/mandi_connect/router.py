from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.auth import get_current_user, require_roles
from app.db.database import get_db
from app.modules.mandi_connect.service import (
    add_manual_price,
    calculate_net_return_comparison,
    cancel_buyer_offer,
    get_price_history,
    list_buyer_own_offers,
    list_buyers,
    list_farmer_incoming_offers,
    list_mandis_and_prices,
    list_offers,
    list_published_batches_for_buyer,
    register_buyer,
    respond_to_offer,
    submit_buyer_offer_for_batch,
    submit_offer,
)
from app.schemas.models import (
    BuyerCreateRequest,
    ManualMarketPriceRequest,
    NetReturnCalcRequest,
    OfferCreateRequest,
    OfferRespondRequest,
)

router = APIRouter(prefix="/mandi-connect", tags=["MandiConnect"])


# ---- Shared Authenticated Market Price Endpoints (no farmer-private data) ----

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


# ---- Farmer-Only MandiConnect Endpoints ----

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
    _: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    return {"success": True, "buyers": list_buyers(location=location)}


@router.post("/buyers")
async def api_register_buyer(
    payload: BuyerCreateRequest,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    buyer = register_buyer(payload, uid=user["uid"])
    return {"success": True, "buyer": buyer}


@router.get("/offers")
async def api_list_offers(
    grade: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    _: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    return {"success": True, "offers": list_offers(grade=grade, location=location)}


@router.post("/offers")
async def api_submit_offer(
    payload: OfferCreateRequest,
    _: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        if not payload.buyer_id:
            raise HTTPException(status_code=400, detail="buyer_id is required")
        offer = submit_offer(payload)
        return {"success": True, "offer": offer}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/farmer/offers")
async def api_farmer_incoming_offers(
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    rows = list_farmer_incoming_offers(farmer_uid=user["uid"], role=user["role"])
    return {"success": True, "offers": rows, "count": len(rows)}


@router.post("/offers/{offer_id}/respond")
async def api_respond_to_offer(
    offer_id: str,
    payload: OfferRespondRequest,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    try:
        updated = respond_to_offer(offer_id, payload, farmer_user=user)
        return {"success": True, "offer": updated}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/net-return")
async def api_calc_net_return(
    payload: NetReturnCalcRequest,
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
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


# ---- Buyer-Only MandiConnect Endpoints ----

@router.get("/buyer/batches")
async def api_buyer_browse_batches(
    district: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    min_qty: Optional[float] = Query(default=None, ge=0.0),
    max_qty: Optional[float] = Query(default=None, ge=0.0),
    grade: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    sort: str = Query(default="freshness", pattern="^(nearest|price|freshness)$"),
    user: Dict[str, Any] = Depends(require_roles("buyer")),
) -> Dict[str, Any]:
    batches = list_published_batches_for_buyer(
        buyer_user=user,
        district=district,
        state=state,
        min_qty=min_qty,
        max_qty=max_qty,
        grade=grade,
        q=q,
        sort=sort,
    )
    return {"success": True, "batches": batches, "count": len(batches)}


@router.get("/buyer/offers")
async def api_buyer_own_offers(user: Dict[str, Any] = Depends(require_roles("buyer"))) -> Dict[str, Any]:
    offers = list_buyer_own_offers(buyer_user=user)
    return {"success": True, "offers": offers, "count": len(offers)}


@router.post("/buyer/offers")
async def api_buyer_submit_offer(
    payload: OfferCreateRequest,
    user: Dict[str, Any] = Depends(require_roles("buyer")),
) -> Dict[str, Any]:
    try:
        offer = submit_buyer_offer_for_batch(payload, buyer_user=user)
        return {"success": True, "offer": offer}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/buyer/offers/{offer_id}/cancel")
async def api_buyer_cancel_offer(
    offer_id: str,
    user: Dict[str, Any] = Depends(require_roles("buyer")),
) -> Dict[str, Any]:
    try:
        offer = cancel_buyer_offer(offer_id, buyer_uid=user["uid"])
        return {"success": True, "offer": offer}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
