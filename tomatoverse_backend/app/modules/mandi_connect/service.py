from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.config import load_platform_rules, settings
from app.db.database import Database, get_db, new_id, utc_now_iso
from app.modules.mandi_connect.providers import AgmarknetProvider, ManualProvider, SampleProvider
from app.schemas.models import (
    BuyerCreateRequest,
    ManualMarketPriceRequest,
    NetReturnCalcRequest,
    OfferCreateRequest,
    OfferRespondRequest,
)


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
            offer_id, buyer_id, buyer_uid, farmer_uid, batch_id, grade, variety, price_per_kg_inr, quantity_kg,
            valid_until, pickup_terms, delivery_cost_inr, note, status, source, is_sample, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?)
        """,
        (
            offer_id,
            payload.buyer_id,
            buyer.get("uid"),
            None,
            payload.batch_id,
            payload.grade.upper(),
            payload.variety,
            round(payload.price_per_kg_inr, 2),
            round(payload.quantity_kg, 2),
            payload.valid_until,
            payload.pickup_terms,
            round(payload.delivery_cost_inr, 2),
            payload.note,
            source,
            1 if is_sample else 0,
            now,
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
        WHERE o.status IN ('pending', 'open')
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


def _sync_expired_offers(db: Database) -> None:
    today_iso = datetime.now(timezone.utc).date().isoformat()
    db.execute(
        "UPDATE offers SET status = 'expired', updated_at = ? WHERE status IN ('pending', 'open', 'countered') AND valid_until < ?",
        (utc_now_iso(), today_iso),
    )


def _ensure_buyer_profile_for_user(user: Dict[str, Any], db: Database) -> Dict[str, Any]:
    existing = db.query_one("SELECT * FROM buyers WHERE uid = ? ORDER BY created_at DESC LIMIT 1", (user["uid"],))
    if existing:
        existing["accepted_grades"] = json.loads(existing.get("accepted_grades_json", '["A","B","C"]'))
        return existing
    buyer_id = new_id("buyer")
    now = utc_now_iso()
    phone = user.get("mobile_number") or user.get("phone") or ""
    db.execute(
        """
        INSERT INTO buyers (
            buyer_id, uid, name, buyer_type, contact, whatsapp, location, district,
            distance_km, accepted_grades_json, accepted_quantity_kg, min_quantity_kg,
            notes, source, is_sample, created_at
        ) VALUES (?, ?, ?, 'wholesaler', ?, ?, ?, ?, 15.0, '["A","B","C"]', 5000.0, 5.0, '', 'MANUAL', 0, ?)
        """,
        (
            buyer_id,
            user["uid"],
            user.get("name") or "Buyer",
            phone,
            f"91{phone}" if len(phone) == 10 else phone,
            f"{user.get('district', 'Mysuru')}, {user.get('state', 'Karnataka')}",
            user.get("district") or "Mysuru",
            now,
        ),
    )
    row = db.query_one("SELECT * FROM buyers WHERE buyer_id = ?", (buyer_id,))
    if row:
        row["accepted_grades"] = ["A", "B", "C"]
    return row or {}


def list_published_batches_for_buyer(
    buyer_user: Dict[str, Any],
    district: Optional[str] = None,
    state: Optional[str] = None,
    min_qty: Optional[float] = None,
    max_qty: Optional[float] = None,
    grade: Optional[str] = None,
    q: Optional[str] = None,
    sort: str = "freshness",
    db: Optional[Database] = None,
) -> List[Dict[str, Any]]:
    """
    Returns strictly published, available batches with NO farmer sensor data or private internals.
    Seller phone is exposed ONLY if EXPOSE_SELLER_CONTACT_BEFORE_ACCEPT is true or this buyer
    already has an accepted offer for that batch.
    """
    db = db or get_db()
    sql = """
        SELECT b.batch_id, b.uid AS farmer_uid, b.batch_name, b.variety, b.harvest_date,
               b.published_quantity_kg, b.remaining_weight_kg, b.asking_price_per_kg_inr,
               b.location, b.state, b.ripeness_stage, b.grade, b.grade_source,
               b.is_sample, b.published_at,
               u.name AS seller_name, u.district AS seller_district, u.state AS seller_state,
               u.mobile_number AS seller_mobile, u.phone AS seller_phone_legacy
        FROM batches b
        JOIN users u ON u.uid = b.uid
        WHERE b.published = 1
          AND b.published_quantity_kg > 0
          AND b.remaining_weight_kg > 0
          AND b.status IN ('active', 'partial')
    """
    params: List[Any] = []
    if district:
        sql += " AND (LOWER(u.district) LIKE ? OR LOWER(b.location) LIKE ?)"
        like = f"%{district.lower()}%"
        params.extend([like, like])
    if state:
        sql += " AND LOWER(COALESCE(b.state, u.state)) LIKE ?"
        params.append(f"%{state.lower()}%")
    if min_qty is not None:
        sql += " AND b.published_quantity_kg >= ?"
        params.append(min_qty)
    if max_qty is not None:
        sql += " AND b.published_quantity_kg <= ?"
        params.append(max_qty)
    if grade:
        sql += " AND b.grade = ?"
        params.append(grade.upper())
    if q:
        like_q = f"%{q.lower()}%"
        sql += " AND (LOWER(b.batch_name) LIKE ? OR LOWER(b.variety) LIKE ? OR LOWER(u.district) LIKE ? OR LOWER(b.batch_id) LIKE ?)"
        params.extend([like_q, like_q, like_q, like_q])

    rows = db.query_all(sql, tuple(params))
    accepted_batches = {
        r["batch_id"]
        for r in db.query_all(
            "SELECT batch_id FROM offers WHERE buyer_uid = ? AND status = 'accepted' AND batch_id IS NOT NULL",
            (buyer_user["uid"],),
        )
    }

    buyer_district = (buyer_user.get("district") or "").strip().lower()
    results: List[Dict[str, Any]] = []
    for r in rows:
        can_see_contact = settings.EXPOSE_SELLER_CONTACT_BEFORE_ACCEPT or (r["batch_id"] in accepted_batches)
        seller_phone = r["seller_mobile"] or r["seller_phone_legacy"]
        results.append({
            "batch_id": r["batch_id"],
            "batch_name": r["batch_name"],
            "variety": r["variety"],
            "harvest_date": r["harvest_date"],
            "available_quantity_kg": round(min(float(r["published_quantity_kg"]), float(r["remaining_weight_kg"])), 2),
            "asking_price_per_kg_inr": r["asking_price_per_kg_inr"],
            "grade": r["grade"],
            "grade_source": r["grade_source"],
            "ripeness_stage": r["ripeness_stage"],
            "seller_district": r["seller_district"],
            "seller_state": r["seller_state"] or r["state"] or "Karnataka",
            "seller_name": r["seller_name"] if can_see_contact else None,
            "seller_phone": seller_phone if can_see_contact else None,
            "contact_locked": not can_see_contact,
            "source": "SAMPLE" if r["is_sample"] else "MANUAL",
            "published_at": r["published_at"],
            "district_match": bool(buyer_district and buyer_district == (r["seller_district"] or "").strip().lower()),
        })

    if sort == "price":
        results.sort(key=lambda x: float(x.get("asking_price_per_kg_inr") or 999999.0))
    elif sort == "nearest":
        results.sort(key=lambda x: (0 if x["district_match"] else 1, -float(x["available_quantity_kg"])))
    else:
        results.sort(key=lambda x: x["harvest_date"], reverse=True)

    return results


def submit_buyer_offer_for_batch(
    payload: OfferCreateRequest,
    buyer_user: Dict[str, Any],
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    if not payload.batch_id:
        raise ValueError("batch_id is required to submit a purchase offer")

    batch = db.query_one("SELECT * FROM batches WHERE batch_id = ?", (payload.batch_id,))
    if not batch or not batch.get("published") or batch.get("status") not in ("active", "partial"):
        raise KeyError("Published batch not available")

    avail = min(float(batch.get("published_quantity_kg") or 0.0), float(batch.get("remaining_weight_kg") or 0.0))
    if payload.quantity_kg > avail + 1e-6:
        raise ValueError(f"Requested quantity ({payload.quantity_kg} kg) exceeds available published quantity ({avail} kg)")

    buyer_prof = _ensure_buyer_profile_for_user(buyer_user, db)
    offer_id = new_id("off")
    now = utc_now_iso()

    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO offers (
                offer_id, buyer_id, buyer_uid, farmer_uid, batch_id, grade, variety,
                price_per_kg_inr, quantity_kg, valid_until, pickup_terms, delivery_cost_inr,
                note, status, source, is_sample, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 'MANUAL', ?, ?, ?)
            """,
            (
                offer_id,
                buyer_prof["buyer_id"],
                buyer_user["uid"],
                batch["uid"],
                batch["batch_id"],
                batch["grade"],
                batch["variety"],
                round(payload.price_per_kg_inr, 2),
                round(payload.quantity_kg, 2),
                payload.valid_until,
                payload.pickup_terms,
                round(payload.delivery_cost_inr, 2),
                payload.note,
                1 if batch.get("is_sample") else 0,
                now,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO notifications (notification_id, uid, type, title, message, reference_id, is_read, created_at)
            VALUES (?, ?, 'new_offer', ?, ?, ?, 0, ?)
            """,
            (
                new_id("ntf"),
                batch["uid"],
                f"New Buyer Offer on {batch['batch_name']}",
                f"{buyer_user['name']} ({buyer_user.get('district', '')}) offered ₹{payload.price_per_kg_inr}/kg for {payload.quantity_kg} kg.",
                offer_id,
                now,
            ),
        )

    return db.query_one("SELECT * FROM offers WHERE offer_id = ?", (offer_id,)) or {}


def list_buyer_own_offers(buyer_user: Dict[str, Any], db: Optional[Database] = None) -> List[Dict[str, Any]]:
    db = db or get_db()
    _sync_expired_offers(db)
    rows = db.query_all(
        """
        SELECT o.*, b.batch_name, b.variety AS batch_variety, b.grade AS batch_grade,
               b.ripeness_stage, b.harvest_date, b.location AS batch_location,
               u.name AS seller_name, u.district AS seller_district, u.state AS seller_state,
               u.mobile_number AS seller_mobile, u.phone AS seller_phone_legacy
        FROM offers o
        LEFT JOIN batches b ON b.batch_id = o.batch_id
        LEFT JOIN users u ON u.uid = COALESCE(o.farmer_uid, b.uid)
        WHERE o.buyer_uid = ?
        ORDER BY o.created_at DESC
        """,
        (buyer_user["uid"],),
    )

    out: List[Dict[str, Any]] = []
    for r in rows:
        is_accepted = r["status"] == "accepted"
        can_see_contact = settings.EXPOSE_SELLER_CONTACT_BEFORE_ACCEPT or is_accepted
        seller_phone = r["seller_mobile"] or r["seller_phone_legacy"]
        delivery = None
        if is_accepted and r.get("batch_id"):
            delivery = db.query_one(
                """
                SELECT request_id, status, pickup_location, destination, required_datetime, updated_at
                FROM transport_requests
                WHERE batch_id = ? AND requirements LIKE ?
                ORDER BY created_at DESC LIMIT 1
                """,
                (r["batch_id"], f"%{r['offer_id']}%"),
            )
            if not delivery:
                delivery = db.query_one(
                    "SELECT request_id, status, pickup_location, destination, required_datetime, updated_at FROM transport_requests WHERE batch_id = ? ORDER BY created_at DESC LIMIT 1",
                    (r["batch_id"],),
                )

        out.append({
            "offer_id": r["offer_id"],
            "batch_id": r["batch_id"],
            "batch_name": r["batch_name"],
            "variety": r["batch_variety"] or r["variety"],
            "grade": r["batch_grade"] or r["grade"],
            "ripeness_stage": r["ripeness_stage"],
            "harvest_date": r["harvest_date"],
            "price_per_kg_inr": r["price_per_kg_inr"],
            "quantity_kg": r["quantity_kg"],
            "pickup_terms": r["pickup_terms"],
            "valid_until": r["valid_until"],
            "note": r["note"],
            "status": r["status"],
            "counter_price_per_kg_inr": r.get("counter_price_per_kg_inr"),
            "counter_quantity_kg": r.get("counter_quantity_kg"),
            "counter_note": r.get("counter_note"),
            "seller_district": r["seller_district"],
            "seller_state": r["seller_state"],
            "seller_name": r["seller_name"] if can_see_contact else None,
            "seller_phone": seller_phone if can_see_contact else None,
            "contact_locked": not can_see_contact,
            "delivery": delivery,
            "created_at": r["created_at"],
            "updated_at": r.get("updated_at"),
        })
    return out


def cancel_buyer_offer(offer_id: str, buyer_uid: str, db: Optional[Database] = None) -> Dict[str, Any]:
    db = db or get_db()
    offer = db.query_one("SELECT * FROM offers WHERE offer_id = ?", (offer_id,))
    if not offer:
        raise KeyError("Offer not found")
    if offer.get("buyer_uid") != buyer_uid:
        raise PermissionError("Access denied")
    if offer["status"] not in ("pending", "open", "countered"):
        raise ValueError(f"Cannot cancel offer in status '{offer['status']}'")
    db.execute("UPDATE offers SET status = 'cancelled', updated_at = ? WHERE offer_id = ?", (utc_now_iso(), offer_id))
    return db.query_one("SELECT * FROM offers WHERE offer_id = ?", (offer_id,)) or {}


def list_farmer_incoming_offers(farmer_uid: str, role: str = "farmer", db: Optional[Database] = None) -> List[Dict[str, Any]]:
    db = db or get_db()
    _sync_expired_offers(db)
    sql = """
        SELECT o.*, b.batch_name, b.remaining_weight_kg, b.published_quantity_kg,
               bu.name AS buyer_name, bu.location AS buyer_location, bu.district AS buyer_district,
               bu.contact AS buyer_contact
        FROM offers o
        JOIN buyers bu ON bu.buyer_id = o.buyer_id
        LEFT JOIN batches b ON b.batch_id = o.batch_id
        WHERE 1=1
    """
    params: List[Any] = []
    if role != "admin":
        sql += " AND (o.farmer_uid = ? OR b.uid = ?)"
        params.extend([farmer_uid, farmer_uid])
    sql += " ORDER BY o.created_at DESC"
    return db.query_all(sql, tuple(params))


def respond_to_offer(
    offer_id: str,
    payload: OfferRespondRequest,
    farmer_user: Dict[str, Any],
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    now = utc_now_iso()

    with db.transaction() as conn:
        offer_row = conn.execute("SELECT * FROM offers WHERE offer_id = ?", (offer_id,)).fetchone()
        if not offer_row:
            raise KeyError("Offer not found")
        offer = dict(offer_row)
        batch_row = conn.execute("SELECT * FROM batches WHERE batch_id = ?", (offer["batch_id"],)).fetchone() if offer.get("batch_id") else None
        batch = dict(batch_row) if batch_row else None

        owner_uid = offer.get("farmer_uid") or (batch["uid"] if batch else None)
        if farmer_user["role"] != "admin" and owner_uid != farmer_user["uid"]:
            raise PermissionError("Access denied to this offer")
        if offer["status"] not in ("pending", "open", "countered"):
            raise ValueError(f"Offer already finalized with status '{offer['status']}'")

        buyer_uid = offer.get("buyer_uid")

        if payload.action == "accept":
            if batch:
                rem = float(batch["remaining_weight_kg"])
                if float(offer["quantity_kg"]) > rem + 1e-6:
                    raise ValueError(f"Insufficient remaining batch weight ({rem} kg) to accept {offer['quantity_kg']} kg")
                new_pub_qty = max(0.0, round(float(batch.get("published_quantity_kg") or rem) - float(offer["quantity_kg"]), 2))
                new_pub = 1 if new_pub_qty > 0.01 else 0
                conn.execute(
                    "UPDATE batches SET published_quantity_kg = ?, published = ?, updated_at = ? WHERE batch_id = ?",
                    (new_pub_qty, new_pub, now, batch["batch_id"]),
                )
                # Create linked SmartLogistics delivery request so farmer updates carry through to buyer
                buyer_rec = conn.execute("SELECT name, district, location FROM buyers WHERE buyer_id = ?", (offer["buyer_id"],)).fetchone()
                dest_name = buyer_rec["name"] if buyer_rec else "Buyer Pickup"
                dest_dist = buyer_rec["district"] if buyer_rec else "Mysuru"
                req_id = new_id("treq")
                conn.execute(
                    """
                    INSERT INTO transport_requests (
                        request_id, uid, batch_id, pickup_location, destination, destination_district,
                        quantity_kg, required_datetime, window_hours, requirements, vehicle_id,
                        estimated_distance_km, estimated_cost_inr, cost_breakdown_json, status,
                        is_sample, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 4.0, ?, NULL, 12.0, ?, ?, 'Requested', ?, ?, ?)
                    """,
                    (
                        req_id,
                        batch["uid"],
                        batch["batch_id"],
                        batch["location"],
                        dest_name,
                        dest_dist,
                        offer["quantity_kg"],
                        now,
                        f"Accepted Offer {offer_id} ({offer['pickup_terms']})",
                        float(offer.get("delivery_cost_inr") or 0.0),
                        json.dumps({"total_estimated_cost_inr": float(offer.get("delivery_cost_inr") or 0.0)}),
                        1 if offer.get("is_sample") else 0,
                        now,
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO deliveries (delivery_id, request_id, batch_id, uid, status_from, status_to, notes, updated_by, updated_at)
                    VALUES (?, ?, ?, ?, NULL, 'Requested', ?, ?, ?)
                    """,
                    (new_id("del"), req_id, batch["batch_id"], batch["uid"], f"Reserved for offer {offer_id}", farmer_user["uid"], now),
                )

            conn.execute("UPDATE offers SET status = 'accepted', updated_at = ? WHERE offer_id = ?", (now, offer_id))
            if buyer_uid:
                conn.execute(
                    """
                    INSERT INTO notifications (notification_id, uid, type, title, message, reference_id, is_read, created_at)
                    VALUES (?, ?, 'offer_accepted', 'Offer Accepted', ?, ?, 0, ?)
                    """,
                    (
                        new_id("ntf"),
                        buyer_uid,
                        f"Your offer for {offer['quantity_kg']} kg @ ₹{offer['price_per_kg_inr']}/kg was accepted by {farmer_user['name']}.",
                        offer_id,
                        now,
                    ),
                )

        elif payload.action == "reject":
            conn.execute("UPDATE offers SET status = 'rejected', updated_at = ? WHERE offer_id = ?", (now, offer_id))
            if buyer_uid:
                conn.execute(
                    """
                    INSERT INTO notifications (notification_id, uid, type, title, message, reference_id, is_read, created_at)
                    VALUES (?, ?, 'offer_rejected', 'Offer Rejected', ?, ?, 0, ?)
                    """,
                    (
                        new_id("ntf"),
                        buyer_uid,
                        f"Your offer on batch {offer.get('batch_id')} was declined by the seller.",
                        offer_id,
                        now,
                    ),
                )

        elif payload.action == "counter":
            if payload.counter_price_per_kg_inr is None:
                raise ValueError("counter_price_per_kg_inr is required for a counter-offer")
            c_qty = payload.counter_quantity_kg or offer["quantity_kg"]
            conn.execute(
                """
                UPDATE offers
                SET status = 'countered', counter_price_per_kg_inr = ?, counter_quantity_kg = ?,
                    counter_note = ?, updated_at = ?
                WHERE offer_id = ?
                """,
                (round(payload.counter_price_per_kg_inr, 2), round(c_qty, 2), payload.counter_note, now, offer_id),
            )
            if buyer_uid:
                conn.execute(
                    """
                    INSERT INTO notifications (notification_id, uid, type, title, message, reference_id, is_read, created_at)
                    VALUES (?, ?, 'offer_countered', 'Counter Offer Received', ?, ?, 0, ?)
                    """,
                    (
                        new_id("ntf"),
                        buyer_uid,
                        f"Seller countered with ₹{payload.counter_price_per_kg_inr}/kg for {c_qty} kg.",
                        offer_id,
                        now,
                    ),
                )

    return db.query_one("SELECT * FROM offers WHERE offer_id = ?", (offer_id,)) or {}

