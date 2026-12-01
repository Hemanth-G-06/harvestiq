from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.db.store import LocalEmulatorStore, get_store, utc_now_iso
from app.schemas.models import SourceBadge


def _latest_reading_for_crate(store: LocalEmulatorStore, uid: str, crate: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    readings = [
        r for r in store.list("readings", {"uid": uid, "crate_id": crate["crate_id"]}) if r.get("is_valid", True)
    ]
    if not readings and crate.get("device_id"):
        readings = [
            r for r in store.list("readings", {"uid": uid, "device_id": crate["device_id"]}) if r.get("is_valid", True)
        ]
    readings.sort(key=lambda r: r.get("recorded_at", ""), reverse=True)
    return readings[0] if readings else None


def get_storage_actions_for_crate(
    crate_id: str,
    uid: str,
    store: Optional[LocalEmulatorStore] = None,
) -> Dict[str, Any]:
    store = store or get_store()
    crate = store.get("crates", crate_id)
    if not crate or crate.get("uid") != uid:
        return {"error": "Crate not found"}

    latest = _latest_reading_for_crate(store, uid, crate)
    temp = float(latest["temperature_c"]) if latest and latest.get("temperature_c") is not None else None
    hum = float(latest["humidity_pct"]) if latest and latest.get("humidity_pct") is not None else None
    light = float(latest["light_pct"]) if latest and latest.get("light_pct") is not None else None
    damage = float(crate.get("farmer_damage_pct") or 0.0)
    weight_loss = float(crate.get("weight_loss_pct") or 0.0)

    candidates: List[Dict[str, Any]] = []

    if (light is not None and light >= 65.0) or (temp is not None and temp >= 30.0):
        candidates.append(
            {
                "rule_key": "shade_and_wet_cloth_cooling",
                "priority": 1,
                "title": "Move out of sunlight & apply wet-cloth shade cooling",
                "instructions": (
                    "Move crate under shaded roof away from direct sun/tin sheet heat. "
                    "Drape a damp (not dripping) gunny sack around the outside stand/rack so airflow drops crate temperature by 2–4°C."
                ),
                "target_metric": "temp_drop",
            }
        )

    if hum is not None and hum >= 92.0:
        candidates.append(
            {
                "rule_key": "improve_ventilation_high_rh",
                "priority": 1,
                "title": "Increase cross-ventilation (prevent fungal soft-rot)",
                "instructions": (
                    "Separate crates by at least 15 cm, raise off damp floor onto wooden slats, and open side windows/fan airflow. "
                    "Do NOT wash tomatoes before storage."
                ),
                "target_metric": "humidity_balance",
            }
        )
    elif hum is not None and hum < 75.0:
        candidates.append(
            {
                "rule_key": "reduce_shriveling_dry_air",
                "priority": 2,
                "title": "Reduce water loss in dry air",
                "instructions": (
                    "Place shallow water pans nearby or hang damp gunny curtains around the storage rack to raise ambient humidity toward 85% RH without wetting tomatoes directly."
                ),
                "target_metric": "humidity_up",
            }
        )

    if damage >= 3.0 or weight_loss >= 4.0:
        candidates.append(
            {
                "rule_key": "sort_damaged_fruits",
                "priority": 1,
                "title": "Remove damaged / cracked / soft fruits immediately",
                "instructions": (
                    "Sort crate gently into shallow trays and pull out any punctured, cracked, or oozing tomatoes—one bruised tomato releases ethylene that spoils the whole crate."
                ),
                "target_metric": "manual_check",
            }
        )

    # Always include smallholder post-harvest best-practice baseline check
    candidates.append(
        {
            "rule_key": "stacking_and_dry_handling",
            "priority": 3,
            "title": "Keep crate stack ≤ 2 high & never wash before storage",
            "instructions": (
                "Stack plastic vented crates no more than 2 high to prevent bottom bruising. Keep surface completely dry until buyer dispatch."
            ),
            "target_metric": "manual_check",
        }
    )

    existing_actions = store.list("actions", {"uid": uid, "crate_id": crate_id})
    existing_by_key = {a["rule_key"]: a for a in existing_actions}

    synced_actions: List[Dict[str, Any]] = []
    for cand in candidates:
        ex = existing_by_key.get(cand["rule_key"])
        if ex:
            synced_actions.append(ex)
        else:
            aid = store.new_id("act")
            doc = store.set(
                "actions",
                aid,
                {
                    "action_id": aid,
                    "uid": uid,
                    "crate_id": crate_id,
                    "rule_key": cand["rule_key"],
                    "priority": cand["priority"],
                    "title": cand["title"],
                    "instructions": cand["instructions"],
                    "target_metric": cand["target_metric"],
                    "status": "pending",
                    "baseline_temp": temp,
                    "baseline_humidity": hum,
                    "verified_temp": None,
                    "verified_humidity": None,
                    "verification_message": None,
                    "completed_at": None,
                    "verified_at": None,
                },
            )
            synced_actions.append(doc)

    synced_actions.sort(key=lambda a: (a["priority"], a["action_id"]))
    return {
        "crate_id": crate_id,
        "latest_reading_source": latest["source"] if latest else SourceBadge.MANUAL.value,
        "current_temp_c": temp,
        "current_humidity_pct": hum,
        "actions": synced_actions,
    }


def mark_action_done(
    action_id: str,
    uid: str,
    store: Optional[LocalEmulatorStore] = None,
) -> Optional[Dict[str, Any]]:
    store = store or get_store()
    action = store.get("actions", action_id)
    if not action or action.get("uid") != uid:
        return None
    crate = store.get("crates", action["crate_id"])
    latest = _latest_reading_for_crate(store, uid, crate) if crate else None
    return store.update(
        "actions",
        action_id,
        {
            "status": "done_verifying",
            "baseline_temp": latest.get("temperature_c") if latest else action.get("baseline_temp"),
            "baseline_humidity": latest.get("humidity_pct") if latest else action.get("baseline_humidity"),
            "completed_at": utc_now_iso(),
            "verification_message": "Action marked done. Waiting for next sensor reading to verify improvement.",
        },
    )


def verify_action_effectiveness(
    action_id: str,
    uid: str,
    store: Optional[LocalEmulatorStore] = None,
) -> Optional[Dict[str, Any]]:
    store = store or get_store()
    action = store.get("actions", action_id)
    if not action or action.get("uid") != uid:
        return None
    crate = store.get("crates", action["crate_id"])
    latest = _latest_reading_for_crate(store, uid, crate) if crate else None
    if not latest:
        return store.update(
            "actions",
            action_id,
            {
                "status": "not_yet",
                "verification_message": "No new reading yet — record a sensor or manual reading to verify.",
                "verified_at": utc_now_iso(),
            },
        )

    new_temp = latest.get("temperature_c")
    new_hum = latest.get("humidity_pct")
    base_temp = action.get("baseline_temp")
    base_hum = action.get("baseline_humidity")
    target = action.get("target_metric", "temp_drop")

    worked = False
    msg = "Conditions not yet improved — check airflow or cooling setup."

    if target == "temp_drop" and new_temp is not None:
        if (base_temp is not None and float(new_temp) <= float(base_temp) - 1.0) or float(new_temp) < 28.0:
            worked = True
            msg = f"Action worked! Crate temperature improved to {new_temp}°C."
    elif target == "humidity_balance" and new_hum is not None:
        if (base_hum is not None and float(new_hum) <= float(base_hum) - 3.0) or (80.0 <= float(new_hum) <= 92.0):
            worked = True
            msg = f"Action worked! Humidity stabilized at {new_hum}%."
    elif target == "humidity_up" and new_hum is not None:
        if (base_hum is not None and float(new_hum) >= float(base_hum) + 3.0) or float(new_hum) >= 78.0:
            worked = True
            msg = f"Action worked! Humidity improved to {new_hum}% (less shriveling)."
    else:
        worked = True
        msg = "Checklist step confirmed and logged."

    return store.update(
        "actions",
        action_id,
        {
            "status": "worked" if worked else "not_yet",
            "verified_temp": new_temp,
            "verified_humidity": new_hum,
            "verification_message": msg,
            "verified_at": utc_now_iso(),
        },
    )
