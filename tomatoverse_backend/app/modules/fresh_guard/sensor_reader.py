from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.core.config import load_platform_rules
from app.db.database import Database, get_db


def is_test_mode_enabled(db: Database) -> bool:
    row = db.query_one("SELECT value_json FROM app_settings WHERE key = 'test_mode_enabled'")
    if not row:
        return False
    try:
        return bool(json.loads(row["value_json"]).get("enabled", False))
    except Exception:
        return False


def get_active_device_link_for_batch(batch_id: str, db: Optional[Database] = None) -> Optional[Dict[str, Any]]:
    db = db or get_db()
    return db.query_one(
        """
        SELECT m.*, d.sensor_type, d.status AS device_status, d.last_seen
        FROM device_batch_map m
        JOIN devices d ON d.device_id = m.device_id
        WHERE m.batch_id = ? AND m.active = 1
        ORDER BY m.linked_at DESC LIMIT 1
        """,
        (batch_id,),
    )


def _range_cutoff_iso(time_range: str) -> Optional[str]:
    now = datetime.now(timezone.utc)
    deltas = {
        "1h": timedelta(hours=1),
        "6h": timedelta(hours=6),
        "24h": timedelta(hours=24),
        "7d": timedelta(days=7),
    }
    delta = deltas.get(time_range)
    if not delta:
        return None
    return (now - delta).isoformat()


def read_batch_sensor_series(
    batch_id: str,
    uid: str,
    time_range: str = "24h",
    limit: int = 100,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """
    Read-only consumer of stored sensor readings (`readings` table) linked via `device_batch_map`
    (plus separate `test_sensor_readings` ONLY when Admin Test Mode is active).
    Never mutates existing sensor tables.
    """
    db = db or get_db()
    link = get_active_device_link_for_batch(batch_id, db=db)
    device_id = link["device_id"] if link else None
    cutoff = _range_cutoff_iso(time_range)

    # 1. Read real ESP32 / manual readings from `readings` (read-only)
    real_rows: List[Dict[str, Any]] = []
    if device_id:
        sql = "SELECT * FROM readings WHERE device_id = ?"
        params: List[Any] = [device_id]
        if cutoff:
            sql += " AND recorded_at >= ?"
            params.append(cutoff)
        sql += " ORDER BY recorded_at DESC LIMIT ?"
        params.append(limit)
        real_rows = db.query_all(sql, tuple(params))

    # Also include any manual readings tagged directly to this batch_id in crate_id
    batch_sql = "SELECT * FROM readings WHERE crate_id = ? AND uid = ?"
    batch_params: List[Any] = [batch_id, uid]
    if cutoff:
        batch_sql += " AND recorded_at >= ?"
        batch_params.append(cutoff)
    batch_sql += " ORDER BY recorded_at DESC LIMIT ?"
    batch_params.append(limit)
    direct_rows = db.query_all(batch_sql, tuple(batch_params))

    seen_ids = set()
    merged: List[Dict[str, Any]] = []
    for r in real_rows + direct_rows:
        if r["reading_id"] in seen_ids:
            continue
        seen_ids.add(r["reading_id"])
        r_copy = dict(r)
        r_copy["is_valid"] = bool(r_copy.get("is_valid", 1))
        r_copy["validation_flags"] = json.loads(r_copy.pop("validation_flags_json", "[]"))
        r_copy["source_table"] = "readings"
        merged.append(r_copy)

    # 2. If Admin Test Mode is enabled, also read from isolated `test_sensor_readings`
    if is_test_mode_enabled(db):
        tsql = "SELECT * FROM test_sensor_readings WHERE (batch_id = ? OR (? IS NOT NULL AND device_id = ?))"
        tparams: List[Any] = [batch_id, device_id, device_id]
        if cutoff:
            tsql += " AND recorded_at >= ?"
            tparams.append(cutoff)
        tsql += " ORDER BY recorded_at DESC LIMIT ?"
        tparams.append(limit)
        for tr in db.query_all(tsql, tuple(tparams)):
            t_copy = dict(tr)
            t_copy["is_valid"] = bool(t_copy.get("is_valid", 1))
            t_copy["validation_flags"] = json.loads(t_copy.pop("validation_flags_json", "[]"))
            t_copy["source_table"] = "test_sensor_readings"
            merged.append(t_copy)

    merged.sort(key=lambda x: x.get("recorded_at", ""), reverse=True)
    merged = merged[:limit]

    # Connection status from REAL readings (or test readings if test mode active and real absent)
    cfg = load_platform_rules().get("fresh_guard", {}).get("thresholds", {})
    online_mins = float(cfg.get("online_minutes", 5.0))
    delayed_mins = float(cfg.get("delayed_minutes", 15.0))

    latest_real = next((r for r in merged if r["source"] == "LIVE"), None)
    latest_any = merged[0] if merged else None
    ref_reading = latest_real or latest_any

    connection_status = "Offline"
    status_message = "Offline, no readings received yet"
    last_received_at = ref_reading["recorded_at"] if ref_reading else None

    if ref_reading and last_received_at:
        try:
            dt = datetime.fromisoformat(last_received_at.replace("Z", "+00:00"))
            age_mins = max(0.0, (datetime.now(timezone.utc) - dt).total_seconds() / 60.0)
            if ref_reading["source"] == "SIMULATED":
                connection_status = "Simulated (Test Mode)" if age_mins <= delayed_mins else "Offline"
                status_message = f"Simulated feed at {last_received_at}"
            elif age_mins <= online_mins:
                connection_status = "Online"
                status_message = f"Online · Last reading at {last_received_at}"
            elif age_mins <= delayed_mins:
                connection_status = "Delayed"
                status_message = f"Delayed ({int(age_mins)}m ago) · Last reading at {last_received_at}"
            else:
                connection_status = "Offline"
                status_message = f"Offline, last reading at {last_received_at}"
        except Exception:
            connection_status = "Offline"
            status_message = f"Offline, last reading at {last_received_at}"

    return {
        "batch_id": batch_id,
        "linked_device": link,
        "connection_status": connection_status,
        "status_message": status_message,
        "last_received_at": last_received_at,
        "readings": list(reversed(merged)),
        "latest_reading": latest_any,
        "latest_live_reading": latest_real,
    }
