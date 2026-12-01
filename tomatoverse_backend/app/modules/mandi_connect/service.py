from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from app.core.config import load_platform_rules
from app.db.database import Database, get_db, new_id, utc_now_iso
from app.modules.mandi_connect.providers import AgmarknetProvider, ManualProvider, SampleProvider
from app.schemas.models import BuyerCreateRequest, ManualMarketPriceRequest, NetReturnCalcRequest, OfferCreateRequest


def _quality_discount_pct(grade: str, risk_level: str) -> float:
    disc_cfg = load_platform_rules().get("harvest_optimizer", {}).get("quality_discounts_pct", {})
    g_disc = float(disc_cfg.get(f"grade_{grade.upper()}", {"A": 0.0, "B": 4.0, "C": 12.0}.get(grade.upper(), 4.0)))
    r_disc = float(disc_cfg.get(f"risk_{risk_level}", {"Low": 0.0, "Medium": 4.0, "High": 12.0}.get(risk_level, 4.0)))
    max_disc = float(disc_cfg.get("max_total_discount_pct", 35.0))
    return round(min(max_disc, g_disc + r_disc), 2)


def list_mandis_and_prices(
    location: Optional[str] = None,
    market_id: Optional[str] = None,
    grade: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    sql = "SELECT * FROM mandis WHERE 1=1"
    params: List[Any] = []
    if market_id:
        sql += " AND market_id = ?"
        params.append(market_id)
    if location:
        sql += " AND (LOWER(location) LIKE ? OR LOWER(district) LIKE ? OR LOWER(name) LIKE ?)"
        like = f"%{location.lower()}%"
        params.extend([like, like, like])
    sql += " ORDER BY distance_km ASC"
    mandis = db.query_all(sql, tuple(params))

    manual_rows = ManualProvider().get_latest_prices(db, market_id=market_id, district=location, grade=grade)
    sample_rows = SampleProvider().get_latest_prices(db, market_id=market_id, district=location, grade=grade)

    # Prefer MANUAL over SAMPLE for a given (market_id, grade), preserving explicit source badge
    merged_map: Dict[tuple, Dict[str, Any]] = {}
    for r in sample_rows:
        merged_map[(r["market_id"], r["grade"])] = r
    for r in manual_rows:
        merged_map[(r["market_id"], r["grade"])] = r

    prices_by_mkt: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for (mid, gr), row in merged_map.items():
        prices_by_mkt.setdefault(mid, {})[gr] = {
            "price_per_kg_inr": float(row["price_per_kg_inr"]),
            "source": row["source"],
            "recorded_at": row["recorded_at"],
        }

    enriched = []
    for m in mandis:
        m_copy = dict(m)
        m_copy["is_sample"] = bool(m_copy.get("is_sample"))
        m_copy["prices"] = prices_by_mkt.get(m["market_id"], {})
        enriched.append(m_copy)

    return {
        "mandis": enriched,
        "latest_prices": list(merged_map.values()),
        "agmarknet": AgmarknetProvider().status(),
    }


def get_price_history(
    market_id: Optional[str] = None,
    grade: Optional[str] = None,
    limit: int = 100,
    db: Optional[Database] = None,
) -> List[Dict[str, Any]]:
    db = db or get_db()
    sql = """
        SELECT mp.*, m.name AS market_name, m.district
        FROM market_prices mp
        JOIN mandis m ON m.market_id = mp.market_id
        WHERE 1=1
    """
    params: List[Any] = []
    if market_id:
        sql += " AND mp.market_id = ?"
        params.append(market_id)
    if grade:
        sql += " AND mp.grade = ?"
        params.append(grade.upper())
    sql += " ORDER BY mp.recorded_at ASC LIMIT ?"
    params.append(limit)
    return db.query_all(sql, tuple(params))


def add_manual_price(payload: ManualMarketPriceRequest, entered_by: str, db: Optional[Database] = None) -> Dict[str, Any]:
    db = db or get_db()
    return ManualProvider().add_price(
        db=db,
        market_id=payload.market_id,
        grade=payload.grade,
        price_per_kg_inr=payload.price_per_kg_inr,
        variety=payload.variety,
        entered_by=entered_by,
        recorded_at=payload.recorded_at,
    )


def register_buyer(
    payload: BuyerCreateRequest,
    uid: str,
    is_sample: bool = False,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    buyer_id = new_id("buyer")
    now = utc_now_iso()
    wa = (payload.whatsapp or payload.contact).replace("+", "").replace(" ", "")
    source = "SAMPLE" if is_sample else "MANUAL"
    db.execute(
        """
        INSERT INTO buyers (
            buyer_id, uid, name, buyer_type, contact, whatsapp, location, district,
            distance_km, accepted_grades_json, accepted_quantity_kg, min_quantity_kg,
            notes, source, is_sample, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            buyer_id,
            uid,
            payload.name.strip(),
            payload.buyer_type.strip(),
            payload.contact.strip(),
            wa,
            payload.location.strip(),
            payload.district.strip(),
            round(payload.distance_km, 2),
            json.dumps([g.upper() for g in payload.accepted_grades]),
            round(payload.accepted_quantity_kg, 2),
            round(payload.min_quantity_kg, 2),
            payload.notes,
            source,
            1 if is_sample else 0,
            now,
        ),
    )
    row = db.query_one("SELECT * FROM buyers WHERE buyer_id = ?", (buyer_id,))
    if row:
        row["accepted_grades"] = json.loads(row.pop("accepted_grades_json", "[]"))
        row["is_sample"] = bool(row.get("is_sample"))
    return row or {}


def list_buyers(location: Optional[str] = None, db: Optional[Database] = None) -> List[Dict[str, Any]]:
    db = db or get_db()
    sql = "SELECT * FROM buyers WHERE 1=1"
    params: List[Any] = []
    if location:
        sql += " AND (LOWER(location) LIKE ? OR LOWER(district) LIKE ? OR LOWER(name) LIKE ?)"
        like = f"%{location.lower()}%"
        params.extend([like, like, like])
    sql += " ORDER BY distance_km ASC, created_at DESC"
    rows = db.query_all(sql, tuple(params))
    for r in rows:
        r["accepted_grades"] = json.loads(r.pop("accepted_grades_json", "[]"))
        r["is_sample"] = bool(r.get("is_sample"))
    return rows


def submit_offer(
    payload: OfferCreateRequest,
    is_sample: bool = False,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    buyer = db.query_one("SELECT * FROM buyers WHERE buyer_id = ?", (payload.buyer_id,))
    if not buyer:
        raise KeyError("Buyer not found")
    offer_id = new_id("off")
    now = utc_now_iso()
    source = "SAMPLE" if is_sample else "MANUAL"
    db.execute(
        """
        INSERT INTO offers (
            offer_id, buyer_id, batch_id, grade, variety, price_per_kg_inr, quantity_kg,
            valid_until, pickup_terms, delivery_cost_inr, status, source, is_sample, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?)
        """,
        (
            offer_id,
            payload.buyer_id,
            payload.batch_id,
            payload.grade.upper(),
            payload.variety,
            round(payload.price_per_kg_inr, 2),
            round(payload.quantity_kg, 2),
            payload.valid_until,
            payload.pickup_terms,
            round(payload.delivery_cost_inr, 2),
            source,
            1 if is_sample else 0,
            now,
        ),
    )
    return db.query_one("SELECT * FROM offers WHERE offer_id = ?", (offer_id,)) or {}


def list_offers(
    grade: Optional[str] = None,
    location: Optional[str] = None,
    db: Optional[Database] = None,
) -> List[Dict[str, Any]]:
    db = db or get_db()
    sql = """
        SELECT o.*, b.name AS buyer_name, b.buyer_type, b.contact, b.whatsapp,
               b.location AS buyer_location, b.district AS buyer_district,
               b.distance_km AS buyer_distance_km, b.accepted_grades_json, b.accepted_quantity_kg
        FROM offers o
        JOIN buyers b ON b.buyer_id = o.buyer_id
        WHERE o.status = 'open'
    """
    params: List[Any] = []
    if grade:
        sql += " AND o.grade = ?"
        params.append(grade.upper())
    if location:
        sql += " AND (LOWER(b.location) LIKE ? OR LOWER(b.district) LIKE ?)"
        like = f"%{location.lower()}%"
        params.extend([like, like])
    sql += " ORDER BY o.price_per_kg_inr DESC, o.created_at DESC"
    rows = db.query_all(sql, tuple(params))
    for r in rows:
        r["accepted_grades"] = json.loads(r.pop("accepted_grades_json", "[]"))
        r["is_sample"] = bool(r.get("is_sample"))
    return rows


def calculate_net_return_comparison(
    quantity_kg: float,
    grade: str,
    risk_level: str,
    transport_rate_per_km: Optional[float] = None,
    shared_trips_count: int = 1,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    mandi_data = list_mandis_and_prices(db=db)
    offers = list_offers(db=db)

    discount_pct = _quality_discount_pct(grade, risk_level)
    options: List[Dict[str, Any]] = []

    # 1. Evaluate all Mandis that have a price for this grade (or fallback grade B only if same market has it)
    for m in mandi_data["mandis"]:
        prices = m.get("prices", {})
        p_info = prices.get(grade.upper()) or prices.get("B")
        if not p_info:
            continue
        gross_price = float(p_info["price_per_kg_inr"])
        gross_total = gross_price * quantity_kg

        if transport_rate_per_km is not None:
            trip_transport = float(m["distance_km"]) * float(transport_rate_per_km)
        else:
            trip_transport = float(m.get("flat_truck_cost_inr") or (float(m["distance_km"]) * float(m.get("transport_rate_per_km_inr", 18.0))))
        transport_total = trip_transport / max(1, shared_trips_count)
        transport_per_kg = transport_total / quantity_kg

        commission_pct = float(m.get("commission_pct", 4.0))
        commission_total = gross_total * (commission_pct / 100.0)
        commission_per_kg = gross_price * (commission_pct / 100.0)

        quality_disc_total = gross_total * (discount_pct / 100.0)
        quality_disc_per_kg = gross_price * (discount_pct / 100.0)

        net_total = gross_total - transport_total - commission_total - quality_disc_total
        net_per_kg = net_total / quantity_kg

        options.append({
            "target_type": "mandi",
            "target_id": m["market_id"],
            "name": m["name"],
            "district": m["district"],
            "distance_km": float(m["distance_km"]),
            "capacity_kg": float(m.get("capacity_kg", 1500.0)),
            "grade": grade.upper(),
            "quantity_kg": round(quantity_kg, 2),
            "selling_price_per_kg": round(gross_price, 2),
            "gross_total_inr": round(gross_total, 2),
            "transport_cost_inr": round(transport_total, 2),
            "transport_per_kg": round(transport_per_kg, 2),
            "commission_pct": commission_pct,
            "commission_inr": round(commission_total, 2),
            "commission_per_kg": round(commission_per_kg, 2),
            "quality_discount_pct": discount_pct,
            "quality_discount_inr": round(quality_disc_total, 2),
            "quality_discount_per_kg": round(quality_disc_per_kg, 2),
            "net_return_total_inr": round(net_total, 2),
            "net_return_per_kg": round(net_per_kg, 2),
            "price_source": p_info["source"],
            "calculation_source": "ESTIMATE",
            "breakdown": [
                {"step": "Selling Price", "per_kg": round(gross_price, 2), "total_inr": round(gross_total, 2)},
                {"step": "Transport", "per_kg": round(-transport_per_kg, 2), "total_inr": round(-transport_total, 2)},
                {"step": "Commission", "per_kg": round(-commission_per_kg, 2), "total_inr": round(-commission_total, 2)},
                {"step": "Quality Discount", "per_kg": round(-quality_disc_per_kg, 2), "total_inr": round(-quality_disc_total, 2)},
                {"step": "Net Return", "per_kg": round(net_per_kg, 2), "total_inr": round(net_total, 2)},
            ],
        })

    # 2. Evaluate open buyer offers matching grade (or general offer)
    for o in offers:
        accepted = o.get("accepted_grades", [])
        if grade.upper() not in accepted and o.get("grade") != grade.upper():
            continue
        sell_qty = min(quantity_kg, float(o["quantity_kg"]))
        gross_price = float(o["price_per_kg_inr"])
        gross_total = gross_price * sell_qty

        if o["pickup_terms"] == "farm_pickup":
            transport_total = 0.0
        elif float(o.get("delivery_cost_inr", 0.0)) > 0:
            transport_total = float(o["delivery_cost_inr"]) / max(1, shared_trips_count)
        else:
            rate = transport_rate_per_km or 16.0
            transport_total = (float(o["buyer_distance_km"]) * rate) / max(1, shared_trips_count)

        transport_per_kg = transport_total / sell_qty
        # Direct buyer offers have 0% mandi commission; risk discount only if High risk
        eff_disc_pct = round(discount_pct * 0.5, 2) if o["grade"] == grade.upper() else discount_pct
        quality_disc_total = gross_total * (eff_disc_pct / 100.0)
        quality_disc_per_kg = gross_price * (eff_disc_pct / 100.0)

        net_total = gross_total - transport_total - quality_disc_total
        net_per_kg = net_total / sell_qty

        options.append({
            "target_type": "buyer_offer",
            "target_id": o["offer_id"],
            "buyer_id": o["buyer_id"],
            "name": f"{o['buyer_name']} ({o['pickup_terms'].replace('_', ' ')})",
            "district": o["buyer_district"],
            "distance_km": float(o["buyer_distance_km"]),
            "capacity_kg": float(o["quantity_kg"]),
            "grade": o["grade"],
            "quantity_kg": round(sell_qty, 2),
            "selling_price_per_kg": round(gross_price, 2),
            "gross_total_inr": round(gross_total, 2),
            "transport_cost_inr": round(transport_total, 2),
            "transport_per_kg": round(transport_per_kg, 2),
            "commission_pct": 0.0,
            "commission_inr": 0.0,
            "commission_per_kg": 0.0,
            "quality_discount_pct": eff_disc_pct,
            "quality_discount_inr": round(quality_disc_total, 2),
            "quality_discount_per_kg": round(quality_disc_per_kg, 2),
            "net_return_total_inr": round(net_total, 2),
            "net_return_per_kg": round(net_per_kg, 2),
            "price_source": o["source"],
            "calculation_source": "ESTIMATE",
            "pickup_terms": o["pickup_terms"],
            "valid_until": o["valid_until"],
            "breakdown": [
                {"step": "Selling Price", "per_kg": round(gross_price, 2), "total_inr": round(gross_total, 2)},
                {"step": "Transport", "per_kg": round(-transport_per_kg, 2), "total_inr": round(-transport_total, 2)},
                {"step": "Commission", "per_kg": 0.0, "total_inr": 0.0},
                {"step": "Quality Discount", "per_kg": round(-quality_disc_per_kg, 2), "total_inr": round(-quality_disc_total, 2)},
                {"step": "Net Return", "per_kg": round(net_per_kg, 2), "total_inr": round(net_total, 2)},
            ],
        })

    options.sort(key=lambda x: x["net_return_per_kg"], reverse=True)
    best_net = options[0] if options else None
    highest_price = max(options, key=lambda x: x["selling_price_per_kg"]) if options else None

    highest_price_not_best_net = False
    warning = None
    if best_net and highest_price and best_net["target_id"] != highest_price["target_id"]:
        if highest_price["net_return_per_kg"] < best_net["net_return_per_kg"] - 0.01:
            highest_price_not_best_net = True
            diff_kg = round(best_net["net_return_per_kg"] - highest_price["net_return_per_kg"], 2)
            diff_tot = round(diff_kg * quantity_kg, 0)
            warning = (
                f"{highest_price['name']} offers the highest headline price (₹{highest_price['selling_price_per_kg']}/kg), "
                f"but transport (₹{highest_price['transport_cost_inr']}) + commission (₹{highest_price['commission_inr']}) "
                f"leaves ₹{diff_kg}/kg (~₹{diff_tot:.0f}) LESS net return than {best_net['name']}!"
            )

    return {
        "options": options,
        "best_net_option": best_net,
        "highest_price_option": highest_price,
        "highest_price_not_best_net": highest_price_not_best_net,
        "highest_price_warning": warning,
        "agmarknet": AgmarknetProvider().status(),
    }
