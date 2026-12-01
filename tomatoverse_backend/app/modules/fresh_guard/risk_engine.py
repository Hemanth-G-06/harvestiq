from __future__ import annotations

import json
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import load_platform_rules, load_shelf_life_rules
from app.db.database import Database, get_db, new_id, utc_now_iso
from app.modules.fresh_guard.sensor_reader import read_batch_sensor_series


def _days_since_harvest(harvest_date_str: str) -> float:
    try:
        hd = date.fromisoformat(harvest_date_str[:10])
        return max(0.0, float((datetime.now(timezone.utc).date() - hd).days))
    except Exception:
        return 0.0


def _pick_temp_band(bands: List[Dict[str, Any]], temp_c: float) -> Dict[str, Any]:
    for b in bands:
        if float(b["min_c"]) <= temp_c <= float(b["max_c"]):
            return b
    return bands[0] if temp_c < float(bands[0]["min_c"]) else bands[-1]


def get_user_thresholds(uid: str, db: Optional[Database] = None) -> Dict[str, float]:
    db = db or get_db()
    row = db.query_one("SELECT * FROM alert_thresholds WHERE uid = ?", (uid,))
    defaults = load_platform_rules().get("fresh_guard", {}).get("thresholds", {})
    if row:
        return {
            "temp_high_c": float(row["temp_high_c"]),
            "temp_critical_c": float(row["temp_critical_c"]),
            "temp_low_c": float(row["temp_low_c"]),
            "humidity_high_pct": float(row["humidity_high_pct"]),
            "humidity_low_pct": float(row["humidity_low_pct"]),
            "sudden_weight_drop_pct": float(row["sudden_weight_drop_pct"]),
            "offline_minutes": float(row["offline_minutes"]),
        }
    return {
        "temp_high_c": float(defaults.get("temp_high_c", 30.0)),
        "temp_critical_c": float(defaults.get("temp_critical_c", 34.0)),
        "temp_low_c": float(defaults.get("temp_low_c", 10.0)),
        "humidity_high_pct": float(defaults.get("humidity_high_pct", 95.0)),
        "humidity_low_pct": float(defaults.get("humidity_low_pct", 75.0)),
        "sudden_weight_drop_pct": float(defaults.get("sudden_weight_drop_pct", 3.5)),
        "offline_minutes": float(defaults.get("offline_minutes", 15.0)),
    }


def _create_dedup_alert(
    db: Database,
    uid: str,
    batch_id: Optional[str],
    device_id: Optional[str],
    alert_type: str,
    severity: str,
    message: str,
    source: str,
) -> Dict[str, Any]:
    dedup_key = f"{uid}:{batch_id or 'none'}:{device_id or 'none'}:{alert_type}"
    existing = db.query_one(
        "SELECT * FROM alerts WHERE dedup_key = ? AND acknowledged = 0",
        (dedup_key,),
    )
    if existing:
        existing["acknowledged"] = bool(existing["acknowledged"])
        return existing

    alert_id = new_id("al")
    now = utc_now_iso()
    db.execute(
        """
        INSERT INTO alerts (
            alert_id, uid, batch_id, device_id, alert_type, severity, message,
            source, dedup_key, acknowledged, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (alert_id, uid, batch_id, device_id, alert_type, severity, message, source, dedup_key, now),
    )
    row = db.query_one("SELECT * FROM alerts WHERE alert_id = ?", (alert_id,))
    if row:
        row["acknowledged"] = bool(row["acknowledged"])
    return row or {}


def evaluate_alerts_for_batch(
    batch: Dict[str, Any],
    series: Dict[str, Any],
    uid: str,
    db: Optional[Database] = None,
) -> List[Dict[str, Any]]:
    """Generates deduplicated alerts strictly from real stored readings (no fabricated alerts)."""
    db = db or get_db()
    thresholds = get_user_thresholds(uid, db=db)
    readings = series.get("readings") or []
    link = series.get("linked_device")
    device_id = link["device_id"] if link else None
    batch_id = batch["batch_id"]
    alerts: List[Dict[str, Any]] = []

    # Check sensor offline if a device is linked
    if link and series.get("connection_status") == "Offline" and series.get("last_received_at"):
        alerts.append(
            _create_dedup_alert(
                db,
                uid,
                batch_id,
                device_id,
                "sensor_offline",
                "Medium",
                f"Sensor {device_id} is offline ({series['status_message']}). Check Wi-Fi/power or enter manual reading.",
                "LIVE",
            )
        )

    if not readings:
        return alerts

    latest = readings[-1]
    src = latest.get("source", "LIVE")

    if not latest.get("is_valid", True):
        flags = ", ".join(latest.get("validation_flags") or ["implausible_value"])
        alerts.append(
            _create_dedup_alert(
                db,
                uid,
                batch_id,
                device_id,
                "implausible_reading",
                "High",
                f"Implausible reading flagged ({flags}). Inspect sensor probe/calibration.",
                src,
            )
        )
        return alerts

    temp = latest.get("temperature_c")
    hum = latest.get("humidity_pct")

    if temp is not None:
        t = float(temp)
        if t >= thresholds["temp_critical_c"]:
            alerts.append(
                _create_dedup_alert(
                    db,
                    uid,
                    batch_id,
                    device_id,
                    "temp_critical",
                    "High",
                    f"Critical storage heat ({t}°C >= {thresholds['temp_critical_c']}°C). Move batch to shade and ventilate immediately.",
                    src,
                )
            )
        elif t >= thresholds["temp_high_c"]:
            alerts.append(
                _create_dedup_alert(
                    db,
                    uid,
                    batch_id,
                    device_id,
                    "temp_high",
                    "Medium",
                    f"High storage temperature ({t}°C >= {thresholds['temp_high_c']}°C). Shelf life is shortening.",
                    src,
                )
            )
        elif t < thresholds["temp_low_c"]:
            alerts.append(
                _create_dedup_alert(
                    db,
                    uid,
                    batch_id,
                    device_id,
                    "temp_low",
                    "Medium",
                    f"Chilling risk ({t}°C < {thresholds['temp_low_c']}°C). Tomatoes suffer chilling injury below 10°C.",
                    src,
                )
            )

    if hum is not None:
        h = float(hum)
        if h > thresholds["humidity_high_pct"]:
            alerts.append(
                _create_dedup_alert(
                    db,
                    uid,
                    batch_id,
                    device_id,
                    "humidity_high",
                    "High",
                    f"Excess humidity ({h}% > {thresholds['humidity_high_pct']}%). Risk of condensation & soft rot.",
                    src,
                )
            )
        elif h < thresholds["humidity_low_pct"]:
            alerts.append(
                _create_dedup_alert(
                    db,
                    uid,
                    batch_id,
                    device_id,
                    "humidity_low",
                    "Medium",
                    f"Dry air ({h}% < {thresholds['humidity_low_pct']}%). Increases water loss & shriveling.",
                    src,
                )
            )

    # Check sudden weight drop across consecutive weight readings
    weight_pts = [r for r in readings if r.get("weight_kg") is not None and r.get("is_valid", True)]
    if len(weight_pts) >= 2:
        prev_w = float(weight_pts[-2]["weight_kg"])
        curr_w = float(weight_pts[-1]["weight_kg"])
        if prev_w > 0:
            drop_pct = ((prev_w - curr_w) / prev_w) * 100.0
            if drop_pct >= thresholds["sudden_weight_drop_pct"]:
                alerts.append(
                    _create_dedup_alert(
                        db,
                        uid,
                        batch_id,
                        device_id,
                        "sudden_weight_drop",
                        "High",
                        f"Sudden weight drop of {drop_pct:.1f}% ({prev_w}kg -> {curr_w}kg). Check for crate leakage or scale shift.",
                        src,
                    )
                )

    return alerts


def assess_batch_freshness(
    batch: Dict[str, Any],
    user: Dict[str, Any],
    db: Optional[Database] = None,
    persist: bool = True,
) -> Dict[str, Any]:
    db = db or get_db()
    shelf_rules = load_shelf_life_rules()
    plat_rules = load_platform_rules()
    fg_cfg = plat_rules.get("fresh_guard", {})

    series = read_batch_sensor_series(batch["batch_id"], uid=batch["uid"], time_range="24h", limit=50, db=db)
    valid_readings = [r for r in reversed(series["readings"]) if r.get("is_valid", True)]

    # Evaluate alerts from real readings
    triggered_alerts = evaluate_alerts_for_batch(batch, series, uid=batch["uid"], db=db)

    # Time-weighted exposure (most recent readings weighted higher)
    temps: List[Tuple[float, float]] = []
    hums: List[Tuple[float, float]] = []
    sources_seen: List[str] = []
    for idx, r in enumerate(valid_readings[:24]):
        w = 1.0 / (1.0 + idx * 0.25)
        if r.get("temperature_c") is not None:
            temps.append((float(r["temperature_c"]), w))
        if r.get("humidity_pct") is not None:
            hums.append((float(r["humidity_pct"]), w))
        if r.get("source"):
            sources_seen.append(r["source"])

    if temps:
        weighted_temp = round(sum(v * w for v, w in temps) / sum(w for _, w in temps), 2)
        latest_temp = temps[0][0]
    else:
        weighted_temp = float(fg_cfg.get("ambient_fallback_temp_c", 26.0))
        latest_temp = None

    if hums:
        weighted_hum = round(sum(v * w for v, w in hums) / sum(w for _, w in hums), 2)
        latest_hum = hums[0][0]
    else:
        weighted_hum = float(fg_cfg.get("ambient_fallback_humidity_pct", 80.0))
        latest_hum = None

    primary_source = sources_seen[0] if sources_seen else "ESTIMATE"

    # Base shelf life from editable config (`data/shelf_life_rules.json`)
    ripeness = batch.get("ripeness_stage", "turning")
    stages = shelf_rules.get("ripeness_stages", {})
    stage_cfg = stages.get(ripeness) or stages.get("turning", {})
    bands = stage_cfg.get("base_days_by_temp_band", [{"min_c": 22, "max_c": 28, "min_days": 3, "max_days": 5}])
    band = _pick_temp_band(bands, weighted_temp)

    min_days = float(band["min_days"])
    max_days = float(band["max_days"])

    days_elapsed = _days_since_harvest(batch.get("harvest_date", ""))
    elapsed_factor = 0.7 if weighted_temp < 18.0 else 1.0
    min_days = max(0.0, min_days - days_elapsed * elapsed_factor)
    max_days = max(0.25, max_days - days_elapsed * elapsed_factor)

    factors: List[str] = [
        f"Ripeness '{stage_cfg.get('display_name', ripeness)}' (Grade {batch.get('grade', 'B')}), harvested {int(days_elapsed)} day(s) ago."
    ]
    if temps:
        factors.append(
            f"Time-weighted storage temperature {weighted_temp:.1f}°C ({primary_source}) -> {band['min_c']}–{band['max_c']}°C band."
        )
    else:
        factors.append(
            f"No sensor temperature readings linked yet; using {weighted_temp:.1f}°C Mysuru ambient baseline (confidence lowered)."
        )

    modifiers = shelf_rules.get("modifiers", {})
    variety = batch.get("variety", "arka_rakshak")
    var_cfg = (modifiers.get("variety_factors", {}) or {}).get(variety)
    if var_cfg:
        vm = float(var_cfg["multiplier"])
        min_days *= vm
        max_days *= vm
        if vm != 1.0:
            factors.append(f"Variety '{variety}' factor (×{vm:.2f}): {var_cfg.get('note', '')}.")

    # Humidity & chilling modifiers
    chill_cfg = modifiers.get("chilling_injury_below_c", {})
    if weighted_temp < float(chill_cfg.get("threshold_c", 10.0)):
        mult = float(chill_cfg.get("multiplier", 0.75))
        min_days *= mult
        max_days *= mult
        factors.append("Below 10°C chilling injury risk shortens post-warming shelf life.")

    low_hum_cfg = modifiers.get("low_humidity_shrink", {})
    high_hum_cfg = modifiers.get("high_humidity_rot", {})
    if hums:
        if weighted_hum < float(low_hum_cfg.get("threshold_pct", 75.0)):
            mult = float(low_hum_cfg.get("multiplier", 0.85))
            min_days *= mult
            max_days *= mult
            factors.append(f"Low humidity ({weighted_hum:.0f}% RH) accelerates water shrink.")
        elif weighted_hum > float(high_hum_cfg.get("threshold_pct", 95.0)):
            mult = float(high_hum_cfg.get("multiplier", 0.75))
            min_days *= mult
            max_days *= mult
            factors.append(f"High humidity ({weighted_hum:.0f}% RH) increases soft-rot risk.")

    # Weight loss % from HX711/manual readings if present
    init_w = float(batch.get("initial_weight_kg") or 25.0)
    weight_pts = [r for r in valid_readings if r.get("weight_kg") is not None]
    latest_weight = float(weight_pts[0]["weight_kg"]) if weight_pts else float(batch.get("remaining_weight_kg") or init_w)
    weight_loss_pct = 0.0
    if weight_pts and init_w > 0:
        # Only compute shrink if no sale has already reduced remaining_weight_kg
        sold_w = float(batch.get("sold_weight_kg") or 0.0)
        expected_base = max(0.1, init_w - sold_w)
        weight_loss_pct = round(max(0.0, ((expected_base - latest_weight) / expected_base) * 100.0), 2)
        for wp in modifiers.get("weight_loss_penalties", []):
            if float(wp["min_pct"]) <= weight_loss_pct < float(wp["max_pct"]):
                mult = float(wp["multiplier"])
                min_days *= mult
                max_days *= mult
                factors.append(f"Sensor weight loss {weight_loss_pct:.1f}% ({wp.get('note', '')}).")
                break

    # Defect % from HarvestVision
    defect_pct = float(batch.get("defect_pct") or 0.0)
    for dp in modifiers.get("damage_penalties", []):
        if float(dp["min_pct"]) <= defect_pct <= float(dp["max_pct"]):
            mult = float(dp["multiplier"])
            min_days *= mult
            max_days *= mult
            factors.append(f"Visible defect/bruising {defect_pct:.1f}% ({dp.get('note', '')}).")
            break

    # Moisture sensor truthfulness isolation
    moisture_type = user.get("moisture_sensor_type", "unconfigured")
    latest_moisture = next((r.get("moisture_pct") for r in valid_readings if r.get("moisture_pct") is not None), None)
    moisture_label = "Soil Moisture (optional, pre-harvest)"
    moisture_note = None
    if moisture_type == "crate_surface_humidity":
        moisture_label = "Crate-Surface Humidity Probe"
        if latest_moisture is not None:
            moisture_note = "Crate-surface moisture recorded separately for condensation monitoring."
    else:
        if latest_moisture is not None:
            moisture_note = (
                "Soil Moisture (optional, pre-harvest) is shown separately and NEVER used as tomato freshness or storage humidity."
            )
            factors.append(moisture_note)

    min_days = round(max(0.2, min_days), 1)
    max_days = round(max(min_days + 0.5, max_days), 1)
    midpoint = (min_days + max_days) / 2.0

    cat_cfg = shelf_rules.get("category_thresholds", {})
    sell_first_max = float(cat_cfg.get("sell_first_max_days", 2.0))
    sell_soon_max = float(cat_cfg.get("sell_soon_max_days", 5.0))

    if min_days <= 1.5 or midpoint <= sell_first_max or defect_pct >= 15.0:
        risk_level = "High"
    elif midpoint <= sell_soon_max or min_days <= 3.0:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    # Confidence drops when data is sparse
    conf_cfg = fg_cfg.get("confidence_rules", {})
    high_min_live = int(conf_cfg.get("high_min_live_readings", 3))
    med_min = int(conf_cfg.get("medium_min_readings", 1))
    live_count = sum(1 for r in valid_readings if r.get("source") == "LIVE")
    if live_count >= high_min_live:
        confidence = "High"
    elif len(valid_readings) >= med_min:
        confidence = "Medium"
    else:
        confidence = "Low"

    # Practical storage actions (part of the risk card)
    actions: List[Dict[str, str]] = []
    if weighted_temp >= 28.0:
        actions.append({
            "action": "Move to shade & apply wet-cloth evaporative cooling",
            "reason": f"Storage temperature is {weighted_temp:.1f}°C; shading + damp gunny cloth around rack lowers temperature 2–4°C.",
        })
    if weighted_hum >= 92.0:
        actions.append({
            "action": "Increase cross-ventilation & raise crates off damp floor",
            "reason": f"Humidity is {weighted_hum:.0f}% RH; spacing crates ≥15 cm reduces fungal soft-rot.",
        })
    elif weighted_hum < 75.0:
        actions.append({
            "action": "Reduce dry-air shriveling",
            "reason": f"Low humidity ({weighted_hum:.0f}% RH); hang damp curtain around storage area without wetting fruit.",
        })
    if defect_pct >= 5.0 or risk_level == "High":
        actions.append({
            "action": "Sort and remove soft, cracked, or bruised tomatoes",
            "reason": "One damaged fruit releases ethylene and moisture that accelerates spoilage in neighbouring crates.",
        })
    actions.append({
        "action": "Avoid stacking crates > 2 high & never wash before storage",
        "reason": "Shallow stacking prevents compression bruising; dry skin slows microbial decay.",
    })

    days_range_label = f"about {min_days:g} to {max_days:g} days"
    assessment_id = new_id("fg")
    now = utc_now_iso()

    if persist:
        db.execute(
            """
            INSERT INTO freshness_assessments (
                assessment_id, batch_id, uid, risk_level, days_left_min, days_left_max,
                confidence, weighted_temp_c, weighted_humidity_pct, weight_loss_pct,
                moisture_pct, moisture_isolated_note, factors_json, actions_json, data_source, assessed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                assessment_id,
                batch["batch_id"],
                batch["uid"],
                risk_level,
                min_days,
                max_days,
                confidence,
                weighted_temp if temps else None,
                weighted_hum if hums else None,
                weight_loss_pct,
                latest_moisture,
                moisture_note,
                json.dumps(factors),
                json.dumps(actions),
                primary_source,
                now,
            ),
        )

    return {
        "assessment_id": assessment_id,
        "batch_id": batch["batch_id"],
        "batch_name": batch["batch_name"],
        "risk_level": risk_level,
        "days_left_min": min_days,
        "days_left_max": max_days,
        "days_left_range_label": days_range_label,
        "days_left_source": "ESTIMATE",
        "confidence": confidence,
        "weighted_temp_c": weighted_temp if temps else None,
        "weighted_humidity_pct": weighted_hum if hums else None,
        "latest_temp_c": latest_temp,
        "latest_humidity_pct": latest_hum,
        "latest_hx711_weight_kg": float(weight_pts[0]["weight_kg"]) if weight_pts else None,
        "weight_loss_pct": weight_loss_pct,
        "latest_moisture_pct": latest_moisture,
        "moisture_label": moisture_label,
        "moisture_used_in_freshness": False,
        "moisture_note": moisture_note,
        "telemetry_source": primary_source if valid_readings else "ESTIMATE",
        "connection_status": series["connection_status"],
        "status_message": series["status_message"],
        "last_received_at": series["last_received_at"],
        "linked_device": series["linked_device"],
        "factors": factors,
        "storage_actions": actions,
        "alerts_triggered": triggered_alerts,
        "rule_source": stage_cfg.get("source", "TO BE VERIFIED against ICAR/NHB guidance"),
        "assessed_at": now,
    }
