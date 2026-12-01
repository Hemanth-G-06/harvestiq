from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.db.store import LocalEmulatorStore, get_store
from app.schemas.models import SellCategory, SourceBadge
from app.services.decision_engine import evaluate_crate_shelf_life
from app.services.market_engine import SampleMarketAdapter, compute_market_net_return


def _score_schedule(assignments: List[Dict[str, Any]]) -> float:
    trip_counts: Dict[str, int] = {}
    for it in assignments:
        key = f"{it['market']['market_id']}::{it['day_slot']}"
        trip_counts[key] = trip_counts.get(key, 0) + 1

    total = 0.0
    for it in assignments:
        ev = it["crate"]
        key = f"{it['market']['market_id']}::{it['day_slot']}"
        share = max(1, trip_counts.get(key, 1))
        res = compute_market_net_return(
            it["market"],
            weight_kg=ev["weight_kg"],
            grade=ev["estimated_grade"],
            risk=ev["risk"],
            shared_crates_in_trip=share,
        )
        total += res["net_return_total_inr"]
    return round(total, 2)


def optimize_split_sale_plan(
    uid: str,
    user: Optional[Dict[str, Any]] = None,
    store: Optional[LocalEmulatorStore] = None,
) -> Dict[str, Any]:
    """
    Dynamic Split-Sale Optimizer:
    1. Evaluates all active crates via Decision Engine (deadlines & grade).
    2. Computes baseline: "Sell all active crates today at nearest market (1 shared trip)".
    3. Runs deadline-constrained greedy assignment + multi-market shared-vehicle pooling
       (guaranteed to never underperform the nearest-market baseline).
    """
    store = store or get_store()
    crates = store.list("crates", {"uid": uid, "status": "active"})
    if not crates:
        return {
            "plan": [],
            "combined_net_return_inr": 0.0,
            "baseline_nearest_market_name": "Local Mandi",
            "baseline_nearest_market_inr": 0.0,
            "extra_earned_inr": 0.0,
            "summary_headline": "No active crates to plan yet.",
            "algorithm_note": "Deadline-constrained greedy + shared-vehicle trip consolidation.",
            "price_source": SourceBadge.SAMPLE.value,
            "calculation_source": SourceBadge.ESTIMATE.value,
        }

    evals = [evaluate_crate_shelf_life(c, user=user, store=store) for c in crates]
    evals.sort(key=lambda e: (e["shelf_life_min_days"], -e["weight_kg"]))

    markets = SampleMarketAdapter().get_markets_with_prices(store)
    nearest_market = min(markets, key=lambda m: float(m["distance_km"]))

    # Baseline: sell everything at nearest market today (1 shared trip)
    baseline_schedule = [
        {"crate": ev, "market": nearest_market, "day_slot": "Today", "hold": False}
        for ev in evals
    ]
    baseline_total = _score_schedule(baseline_schedule)

    def _allowed_slots(ev: Dict[str, Any]) -> List[str]:
        cat = ev["category"]
        if cat == SellCategory.SELL_FIRST.value:
            return ["Today"]
        if cat == SellCategory.SELL_SOON.value:
            return ["Today", "Tomorrow"] if ev["shelf_life_max_days"] >= 2.5 else ["Today"]
        return ["Hold (recheck 24h)", "Tomorrow"]

    def _feasible_markets(ev: Dict[str, Any]) -> List[Dict[str, Any]]:
        max_days = ev["shelf_life_max_days"]
        feas = [
            m
            for m in markets
            if not (float(m["distance_km"]) > 80.0 and max_days < 1.5)
        ]
        return feas or [nearest_market]

    # Seed Candidate A: Per-crate best with optimistic sharing
    best_schedule: List[Dict[str, Any]] = [
        {
            "crate": ev,
            "market": max(
                _feasible_markets(ev),
                key=lambda m: compute_market_net_return(
                    m, ev["weight_kg"], ev["estimated_grade"], ev["risk"],
                    shared_crates_in_trip=max(1, min(len(evals), 2 if float(m["distance_km"]) > 40 else 1)),
                )["net_return_total_inr"],
            ),
            "day_slot": _allowed_slots(ev)[0],
            "hold": ev["category"] == SellCategory.HOLD.value,
        }
        for ev in evals
    ]
    best_score = _score_schedule(best_schedule)

    # Seed Candidate B & C: Pool sellable crates on shared trips per candidate market
    for pool_m in markets:
        for combine_sell_soon_today in (False, True):
            cand_sched = []
            for ev in evals:
                if float(pool_m["distance_km"]) > 80.0 and ev["shelf_life_max_days"] < 1.5:
                    chosen_m = nearest_market
                    slot = "Today"
                    is_hold = False
                else:
                    chosen_m = pool_m
                    if ev["category"] == SellCategory.SELL_FIRST.value:
                        slot = "Today"
                        is_hold = False
                    elif ev["category"] == SellCategory.HOLD.value:
                        slot = "Hold (recheck 24h)"
                        is_hold = True
                    else:
                        slot = (
                            "Today"
                            if combine_sell_soon_today
                            else ("Tomorrow" if any(e["category"] == SellCategory.HOLD.value for e in evals) else "Today")
                        )
                        is_hold = False
                cand_sched.append({"crate": ev, "market": chosen_m, "day_slot": slot, "hold": is_hold})
            s = _score_schedule(cand_sched)
            if s > best_score:
                best_score = s
                best_schedule = cand_sched

    # Local 1-crate & slot refinement (coordinate ascent)
    improved = True
    while improved:
        improved = False
        for item in best_schedule:
            ev = item["crate"]
            orig_m, orig_slot, orig_hold = item["market"], item["day_slot"], item["hold"]
            for cand_m in _feasible_markets(ev):
                for cand_slot in _allowed_slots(ev):
                    item["market"] = cand_m
                    item["day_slot"] = cand_slot
                    item["hold"] = cand_slot == "Hold (recheck 24h)"
                    cand_score = _score_schedule(best_schedule)
                    if cand_score > best_score + 0.5:
                        best_score = cand_score
                        orig_m, orig_slot, orig_hold = cand_m, cand_slot, item["hold"]
                        improved = True
                    else:
                        item["market"], item["day_slot"], item["hold"] = orig_m, orig_slot, orig_hold

    # Guarantee never worse than baseline
    if best_score < baseline_total:
        best_schedule = baseline_schedule
        best_score = baseline_total

    trip_groups: Dict[str, List[str]] = {}
    for it in best_schedule:
        key = f"{it['market']['market_id']}::{it['day_slot']}"
        trip_groups.setdefault(key, []).append(it["crate"]["label"])

    plan_rows: List[Dict[str, Any]] = []
    combined_net = 0.0
    for it in best_schedule:
        ev = it["crate"]
        m = it["market"]
        key = f"{m['market_id']}::{it['day_slot']}"
        co_crates = trip_groups.get(key, [])
        share = max(1, len(co_crates))
        calc = compute_market_net_return(
            m,
            weight_kg=ev["weight_kg"],
            grade=ev["estimated_grade"],
            risk=ev["risk"],
            shared_crates_in_trip=share,
        )
        combined_net += calc["net_return_total_inr"]

        if it["hold"]:
            instruction = f"{ev['label']} → Hold in cool shade, recheck in 24 h (projected best: {m['name']} ~₹{calc['net_return_total_inr']:.0f})"
        elif share > 1:
            others = [lbl for lbl in co_crates if lbl != ev["label"]]
            instruction = f"{ev['label']} → {m['name']} {it['day_slot'].lower()} with {', '.join(others)} (shared truck)"
        else:
            instruction = f"{ev['label']} → {m['name']} {it['day_slot'].lower()}"

        plan_rows.append(
            {
                "crate_id": ev["crate_id"],
                "crate_label": ev["label"],
                "category": ev["category"],
                "shelf_life_label": ev["shelf_life_label"],
                "weight_kg": ev["weight_kg"],
                "grade": ev["estimated_grade"],
                "action": "HOLD" if it["hold"] else "SELL",
                "day_slot": it["day_slot"],
                "target_market_id": m["market_id"],
                "target_market_name": m["name"],
                "shared_trip_crates": share,
                "transport_share_inr": calc["transport_total_inr"],
                "expected_net_return_inr": calc["net_return_total_inr"],
                "expected_net_per_kg": calc["net_return_per_kg"],
                "instruction": instruction,
            }
        )

    combined_net = round(combined_net, 2)
    extra_earned = round(combined_net - baseline_total, 2)

    return {
        "plan": plan_rows,
        "combined_net_return_inr": combined_net,
        "baseline_nearest_market_name": nearest_market["name"],
        "baseline_nearest_market_inr": baseline_total,
        "extra_earned_inr": extra_earned,
        "summary_headline": (
            f"You earn ₹{extra_earned:,.0f} more than selling all crates at {nearest_market['name']}!"
            if extra_earned > 0
            else f"Nearest market ({nearest_market['name']}) matches optimal net return."
        ),
        "algorithm_note": "Deadline-constrained greedy + shared-vehicle trip consolidation (upgradeable to MILP/OR-Tools for >100 crates).",
        "price_source": SourceBadge.SAMPLE.value,
        "calculation_source": SourceBadge.ESTIMATE.value,
    }
