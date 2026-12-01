from __future__ import annotations

from typing import Any, Dict, List, Optional
from urllib.parse import quote

from app.db.store import LocalEmulatorStore, get_store
from app.schemas.models import RiskLevel, SourceBadge
from app.services.decision_engine import evaluate_crate_shelf_life


def generate_rescue_options(
    crate_id: str,
    uid: str,
    user: Optional[Dict[str, Any]] = None,
    store: Optional[LocalEmulatorStore] = None,
) -> Dict[str, Any]:
    store = store or get_store()
    crate = store.get("crates", crate_id)
    if not crate or crate.get("uid") != uid:
        return {"error": "Crate not found"}

    eval_res = evaluate_crate_shelf_life(crate, user=user, store=store)
    rules = store.get("rules_config", "active") or {}
    window_days = float((rules.get("category_thresholds", {}) or {}).get("rescue_window_days", 2.0))

    triggered = (
        eval_res["risk"] == RiskLevel.HIGH.value
        or eval_res["shelf_life_max_days"] <= window_days
        or float(crate.get("farmer_damage_pct", 0.0)) >= 10.0
    )

    weight_kg = float(eval_res["weight_kg"])
    grade = eval_res["estimated_grade"]
    damage_pct = float(crate.get("farmer_damage_pct", 0.0))
    hours_left = round(eval_res["shelf_life_min_days"] * 24.0, 1)

    buyers = store.list("buyers")
    ranked_buyers: List[Dict[str, Any]] = []

    urgency_weight = 1.6 if eval_res["shelf_life_min_days"] <= 1.0 else 1.0

    for b in buyers:
        accepted = b.get("accepted_qualities", [])
        quality_ok = (grade in accepted) or (damage_pct >= 10.0 and "damaged_sorted" in accepted)
        mid_price = (float(b["price_band_min_inr"]) + float(b["price_band_max_inr"])) / 2.0
        dist_km = float(b["distance_km"])
        travel_mins = int(b.get("travel_time_mins", dist_km * 2.2))

        est_transport = round(dist_km * 14.0, 2)
        est_net_total = round(mid_price * weight_kg - est_transport, 2)
        min_kg_ok = weight_kg >= float(b.get("min_kg", 0.0))

        # Urgency-weighted score: higher net return, closer distance, faster time, quality match
        score = (est_net_total / max(1.0, weight_kg)) * 4.0
        score -= (dist_km * 0.45 * urgency_weight)
        score -= (travel_mins * 0.12 * urgency_weight)
        if quality_ok:
            score += 25.0
        else:
            score -= 30.0
        if not min_kg_ok:
            score -= 10.0

        wa_msg = quote(
            f"Namaste {b['name']}, I am {user.get('name', 'a tomato farmer') if user else 'a farmer'} "
            f"from {user.get('village', 'Mysuru') if user else 'Mysuru'}. I have {weight_kg:g} kg "
            f"({crate['label']}, Grade {grade}) ready for urgent pickup/drop today. Expected ₹{b['price_band_min_inr']}-{b['price_band_max_inr']}/kg."
        )

        ranked_buyers.append(
            {
                "buyer_id": b["buyer_id"],
                "name": b["name"],
                "category": b["category"],
                "category_label": b.get("category_label", b["category"]),
                "district": b["district"],
                "distance_km": dist_km,
                "travel_time_mins": travel_mins,
                "accepted_qualities": accepted,
                "quality_match": quality_ok,
                "price_band_min_inr": b["price_band_min_inr"],
                "price_band_max_inr": b["price_band_max_inr"],
                "estimated_transport_inr": est_transport,
                "estimated_net_total_inr": est_net_total,
                "urgency_score": round(score, 1),
                "phone": b["phone"],
                "call_link": f"tel:{b['phone']}",
                "whatsapp_link": f"https://wa.me/{b['whatsapp']}?text={wa_msg}",
                "notes": b.get("notes", ""),
                "source": b.get("source", SourceBadge.SAMPLE.value),
            }
        )

    ranked_buyers.sort(key=lambda x: x["urgency_score"], reverse=True)

    # Build multi-step Rescue Plan tailored to damage % and buyers
    firm_pct = max(0, round(100 - damage_pct))
    firm_kg = round(weight_kg * (firm_pct / 100.0), 1)
    soft_kg = round(weight_kg - firm_kg, 1)

    top_fresh = next((b for b in ranked_buyers if b["category"] in ("retailer", "hotel", "fpo")), ranked_buyers[0] if ranked_buyers else None)
    top_proc = next((b for b in ranked_buyers if b["category"] == "processor"), ranked_buyers[0] if ranked_buyers else None)

    rescue_plan: List[str] = []
    if damage_pct >= 5.0 and soft_kg >= 1.0:
        rescue_plan.append(
            f"1. Sort immediately: separate ~{soft_kg:g} kg bruised/soft fruits from ~{firm_kg:g} kg firm tomatoes (stops rot spreading)."
        )
        if top_fresh:
            rescue_plan.append(
                f"2. Sell firm {firm_kg:g} kg today to {top_fresh['name']} (~₹{top_fresh['price_band_min_inr']}–{top_fresh['price_band_max_inr']}/kg)."
            )
        if top_proc:
            rescue_plan.append(
                f"3. Send soft {soft_kg:g} kg to {top_proc['name']} (~₹{top_proc['price_band_min_inr']}–{top_proc['price_band_max_inr']}/kg) instead of dumping."
            )
    else:
        if ranked_buyers:
            best = ranked_buyers[0]
            rescue_plan.append(
                f"1. Contact {best['name']} ({best['distance_km']} km, ~{best['travel_time_mins']} min away) right now."
            )
        rescue_plan.append("2. Pack in shallow vented crates (no washing before dispatch) and transport before afternoon heat peaks.")
        rescue_plan.append("3. If pickup is delayed > 4 hours, move crate to shade with damp gunny cloth on sides.")

    return {
        "crate_id": crate_id,
        "crate_label": crate["label"],
        "rescue_triggered": triggered,
        "trigger_reason": (
            f"High spoilage risk / ~{hours_left:g}h–{eval_res['shelf_life_max_days']*24:g}h remaining window"
            if triggered
            else "Preventive backup options (crate is not critical yet)"
        ),
        "shelf_life_label": eval_res["shelf_life_label"],
        "risk": eval_res["risk"],
        "weight_kg": weight_kg,
        "estimated_grade": grade,
        "rescue_plan": rescue_plan,
        "ranked_buyers": ranked_buyers,
        "buyer_directory_source": SourceBadge.SAMPLE.value,
    }
