from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import load_platform_rules
from app.db.database import Database, get_db, new_id, utc_now_iso
from app.schemas.models import ReadingIngest


def _get_validation_bounds() -> Dict[str, float]:
    rules = load_platform_rules()
    return (
        rules.get("fresh_guard", {}).get("thresholds")
        or {
            "implausible_temp_min_c": -5.0,
            "implausible_temp_max_c": 65.0,
            "implausible_humidity_min_pct": 0.0,
            "implausible_humidity_max_pct": 100.0,
            "implausible_weight_min_kg": 0.1,
            "implausible_weight_max_kg": 5000.0,
        }
    )


def validate_and_calibrate_reading(
    payload: ReadingIngest,
    device: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, List[str]]:
    bounds = _get_validation_bounds()
    flags: List[str] = []

    temp_offset = float((device or {}).get("temp_offset") or 0.0)
    hum_offset = float((device or {}).get("humidity_offset") or 0.0)
    weight_tare = float((device or {}).get("weight_tare") or 0.0)
    weight_scale = float((device or {}).get("weight_scale") or 1.0)

    temp = round(payload.temperature_c + temp_offset, 2) if payload.temperature_c is not None else None
    hum = round(payload.humidity_pct + hum_offset, 2) if payload.humidity_pct is not None else None
    weight = (
        round((payload.weight_kg - weight_tare) * weight_scale, 2)
        if payload.weight_kg is not None
        else None
    )
    moisture = round(payload.moisture_pct, 2) if payload.moisture_pct is not None else None
    light = round(payload.light_pct, 2) if payload.light_pct is not None else None

    if temp is not None and not (bounds["implausible_temp_min_c"] <= temp <= bounds["implausible_temp_max_c"]):
        flags.append(f"implausible_temperature:{temp}C")
    if hum is not None and not (bounds["implausible_humidity_min_pct"] <= hum <= bounds["implausible_humidity_max_pct"]):
        flags.append(f"implausible_humidity:{hum}%")
    if weight is not None and not (bounds["implausible_weight_min_kg"] <= weight <= bounds["implausible_weight_max_kg"]):
        flags.append(f"implausible_weight:{weight}kg")
    if moisture is not None and not (0.0 <= moisture <= 100.0):
        flags.append(f"implausible_moisture:{moisture}%")
    if light is not None and not (0.0 <= light <= 100.0):
        flags.append(f"implausible_light:{light}%")

    return (
        {
            "temperature_c": temp,
            "humidity_pct": hum,
            "weight_kg": weight,
            "moisture_pct": moisture,
            "light_pct": light,
        },
        len(flags) == 0,
        flags,
    )


def ingest_sensor_reading(
    payload: ReadingIngest,
    uid: str,
    device: Optional[Dict[str, Any]] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """
    Stores incoming real ESP32 / manual readings into the existing `readings` table.
    FreshGuard consumes `readings` read-only via `device_batch_map`.
    """
    db = db or get_db()
    calibrated, is_valid, flags = validate_and_calibrate_reading(payload, device)
    recorded_at = payload.recorded_at or utc_now_iso()
    reading_id = new_id("rd")

    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO readings (
                reading_id, uid, crate_id, device_id, temperature_c, humidity_pct,
                weight_kg, moisture_pct, light_pct, source, is_valid, validation_flags_json, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                reading_id,
                uid,
                payload.crate_id,
                payload.device_id,
                calibrated["temperature_c"],
                calibrated["humidity_pct"],
                calibrated["weight_kg"],
                calibrated["moisture_pct"],
                calibrated["light_pct"],
                payload.source.value,
                1 if is_valid else 0,
                json.dumps(flags),
                recorded_at,
            ),
        )
        conn.execute(
            "UPDATE devices SET last_seen = ?, status = 'online' WHERE device_id = ?",
            (recorded_at, payload.device_id),
        )

    reading_doc = db.query_one("SELECT * FROM readings WHERE reading_id = ?", (reading_id,))
    return {
        "reading": {
            **(reading_doc or {}),
            "is_valid": bool((reading_doc or {}).get("is_valid", 1)),
            "validation_flags": flags,
        }
    }
