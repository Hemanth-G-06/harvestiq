from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.db.store import LocalEmulatorStore, get_store, utc_now_iso
from app.schemas.models import ConfidenceLevel, MoistureSensorType, RiskLevel, SellCategory, SourceBadge


def _parse_days_since_harvest(harvest_date_str: str) -> float:
    try:
        hd = date.fromisoformat(harvest_date_str[:10])
        delta = (datetime.now(timezone.utc).date() - hd).days
        return max(0.0, float(delta))
    except Exception:
        return 0.0


def _pick_temp_band(bands: List[Dict[str, Any]], temp_c: float) -> Dict[str, Any]:
    for b in bands:
        if float(b["min_c"]) <= temp_c <= float(b["max_c"]):
            return b
    if temp_c < float(bands[0]["min_c"]):
        return bands[0]
    return bands[-1]


def evaluate_crate_shelf_life(
    crate: Dict[str, Any],
    user: Optional[Dict[str, Any]] = None,
    store: Optional[LocalEmulatorStore] = None,
) -> Dict[str, Any]:
    store = store or get_store()
    rules = store.get("rules_config", "active") or {}
    crate_id = crate["crate_id"]
    uid = crate["uid"]

    # Fetch valid readings for this crate (most recent first)
    all_readings = [
        r
        for r in store.list("readings", {"uid": uid, "crate_id": crate_id})
        if r.get("is_valid", True)
    ]
    all_readings.sort(key=lambda r: r.get("recorded_at", ""), reverse=True)

    # Also inspect any device linked to this crate if crate-specific readings are absent
    if not all_readings and crate.get("device_id"):
        all_readings = [
            r
            for r in store.list("readings", {"uid": uid, "device_id": crate["device_id"]})
            if r.get("is_valid", True)
        ]
        all_readings.sort(key=lambda r: r.get("recorded_at", ""), reverse=True)

    # Time-weighted average (exponential decay favoring recent readings)
    temps: List[Tuple[float, float]] = []
    hums: List[Tuple[float, float]] = []
    sources_seen: List[str] = []
    for idx, r in enumerate(all_readings[:24]):
        weight = 1.0 / (1.0 + idx * 0.25)
        if r.get("temperature_c") is not None:
            temps.append((float(r["temperature_c"]), weight))
        if r.get("humidity_pct") is not None:
            hums.append((float(r["humidity_pct"]), weight))
        if r.get("source"):
            sources_seen.append(r["source"])

    if temps:
        avg_temp = sum(v * w for v, w in temps) / sum(w for _, w in temps)
        latest_temp = temps[0][0]
    else:
        avg_temp = 26.0
        latest_temp = None

    if hums:
        avg_hum = sum(v * w for v, w in hums) / sum(w for _, w in hums)
        latest_hum = hums[0][0]
    else:
        avg_hum = 80.0
        latest_hum = None

    primary_source = sources_seen[0] if sources_seen else SourceBadge.MANUAL.value

    ripeness = crate.get("ripeness_stage", "turning")
    stage_cfg = (rules.get("ripeness_stages", {}) or {}).get(ripeness) or (
        rules.get("ripeness_stages", {}) or {}
    ).get("turning", {})
    bands = stage_cfg.get("base_days_by_temp_band", [{"min_c": 22, "max_c": 28, "min_days": 3, "max_days": 5}])
    band = _pick_temp_band(bands, avg_temp)

    # Apply bounded learning calibration multiplier if admin-approved on active rules
    cal_mult = float(stage_cfg.get("calibrated_multiplier", 1.0))

    min_days = float(band["min_days"]) * cal_mult
    max_days = float(band["max_days"]) * cal_mult

    # Subtract elapsed days since harvest (damped slightly if stored cool)
    days_elapsed = _parse_days_since_harvest(crate.get("harvest_date", ""))
    elapsed_factor = 0.7 if avg_temp < 18.0 else 1.0
    min_days = max(0.0, min_days - days_elapsed * elapsed_factor)
    max_days = max(0.25, max_days - days_elapsed * elapsed_factor)

    factors: List[str] = [
        f"Ripeness stage '{stage_cfg.get('display_name', ripeness)}' harvested {int(days_elapsed)} day(s) ago.",
    ]
    if temps:
        factors.append(
            f"Time-weighted storage temperature {avg_temp:.1f}°C ({primary_source}) places crate in {band['min_c']}–{band['max_c']}°C band."
        )
    else:
        factors.append("No temperature readings yet; using conservative 26.0°C Mysuru ambient baseline (lower confidence).")

    modifiers = rules.get("modifiers", {}) or {}

    # Variety modifier
    variety = crate.get("variety", "arka_rakshak")
    var_cfg = (modifiers.get("variety_factors", {}) or {}).get(variety)
    if var_cfg:
        vm = float(var_cfg["multiplier"])
        min_days *= vm
        max_days *= vm
        if vm != 1.0:
            factors.append(f"Variety '{variety}' modifier (×{vm:.2f}): {var_cfg.get('note', '')}.")

    # Chilling & humidity modifiers
    chill_cfg = modifiers.get("chilling_injury_below_c", {})
    if avg_temp < float(chill_cfg.get("threshold_c", 10.0)):
        mult = float(chill_cfg.get("multiplier", 0.75))
        min_days *= mult
        max_days *= mult
        factors.append(f"Chilling risk below {chill_cfg.get('threshold_c', 10)}°C shortened safe window.")

    low_hum_cfg = modifiers.get("low_humidity_shrink", {})
    high_hum_cfg = modifiers.get("high_humidity_rot", {})
    if hums:
        if avg_hum < float(low_hum_cfg.get("threshold_pct", 75.0)):
            mult = float(low_hum_cfg.get("multiplier", 0.85))
            min_days *= mult
            max_days *= mult
            factors.append(f"Low humidity ({avg_hum:.0f}% RH) increases transpiration shriveling.")
        elif avg_hum > float(high_hum_cfg.get("threshold_pct", 95.0)):
            mult = float(high_hum_cfg.get("multiplier", 0.75))
            min_days *= mult
            max_days *= mult
            factors.append(f"Excess humidity ({avg_hum:.0f}% RH) increases fungal soft-rot risk.")

    # Weight loss / shrink %
    init_w = float(crate.get("initial_weight_kg") or 25.0)
    curr_w = float(crate.get("current_weight_kg") or init_w)
    weight_loss_pct = round(max(0.0, ((init_w - curr_w) / init_w) * 100.0), 2) if init_w > 0 else 0.0
    for wp in modifiers.get("weight_loss_penalties", []):
        if float(wp["min_pct"]) <= weight_loss_pct < float(wp["max_pct"]):
            mult = float(wp["multiplier"])
            min_days *= mult
            max_days *= mult
            factors.append(f"Measured weight/water shrink {weight_loss_pct:.1f}% ({wp.get('note', '')}).")
            break

    # Farmer-reported physical damage
    damage_pct = float(crate.get("farmer_damage_pct") or 0.0)
    for dp in modifiers.get("damage_penalties", []):
        if float(dp["min_pct"]) <= damage_pct <= float(dp["max_pct"]):
            mult = float(dp["multiplier"])
            min_days *= mult
            max_days *= mult
            factors.append(f"Reported bruising/cracking {damage_pct:.0f}% ({dp.get('note', '')}).")
            break

    # Strict moisture truthfulness rule
    moisture_type = (user or {}).get("moisture_sensor_type", MoistureSensorType.UNCONFIGURED.value)
    if all_readings and all_readings[0].get("moisture_pct") is not None:
        if moisture_type != MoistureSensorType.CRATE_SURFACE_HUMIDITY.value:
            factors.append(
                "Optional moisture probe ignored for shelf-life (configured as pre-harvest/unverified sensor)."
            )
        else:
            factors.append("Verified crate-surface moisture probe considered alongside ambient RH.")

    min_days = round(max(0.2, min_days), 1)
    max_days = round(max(min_days + 0.5, max_days), 1)
    midpoint = (min_days + max_days) / 2.0

    cat_cfg = rules.get("category_thresholds", {})
    sell_first_max = float(cat_cfg.get("sell_first_max_days", 2.0))
    sell_soon_max = float(cat_cfg.get("sell_soon_max_days", 5.0))

    if min_days <= 1.5 or midpoint <= sell_first_max or damage_pct >= 15.0:
        category = SellCategory.SELL_FIRST
        risk = RiskLevel.HIGH
    elif midpoint <= sell_soon_max or min_days <= 3.0:
        category = SellCategory.SELL_SOON
        risk = RiskLevel.MEDIUM
    else:
        category = SellCategory.HOLD
        risk = RiskLevel.LOW

    # Confidence calculation: lower when sparse/manual/simulated, higher when >=3 LIVE readings
    live_count = sum(1 for r in all_readings if r.get("source") == SourceBadge.LIVE.value)
    if live_count >= 3:
        confidence = ConfidenceLevel.HIGH
    elif len(all_readings) >= 1:
        confidence = ConfidenceLevel.MEDIUM
    else:
        confidence = ConfidenceLevel.LOW

    # Derive market grade A/B/C conservatively
    if damage_pct >= 12.0 or weight_loss_pct >= 6.0 or (ripeness == "red" and risk == RiskLevel.HIGH):
        grade = "C"
    elif damage_pct >= 5.0 or risk == RiskLevel.MEDIUM or ripeness in ("pink", "red"):
        grade = "B"
    else:
        grade = "A"

    shelf_life_label = f"about {min_days:g} to {max_days:g} days"

    return {
        "crate_id": crate_id,
        "label": crate.get("label", crate_id),
        "shelf_life_min_days": min_days,
        "shelf_life_max_days": max_days,
        "shelf_life_label": shelf_life_label,
        "shelf_life_source": SourceBadge.ESTIMATE.value,
        "risk": risk.value,
        "confidence": confidence.value,
        "category": category.value,
        "estimated_grade": grade,
        "weight_kg": round(curr_w, 2),
        "weight_source": crate.get("weight_source", SourceBadge.MANUAL.value),
        "weight_loss_pct": weight_loss_pct,
        "latest_temperature_c": latest_temp,
        "latest_humidity_pct": latest_hum,
        "telemetry_source": primary_source if all_readings else SourceBadge.MANUAL.value,
        "last_updated": all_readings[0]["recorded_at"] if all_readings else crate.get("created_at"),
        "factors": factors,
        "why_summary": factors[1] if len(factors) > 1 else factors[0],
        "rule_source": stage_cfg.get("source", "TO BE VERIFIED against ICAR/NHB/post-harvest literature"),
        "evaluated_at": utc_now_iso(),
    }
