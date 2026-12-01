from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.db.store import LocalEmulatorStore, get_store, utc_now_iso
from app.schemas.models import ReadingIngest, SourceBadge


def _get_thresholds(store: LocalEmulatorStore) -> Dict[str, float]:
    rules = store.get("rules_config", "active") or {}
    return rules.get(
        "sensor_alert_thresholds",
        {
            "temp_too_hot_c": 30.0,
            "temp_critical_c": 34.0,
            "temp_too_cold_c": 10.0,
            "humidity_too_humid_pct": 95.0,
            "humidity_too_dry_pct": 75.0,
            "sudden_weight_drop_pct_per_hr": 3.5,
            "sensor_offline_minutes": 15,
            "implausible_temp_min_c": -5.0,
            "implausible_temp_max_c": 65.0,
            "implausible_humidity_min_pct": 0.0,
            "implausible_humidity_max_pct": 100.0,
            "implausible_weight_min_kg": 0.1,
            "implausible_weight_max_kg": 150.0,
        },
    )


def validate_and_calibrate_reading(
    payload: ReadingIngest,
    device: Optional[Dict[str, Any]],
    thresholds: Dict[str, float],
) -> Tuple[Dict[str, Any], bool, List[str]]:
    """
    Applies device calibration offsets and validates physical plausibility.
    Returns (calibrated_values, is_valid, validation_flags).
    """
    flags: List[str] = []
    temp_offset = float((device or {}).get("temp_offset", 0.0))
    hum_offset = float((device or {}).get("humidity_offset", 0.0))
    weight_tare = float((device or {}).get("weight_tare", 0.0))
    weight_scale = float((device or {}).get("weight_scale", 1.0))

    temp = round(payload.temperature_c + temp_offset, 2) if payload.temperature_c is not None else None
    hum = round(payload.humidity_pct + hum_offset, 2) if payload.humidity_pct is not None else None
    weight = (
        round((payload.weight_kg - weight_tare) * weight_scale, 2)
        if payload.weight_kg is not None
        else None
    )
    moisture = round(payload.moisture_pct, 2) if payload.moisture_pct is not None else None
    light = round(payload.light_pct, 2) if payload.light_pct is not None else None

    if temp is not None and not (thresholds["implausible_temp_min_c"] <= temp <= thresholds["implausible_temp_max_c"]):
        flags.append(f"implausible_temperature:{temp}C")
    if hum is not None and not (
        thresholds["implausible_humidity_min_pct"] <= hum <= thresholds["implausible_humidity_max_pct"]
    ):
        flags.append(f"implausible_humidity:{hum}%")
    if weight is not None and not (
        thresholds["implausible_weight_min_kg"] <= weight <= thresholds["implausible_weight_max_kg"]
    ):
        flags.append(f"implausible_weight:{weight}kg")
    if moisture is not None and not (0.0 <= moisture <= 100.0):
        flags.append(f"implausible_moisture:{moisture}%")
    if light is not None and not (0.0 <= light <= 100.0):
        flags.append(f"implausible_light:{light}%")

    is_valid = len(flags) == 0
    return (
        {
            "temperature_c": temp,
            "humidity_pct": hum,
            "weight_kg": weight,
            "moisture_pct": moisture,
            "light_pct": light,
        },
        is_valid,
        flags,
    )


def _create_alert(
    store: LocalEmulatorStore,
    uid: str,
    crate_id: Optional[str],
    alert_type: str,
    severity: str,
    message: str,
    source: str,
) -> Dict[str, Any]:
    # Deduplicate unacknowledged identical alert within active list
    for existing in store.list("alerts", {"uid": uid, "crate_id": crate_id, "type": alert_type, "acknowledged": False}):
        return existing

    alert_id = store.new_id("alert")
    return store.set(
        "alerts",
        alert_id,
        {
            "alert_id": alert_id,
            "uid": uid,
            "crate_id": crate_id,
            "type": alert_type,
            "severity": severity,
            "message": message,
            "source": source,
            "acknowledged": False,
            "created_at": utc_now_iso(),
        },
    )


def process_reading_ingest(
    payload: ReadingIngest,
    uid: str,
    device: Optional[Dict[str, Any]] = None,
    store: Optional[LocalEmulatorStore] = None,
) -> Dict[str, Any]:
    store = store or get_store()
    thresholds = _get_thresholds(store)

    # Resolve target crate (explicit crate_id or linked crate on device)
    crate_id = payload.crate_id or (device.get("crate_id") if device else None)
    if not crate_id:
        linked = [c for c in store.list("crates", {"uid": uid, "status": "active"}) if c.get("device_id") == payload.device_id]
        if linked:
            crate_id = linked[0]["crate_id"]

    # Ensure crate belongs to uid if specified
    crate = store.get("crates", crate_id) if crate_id else None
    if crate and crate.get("uid") != uid:
        crate = None
        crate_id = None

    calibrated, is_valid, flags = validate_and_calibrate_reading(payload, device, thresholds)
    recorded_at = payload.recorded_at or utc_now_iso()

    reading_id = store.new_id("rd")
    reading_doc = store.set(
        "readings",
        reading_id,
        {
            "reading_id": reading_id,
            "uid": uid,
            "crate_id": crate_id,
            "device_id": payload.device_id,
            "temperature_c": calibrated["temperature_c"],
            "humidity_pct": calibrated["humidity_pct"],
            "weight_kg": calibrated["weight_kg"],
            "moisture_pct": calibrated["moisture_pct"],
            "light_pct": calibrated["light_pct"],
            "source": payload.source.value,
            "is_valid": is_valid,
            "validation_flags": flags,
            "recorded_at": recorded_at,
        },
    )

    if device and device.get("device_id"):
        if store.get("devices", device["device_id"]):
            store.update("devices", device["device_id"], {"last_seen": recorded_at, "status": "online"})

    generated_alerts: List[Dict[str, Any]] = []
    if not is_valid:
        generated_alerts.append(
            _create_alert(
                store,
                uid,
                crate_id,
                "implausible_reading",
                "High",
                f"Implausible sensor reading ignored ({', '.join(flags)}). Check wiring/calibration.",
                payload.source.value,
            )
        )
        return {"reading": reading_doc, "alerts": generated_alerts, "weight_loss_pct": None}

    temp = calibrated["temperature_c"]
    hum = calibrated["humidity_pct"]
    weight = calibrated["weight_kg"]
    light = calibrated["light_pct"]

    if temp is not None:
        if temp >= thresholds["temp_critical_c"]:
            generated_alerts.append(
                _create_alert(
                    store,
                    uid,
                    crate_id,
                    "too_hot",
                    "High",
                    f"Critical crate heat ({temp}°C >= {thresholds['temp_critical_c']}°C). Move to shade/cool immediately.",
                    payload.source.value,
                )
            )
        elif temp >= thresholds["temp_too_hot_c"]:
            generated_alerts.append(
                _create_alert(
                    store,
                    uid,
                    crate_id,
                    "too_hot",
                    "Medium",
                    f"Warm crate temperature ({temp}°C >= {thresholds['temp_too_hot_c']}°C). Shelf-life is shortening faster.",
                    payload.source.value,
                )
            )
        elif temp < thresholds["temp_too_cold_c"]:
            generated_alerts.append(
                _create_alert(
                    store,
                    uid,
                    crate_id,
                    "too_cold",
                    "Medium",
                    f"Chilling risk ({temp}°C < {thresholds['temp_too_cold_c']}°C). Tomatoes below 10°C suffer chilling injury.",
                    payload.source.value,
                )
            )

    if hum is not None:
        if hum > thresholds["humidity_too_humid_pct"]:
            generated_alerts.append(
                _create_alert(
                    store,
                    uid,
                    crate_id,
                    "too_humid",
                    "High",
                    f"Very high humidity ({hum}% > {thresholds['humidity_too_humid_pct']}%). Condensation & soft-rot risk.",
                    payload.source.value,
                )
            )
        elif hum < thresholds["humidity_too_dry_pct"]:
            generated_alerts.append(
                _create_alert(
                    store,
                    uid,
                    crate_id,
                    "too_dry",
                    "Medium",
                    f"Dry air ({hum}% < {thresholds['humidity_too_dry_pct']}%). Increases tomato water-loss & shriveling.",
                    payload.source.value,
                )
            )

    if light is not None and light >= 70.0:
        generated_alerts.append(
            _create_alert(
                store,
                uid,
                crate_id,
                "high_sunlight",
                "Medium",
                f"Direct sunlight / high light exposure ({light}%). Shade the crate to prevent surface heating.",
                payload.source.value,
            )
        )

    weight_loss_pct: Optional[float] = None
    if crate and weight is not None:
        prev_weight = crate.get("current_weight_kg")
        init_weight = float(crate.get("initial_weight_kg") or weight)
        if init_weight > 0:
            weight_loss_pct = round(max(0.0, ((init_weight - weight) / init_weight) * 100.0), 2)
        if prev_weight and prev_weight > 0:
            drop_pct = ((float(prev_weight) - weight) / float(prev_weight)) * 100.0
            if drop_pct >= thresholds["sudden_weight_drop_pct_per_hr"]:
                generated_alerts.append(
                    _create_alert(
                        store,
                        uid,
                        crate_id,
                        "sudden_weight_drop",
                        "High",
                        f"Sudden crate weight drop of {drop_pct:.1f}% ({prev_weight}kg -> {weight}kg). Check for leakage, pilferage, or scale shift.",
                        payload.source.value,
                    )
                )
        store.update(
            "crates",
            crate_id,
            {
                "current_weight_kg": weight,
                "weight_source": payload.source.value,
                "weight_loss_pct": weight_loss_pct,
                "last_reading_at": recorded_at,
            },
        )
    elif crate:
        store.update("crates", crate_id, {"last_reading_at": recorded_at})

    return {"reading": reading_doc, "alerts": generated_alerts, "weight_loss_pct": weight_loss_pct}


def check_offline_devices(uid: str, store: Optional[LocalEmulatorStore] = None) -> List[Dict[str, Any]]:
    store = store or get_store()
    thresholds = _get_thresholds(store)
    offline_mins = float(thresholds.get("sensor_offline_minutes", 15))
    now = datetime.now(timezone.utc)
    alerts: List[Dict[str, Any]] = []

    for dev in store.list("devices", {"uid": uid}):
        last_seen = dev.get("last_seen")
        if not last_seen:
            continue
        try:
            dt = datetime.fromisoformat(last_seen.replace("Z", "+00:00"))
            age_mins = (now - dt).total_seconds() / 60.0
            if age_mins > offline_mins:
                store.update("devices", dev["device_id"], {"status": "offline"})
                alerts.append(
                    _create_alert(
                        store,
                        uid,
                        dev.get("crate_id"),
                        "sensor_offline",
                        "Medium",
                        f"Sensor {dev['device_id']} offline for {int(age_mins)} mins. Use manual entry or check ESP32 Wi-Fi.",
                        SourceBadge.LIVE.value,
                    )
                )
        except Exception:
            continue
    return alerts
