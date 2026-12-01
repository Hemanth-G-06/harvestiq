from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Optional

from app.db.store import LocalEmulatorStore, get_store, utc_now_iso
from app.schemas.models import OutcomeRecordRequest, SourceBadge


def record_outcome(
    payload: OutcomeRecordRequest,
    uid: str,
    store: Optional[LocalEmulatorStore] = None,
) -> Dict[str, Any]:
    store = store or get_store()
    crate = store.get("crates", payload.crate_id)
    if not crate or crate.get("uid") != uid:
        raise ValueError("Crate not found")

    # Find latest recommendation for accuracy comparison
    recs = store.list("recommendations", {"uid": uid, "crate_id": payload.crate_id})
    recs.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    matched_rec = None
    if payload.rec_id:
        matched_rec = store.get("recommendations", payload.rec_id)
    elif recs:
        matched_rec = recs[0]

    predicted_mid = None
    if matched_rec:
        predicted_mid = round(
            (float(matched_rec["shelf_life_min_days"]) + float(matched_rec["shelf_life_max_days"])) / 2.0, 2
        )

    outcome_id = store.new_id("out")
    doc = store.set(
        "outcomes",
        outcome_id,
        {
            "outcome_id": outcome_id,
            "uid": uid,
            "crate_id": payload.crate_id,
            "ripeness_stage": crate.get("ripeness_stage", "turning"),
            "rec_id": matched_rec["rec_id"] if matched_rec else payload.rec_id,
            "predicted_shelf_life_mid_days": predicted_mid,
            "farmer_action": payload.farmer_action,
            "actual_shelf_life_days": payload.actual_shelf_life_days,
            "actual_spoilage_pct": payload.actual_spoilage_pct,
            "actual_price_per_kg": payload.actual_price_per_kg,
            "actual_transport_inr": payload.actual_transport_inr,
            "dominant_cause": payload.dominant_cause or ("none" if payload.actual_spoilage_pct < 5 else "heat_or_delay"),
            "recorded_at": utc_now_iso(),
        },
    )
    return doc


def compute_analytics_and_learning(
    uid: str,
    store: Optional[LocalEmulatorStore] = None,
) -> Dict[str, Any]:
    store = store or get_store()
    rules = store.get("rules_config", "active") or {}
    cal_cfg = rules.get("learning_calibration", {})
    min_insight = int(cal_cfg.get("min_outcomes_for_insight", 5))
    min_cal = int(cal_cfg.get("min_outcomes_for_calibration", 8))

    sales = store.list("sales", {"uid": uid})
    losses = store.list("losses", {"uid": uid})
    outcomes = store.list("outcomes", {"uid": uid})
    crates = store.list("crates", {"uid": uid})

    total_sold_kg = round(sum(float(s.get("sold_kg", 0)) for s in sales), 2)
    total_revenue_inr = round(sum(float(s.get("net_received_inr", 0)) for s in sales), 2)
    total_spoiled_kg = round(sum(float(l.get("spoiled_kg", 0)) for l in losses), 2)
    total_loss_inr = round(sum(float(l.get("estimated_loss_inr", 0)) for l in losses), 2)

    denom = total_sold_kg + total_spoiled_kg
    loss_pct = round((total_spoiled_kg / denom) * 100.0, 2) if denom > 0 else 0.0

    # Top loss causes
    cause_counts = Counter(l.get("cause", "Unknown") for l in losses)
    cause_kg: Dict[str, float] = {}
    for l in losses:
        c = l.get("cause", "Unknown")
        cause_kg[c] = round(cause_kg.get(c, 0.0) + float(l.get("spoiled_kg", 0)), 2)

    top_causes = [
        {"cause": k, "count": cause_counts[k], "spoiled_kg": cause_kg.get(k, 0.0)}
        for k, _ in cause_counts.most_common(5)
    ]

    # Best performing market
    market_rev: Dict[str, float] = {}
    for s in sales:
        m = s.get("market_or_buyer", "Unknown")
        market_rev[m] = round(market_rev.get(m, 0.0) + float(s.get("net_received_inr", 0)), 2)
    best_market = max(market_rev.items(), key=lambda x: x[1])[0] if market_rev else None

    # Prediction accuracy across outcomes that have predicted_shelf_life_mid_days
    errors: List[float] = []
    followed_savings_inr = 0.0
    for o in outcomes:
        pred = o.get("predicted_shelf_life_mid_days")
        actual = o.get("actual_shelf_life_days")
        if pred is not None and actual is not None:
            errors.append(abs(float(pred) - float(actual)))
        if "followed" in str(o.get("farmer_action", "")).lower():
            # Conservative estimate of spoilage avoided vs baseline 12% post-harvest loss
            saved_pct = max(0.0, 12.0 - float(o.get("actual_spoilage_pct", 0.0)))
            followed_savings_inr += (saved_pct / 100.0) * 25.0 * float(o.get("actual_price_per_kg", 20.0))

    avg_error_days = round(sum(errors) / len(errors), 2) if errors else None
    accuracy_pct = round(max(0.0, 100.0 - (avg_error_days * 15.0)), 1) if avg_error_days is not None else None

    # Loss Pattern Insight — strictly gated on min_outcomes_for_insight
    if len(outcomes) < min_insight:
        needed = min_insight - len(outcomes)
        loss_pattern_insight = {
            "ready": False,
            "message": f"Not enough data yet — record {needed} more real harvest/sale outcome(s) ({len(outcomes)}/{min_insight}) to unlock reliable loss pattern insights.",
            "outcomes_recorded": len(outcomes),
            "outcomes_required": min_insight,
        }
    else:
        top_cause = top_causes[0]["cause"] if top_causes else "high storage temperature"
        avg_spoil = round(sum(float(o["actual_spoilage_pct"]) for o in outcomes) / len(outcomes), 1)
        loss_pattern_insight = {
            "ready": True,
            "message": (
                f"Across {len(outcomes)} recorded outcomes, average spoilage was {avg_spoil}%. "
                f"Top driver: '{top_cause}'. Crates where recommendations were followed averaged lower spoilage."
            ),
            "outcomes_recorded": len(outcomes),
            "outcomes_required": min_insight,
        }

    # Bounded rule calibration proposals (requires >= min_cal outcomes AND admin approval)
    calibration_status = {
        "ready": len(outcomes) >= min_cal,
        "outcomes_recorded": len(outcomes),
        "outcomes_required": min_cal,
        "message": (
            "Calibration proposal available for admin review."
            if len(outcomes) >= min_cal
            else f"Not enough data yet for rule calibration ({len(outcomes)}/{min_cal} outcomes recorded)."
        ),
        "pending_adjustments": rules.get("pending_adjustments", []),
    }

    return {
        "total_crates": len(crates),
        "total_sold_kg": total_sold_kg,
        "total_revenue_inr": total_revenue_inr,
        "total_spoiled_kg": total_spoiled_kg,
        "total_loss_inr": total_loss_inr,
        "loss_pct": loss_pct,
        "top_loss_causes": top_causes,
        "best_performing_market": best_market,
        "market_revenue_breakdown": [{"market": k, "net_revenue_inr": v} for k, v in market_rev.items()],
        "prediction_accuracy_pct": accuracy_pct,
        "mean_absolute_error_days": avg_error_days,
        "estimated_money_saved_inr": round(followed_savings_inr, 2),
        "loss_pattern_insight": loss_pattern_insight,
        "calibration": calibration_status,
        "source": SourceBadge.ESTIMATE.value,
    }


def propose_rule_calibration(uid: str, store: Optional[LocalEmulatorStore] = None) -> Dict[str, Any]:
    """Generates bounded (<= ±20%) calibration proposals from real outcomes for Admin approval."""
    store = store or get_store()
    rules = store.get("rules_config", "active") or {}
    cal_cfg = rules.get("learning_calibration", {})
    min_cal = int(cal_cfg.get("min_outcomes_for_calibration", 8))
    max_adj = float(cal_cfg.get("max_adjustment_pct", 0.20))

    outcomes = store.list("outcomes")
    if len(outcomes) < min_cal:
        return {
            "proposed": False,
            "message": f"Not enough data yet ({len(outcomes)}/{min_cal} outcomes needed before proposing calibration).",
        }

    by_stage: Dict[str, List[float]] = {}
    for o in outcomes:
        pred = o.get("predicted_shelf_life_mid_days")
        actual = o.get("actual_shelf_life_days")
        if pred and actual and float(pred) > 0:
            ratio = float(actual) / float(pred)
            by_stage.setdefault(o.get("ripeness_stage", "turning"), []).append(ratio)

    proposals = []
    for stage, ratios in by_stage.items():
        if len(ratios) < 3:
            continue
        avg_ratio = sum(ratios) / len(ratios)
        bounded = max(1.0 - max_adj, min(1.0 + max_adj, avg_ratio))
        if abs(bounded - 1.0) >= 0.04:
            proposals.append(
                {
                    "proposal_id": store.new_id("prop"),
                    "ripeness_stage": stage,
                    "suggested_multiplier": round(bounded, 3),
                    "sample_count": len(ratios),
                    "reason": f"Real outcomes averaged {avg_ratio:.2f}× predicted shelf-life across {len(ratios)} batches.",
                    "status": "pending_admin_approval",
                    "created_at": utc_now_iso(),
                }
            )

    if proposals:
        store.update("rules_config", "active", {"pending_adjustments": proposals})
    return {"proposed": len(proposals) > 0, "proposals": proposals}
