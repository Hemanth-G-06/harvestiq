from __future__ import annotations

import json
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.config import load_platform_rules
from app.db.database import Database, get_db, new_id, utc_now_iso
from app.modules.fresh_guard.risk_engine import assess_batch_freshness
from app.modules.mandi_connect.service import calculate_net_return_comparison, list_mandis_and_prices


def _days_since_harvest(harvest_date_str: str) -> int:
    try:
        hd = date.fromisoformat(harvest_date_str[:10])
        return max(0, (datetime.now(timezone.utc).date() - hd).days)
    except Exception:
        return 0


def _compute_split_for_batch(
    qty_kg: float,
    options: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    If top buyer offer or market capacity is smaller than batch quantity,
    splits remaining quantity across ranked targets greedily by net_return_per_kg.
    """
    if not options:
        return []
    remaining = qty_kg
    splits: List[Dict[str, Any]] = []
    for opt in options:
        if remaining <= 0.01:
            break
        cap = float(opt.get("capacity_kg") or remaining)
        if cap <= 0:
            continue
        alloc = round(min(remaining, cap), 2)
        ratio = alloc / max(0.01, float(opt["quantity_kg"]))
        # Recompute net for allocated qty cleanly
        gross = float(opt["selling_price_per_kg"]) * alloc
        transport = float(opt["transport_cost_inr"]) * (1.0 if opt["target_type"] == "mandi" else min(1.0, ratio))
        commission = gross * (float(opt["commission_pct"]) / 100.0)
        q_disc = gross * (float(opt["quality_discount_pct"]) / 100.0)
        net_total = round(gross - transport - commission - q_disc, 2)
        splits.append({
            "target_type": opt["target_type"],
            "target_id": opt["target_id"],
            "target_name": opt["name"],
            "allocated_kg": alloc,
            "selling_price_per_kg": opt["selling_price_per_kg"],
            "transport_cost_inr": round(transport, 2),
            "commission_inr": round(commission, 2),
            "quality_discount_inr": round(q_disc, 2),
            "expected_net_inr": net_total,
            "expected_net_per_kg": round(net_total / alloc, 2),
            "price_source": opt["price_source"],
        })
        remaining = round(remaining - alloc, 2)
    return splits


def generate_optimizer_plan(
    user: Dict[str, Any],
    db: Optional[Database] = None,
    persist: bool = True,
) -> Dict[str, Any]:
    db = db or get_db()
    uid = user["uid"]
    rules = load_platform_rules()
    opt_cfg = rules.get("harvest_optimizer", {})
    weights = opt_cfg.get("weights", {"urgency_weight": 0.45, "net_return_weight": 0.40, "demand_fit_weight": 0.15})
    cat_thresh = opt_cfg.get("category_thresholds", {"sell_first_max_days": 2.0, "sell_soon_max_days": 5.0})

    w_u = float(weights.get("urgency_weight", 0.45))
    w_n = float(weights.get("net_return_weight", 0.40))
    w_d = float(weights.get("demand_fit_weight", 0.15))

    if user["role"] == "admin":
        batches = db.query_all(
            "SELECT * FROM batches WHERE status IN ('active', 'partial') AND remaining_weight_kg > 0 ORDER BY created_at DESC"
        )
    else:
        batches = db.query_all(
            "SELECT * FROM batches WHERE uid = ? AND status IN ('active', 'partial') AND remaining_weight_kg > 0 ORDER BY created_at DESC",
            (uid,),
        )

    if not batches:
        return {
            "recommendations": [],
            "summary": {
                "total_batches": 0,
                "total_remaining_kg": 0.0,
                "optimized_total_net_inr": 0.0,
                "baseline_nearest_market_name": None,
                "baseline_total_net_inr": 0.0,
                "extra_vs_baseline_inr": 0.0,
                "headline": "No active batches registered yet. Register a batch in HarvestVision to optimize sales.",
            },
            "weights": weights,
            "rule_source": opt_cfg.get("source", "TO BE VERIFIED against ICAR/NHB guidance"),
        }

    # Check SmartLogistics transport options (user/admin entered) for custom rate baseline
    vehicles = db.query_all("SELECT * FROM transport_options WHERE available = 1 ORDER BY rate_per_km_inr ASC")
    custom_rate = user.get("transport_rate_override_inr_km")
    if custom_rate is None and vehicles:
        custom_rate = float(vehicles[0]["rate_per_km_inr"])

    mandi_data = list_mandis_and_prices(db=db)
    mandis_with_prices = [m for m in mandi_data["mandis"] if m.get("prices")]
    nearest_mandi = min(mandis_with_prices, key=lambda m: float(m["distance_km"])) if mandis_with_prices else None

    # Pre-assess freshness & market options for each batch
    batch_contexts: List[Dict[str, Any]] = []
    target_trip_counts: Dict[str, int] = {}

    for b in batches:
        fg = assess_batch_freshness(b, user=user, db=db, persist=False)
        qty = float(b["remaining_weight_kg"])
        mkt_comp = calculate_net_return_comparison(
            quantity_kg=qty,
            grade=b["grade"],
            risk_level=fg["risk_level"],
            transport_rate_per_km=custom_rate,
            shared_trips_count=1,
            db=db,
        )
        best = mkt_comp["best_net_option"]
        if best:
            target_trip_counts[best["target_id"]] = target_trip_counts.get(best["target_id"], 0) + 1
        batch_contexts.append({"batch": b, "fg": fg, "qty": qty, "mkt_comp": mkt_comp})

    recommendations: List[Dict[str, Any]] = []
    optimized_total_net = 0.0
    baseline_total_net = 0.0

    for ctx in batch_contexts:
        b = ctx["batch"]
        fg = ctx["fg"]
        qty = ctx["qty"]

        # Recompute with shared trip pooling if multiple batches go to same target market
        initial_best = ctx["mkt_comp"]["best_net_option"]
        shared_count = target_trip_counts.get(initial_best["target_id"], 1) if initial_best else 1
        mkt_comp = calculate_net_return_comparison(
            quantity_kg=qty,
            grade=b["grade"],
            risk_level=fg["risk_level"],
            transport_rate_per_km=custom_rate,
            shared_trips_count=shared_count,
            db=db,
        )
        options = mkt_comp["options"]
        best = mkt_comp["best_net_option"]

        # Compute split-sale plan across options if best option cap < qty or multi-option improves net
        splits = _compute_split_for_batch(qty, options)
        split_total_net = round(sum(s["expected_net_inr"] for s in splits), 2) if splits else 0.0
        best_single_net = float(best["net_return_total_inr"]) if best else 0.0

        use_split = len(splits) > 1 or (split_total_net > best_single_net + 1.0)
        expected_net_inr = split_total_net if (splits and use_split) else best_single_net
        expected_net_per_kg = round(expected_net_inr / qty, 2) if qty > 0 else 0.0

        # Nearest market baseline (selling all batches at nearest market in 1 shared trip)
        nearest_opt = None
        if nearest_mandi:
            nearest_comp = calculate_net_return_comparison(
                quantity_kg=qty,
                grade=b["grade"],
                risk_level=fg["risk_level"],
                transport_rate_per_km=custom_rate,
                shared_trips_count=len(batches),
                db=db,
            )
            nearest_opt = next((o for o in nearest_comp["options"] if o["target_id"] == nearest_mandi["market_id"]), None)
        baseline_net = float(nearest_opt["net_return_total_inr"]) if nearest_opt else expected_net_inr

        optimized_total_net += expected_net_inr
        baseline_total_net += baseline_net
        extra_vs_baseline = round(expected_net_inr - baseline_net, 2)

        # Scoring
        d_min = float(fg["days_left_min"])
        d_max = float(fg["days_left_max"])
        mid_days = (d_min + d_max) / 2.0
        age_days = _days_since_harvest(b["harvest_date"])

        risk_base = {"High": 90.0, "Medium": 55.0, "Low": 20.0}.get(fg["risk_level"], 50.0)
        days_urgency = max(0.0, min(100.0, (7.0 - d_min) / 7.0 * 100.0))
        urgency_score = round(min(100.0, 0.55 * risk_base + 0.35 * days_urgency + 0.10 * min(100.0, age_days * 15.0)), 2)

        net_return_score = round(max(0.0, min(100.0, (expected_net_per_kg / 35.0) * 100.0)), 2) if best else 0.0
        demand_fit_score = (
            round(min(100.0, (float(best["capacity_kg"]) / max(1.0, qty)) * 100.0), 2) if best else 0.0
        )
        total_score = round(w_u * urgency_score + w_n * net_return_score + w_d * demand_fit_score, 2)

        sell_first_max = float(cat_thresh.get("sell_first_max_days", 2.0))
        sell_soon_max = float(cat_thresh.get("sell_soon_max_days", 5.0))
        if d_min <= 1.5 or mid_days <= sell_first_max or fg["risk_level"] == "High":
            category = "SELL FIRST"
            when_to_sell = "Today (Immediate dispatch)"
        elif mid_days <= sell_soon_max or d_min <= 3.0:
            category = "SELL SOON"
            when_to_sell = "Within 24–48 hours"
        else:
            category = "HOLD"
            when_to_sell = "Hold in cool shade; recheck in 24h"

        target_name = (
            " + ".join(f"{s['target_name']} ({s['allocated_kg']} kg)" for s in splits)
            if (use_split and len(splits) > 1)
            else (best["name"] if best else "No market prices entered yet")
        )
        target_type = "split" if (use_split and len(splits) > 1) else (best["target_type"] if best else "none")
        target_id = best["target_id"] if best else "none"

        why_list = [
            f"Category '{category}': estimated {fg['days_left_range_label']} left ({fg['risk_level']} risk, {fg['confidence']} confidence).",
            f"Harvested {age_days} day(s) ago · Grade {b['grade']} ({b['grade_source']}) · {qty} kg remaining.",
        ]
        if best:
            why_list.append(
                f"Best net option: {target_name} yielding ₹{expected_net_per_kg}/kg (₹{expected_net_inr:.0f} total net)."
            )
            if shared_count > 1:
                why_list.append(f"Shared transport across {shared_count} batches reduces trip cost per batch.")
            if len(splits) > 1:
                why_list.append(f"Split-sale suggested because top buyer/market capacity is capped below {qty} kg.")
            if mkt_comp.get("highest_price_not_best_net") and mkt_comp.get("highest_price_warning"):
                why_list.append(mkt_comp["highest_price_warning"])
        else:
            why_list.append("No market prices or buyer offers available yet — enter MANUAL prices in MandiConnect or enable Admin Test Mode.")

        inputs_snapshot = {
            "batch_id": b["batch_id"],
            "remaining_weight_kg": qty,
            "grade": b["grade"],
            "ripeness_stage": b["ripeness_stage"],
            "days_since_harvest": age_days,
            "freshness_risk": fg["risk_level"],
            "days_left_min": d_min,
            "days_left_max": d_max,
            "freshness_confidence": fg["confidence"],
            "weighted_temp_c": fg["weighted_temp_c"],
            "shared_trip_count": shared_count,
            "weights": {"urgency": w_u, "net_return": w_n, "demand_fit": w_d},
            "best_option": best,
            "baseline_nearest_market": nearest_opt,
        }

        formula_steps = [
            f"1. Urgency Score = 0.55×Risk({risk_base}) + 0.35×DaysLeft({days_urgency:.1f}) + 0.10×Age({min(100.0, age_days*15.0):.1f}) = {urgency_score}",
            f"2. Net Return Score = min(100, ({expected_net_per_kg} / 35.0) × 100) = {net_return_score}",
            f"3. Demand Fit Score = {demand_fit_score}",
            f"4. Weighted Total = {w_u}×{urgency_score} + {w_n}×{net_return_score} + {w_d}×{demand_fit_score} = {total_score}",
        ]
        if best:
            formula_steps.append(
                f"5. Net Return = Gross(₹{best['gross_total_inr']}) − Transport(₹{best['transport_cost_inr']}) − Commission(₹{best['commission_inr']}) − QualityDiscount(₹{best['quality_discount_inr']}) = ₹{expected_net_inr:.2f}"
            )

        rec_id = new_id("rec")
        now = utc_now_iso()
        if persist:
            db.execute(
                """
                INSERT INTO recommendations (
                    rec_id, uid, batch_id, category, urgency_score, net_return_score, total_score,
                    best_market_or_buyer, best_target_type, best_target_id, when_to_sell,
                    expected_net_inr, expected_net_per_kg, inputs_json, formula_steps_json,
                    why_json, split_plan_json, baseline_nearest_inr, extra_vs_baseline_inr, source, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ESTIMATE', ?)
                """,
                (
                    rec_id,
                    uid,
                    b["batch_id"],
                    category,
                    urgency_score,
                    net_return_score,
                    total_score,
                    target_name,
                    target_type,
                    target_id,
                    when_to_sell,
                    round(expected_net_inr, 2),
                    expected_net_per_kg,
                    json.dumps(inputs_snapshot),
                    json.dumps(formula_steps),
                    json.dumps(why_list),
                    json.dumps(splits),
                    round(baseline_net, 2),
                    extra_vs_baseline,
                    now,
                ),
            )

        recommendations.append({
            "rec_id": rec_id,
            "batch_id": b["batch_id"],
            "batch_name": b["batch_name"],
            "variety": b["variety"],
            "grade": b["grade"],
            "remaining_weight_kg": qty,
            "category": category,
            "when_to_sell": when_to_sell,
            "risk_level": fg["risk_level"],
            "days_left_range_label": fg["days_left_range_label"],
            "confidence": fg["confidence"],
            "urgency_score": urgency_score,
            "net_return_score": net_return_score,
            "total_score": total_score,
            "best_market_or_buyer": target_name,
            "best_target_type": target_type,
            "best_target_id": target_id,
            "expected_net_inr": round(expected_net_inr, 2),
            "expected_net_per_kg": expected_net_per_kg,
            "baseline_nearest_inr": round(baseline_net, 2),
            "extra_vs_baseline_inr": extra_vs_baseline,
            "split_plan": splits,
            "why": why_list,
            "calculation": {
                "inputs": inputs_snapshot,
                "formula_steps": formula_steps,
            },
            "source": "ESTIMATE",
            "price_source": best["price_source"] if best else "MANUAL",
            "created_at": now,
        })

    cat_order = {"SELL FIRST": 0, "SELL SOON": 1, "HOLD": 2}
    recommendations.sort(key=lambda r: (cat_order.get(r["category"], 3), -r["total_score"]))

    optimized_total_net = round(optimized_total_net, 2)
    baseline_total_net = round(baseline_total_net, 2)
    extra_total = round(optimized_total_net - baseline_total_net, 2)
    nearest_name = nearest_mandi["name"] if nearest_mandi else "Nearest Market"

    headline = (
        f"You earn ₹{extra_total:,.0f} more than selling everything at {nearest_name}!"
        if extra_total > 0
        else (
            f"Nearest market ({nearest_name}) matches optimal net return (₹{optimized_total_net:,.0f})."
            if mandis_with_prices
            else "Enter market prices or buyer offers in MandiConnect to compute net returns."
        )
    )

    return {
        "recommendations": recommendations,
        "summary": {
            "total_batches": len(recommendations),
            "total_remaining_kg": round(sum(r["remaining_weight_kg"] for r in recommendations), 2),
            "optimized_total_net_inr": optimized_total_net,
            "baseline_nearest_market_name": nearest_name,
            "baseline_total_net_inr": baseline_total_net,
            "extra_vs_baseline_inr": extra_total,
            "headline": headline,
        },
        "weights": weights,
        "rule_source": opt_cfg.get("source", "TO BE VERIFIED against ICAR/NHB guidance"),
    }


def list_recommendation_history(uid: str, role: str = "farmer", limit: int = 30, db: Optional[Database] = None) -> List[Dict[str, Any]]:
    db = db or get_db()
    if role == "admin":
        rows = db.query_all("SELECT * FROM recommendations ORDER BY created_at DESC LIMIT ?", (limit,))
    else:
        rows = db.query_all("SELECT * FROM recommendations WHERE uid = ? ORDER BY created_at DESC LIMIT ?", (uid, limit))
    for r in rows:
        r["inputs"] = json.loads(r.pop("inputs_json", "{}"))
        r["formula_steps"] = json.loads(r.pop("formula_steps_json", "[]"))
        r["why"] = json.loads(r.pop("why_json", "[]"))
        r["split_plan"] = json.loads(r.pop("split_plan_json", "[]"))
    return rows
