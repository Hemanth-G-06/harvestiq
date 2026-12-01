from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.core.auth import hash_secret
from app.db.database import Database, get_db, new_id, utc_now_iso
from app.modules.fresh_guard.risk_engine import assess_batch_freshness, get_user_thresholds
from app.modules.fresh_guard.sensor_reader import read_batch_sensor_series
from app.schemas.models import (
    AlertThresholdUpdate,
    DeviceBatchLinkRequest,
    DeviceCreateRequest,
    ManualFreshGuardReading,
    ReadingIngest,
    SourceBadge,
)
from app.services.sensor_ingestion import ingest_sensor_reading


def register_device(payload: DeviceCreateRequest, uid: str, db: Optional[Database] = None) -> Dict[str, Any]:
    db = db or get_db()
    raw_token = f"tv_dev_{payload.device_id}_{hash_secret(uid)[:8]}"
    now = utc_now_iso()
    db.execute(
        """
        INSERT OR REPLACE INTO devices (
            device_id, uid, device_token_hash, sensor_type,
            temp_offset, humidity_offset, weight_tare, weight_scale,
            status, last_seen, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'registered', NULL, ?)
        """,
        (
            payload.device_id.strip(),
            uid,
            hash_secret(raw_token),
            payload.sensor_type,
            payload.temp_offset,
            payload.humidity_offset,
            payload.weight_tare,
            payload.weight_scale,
            now,
        ),
    )
    dev = db.query_one("SELECT device_id, uid, sensor_type, temp_offset, humidity_offset, weight_tare, weight_scale, status, last_seen, created_at FROM devices WHERE device_id = ?", (payload.device_id.strip(),))
    return {"device": dev, "device_token_once": raw_token}


def link_device_to_batch(
    payload: DeviceBatchLinkRequest,
    uid: str,
    role: str = "farmer",
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    batch = db.query_one("SELECT * FROM batches WHERE batch_id = ?", (payload.batch_id,))
    if not batch:
        raise KeyError("Batch not found")
    if role != "admin" and batch["uid"] != uid:
        raise PermissionError("Access denied to this batch")

    dev = db.query_one("SELECT * FROM devices WHERE device_id = ?", (payload.device_id,))
    if not dev:
        # Allow linking an existing ESP32 device ID (e.g. esp32-01 from preserved bridge) cleanly
        raw_token = f"tv_dev_{payload.device_id}_{hash_secret(uid)[:8]}"
        db.execute(
            """
            INSERT INTO devices (device_id, uid, device_token_hash, sensor_type, status, created_at)
            VALUES (?, ?, ?, 'ESP32-Bridge', 'registered', ?)
            """,
            (payload.device_id, uid, hash_secret(raw_token), utc_now_iso()),
        )

    now = utc_now_iso()
    map_id = new_id("map")
    with db.transaction() as conn:
        conn.execute(
            "UPDATE device_batch_map SET active = 0, unlinked_at = ? WHERE device_id = ? AND active = 1",
            (now, payload.device_id),
        )
        conn.execute(
            "UPDATE device_batch_map SET active = 0, unlinked_at = ? WHERE batch_id = ? AND active = 1",
            (now, payload.batch_id),
        )
        conn.execute(
            """
            INSERT INTO device_batch_map (map_id, device_id, batch_id, uid, crate_label, active, linked_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (map_id, payload.device_id, payload.batch_id, batch["uid"], payload.crate_label or batch["batch_name"], now),
        )

        # Write read-only reference rows for recent readings of this device
        recent_rds = conn.execute(
            "SELECT reading_id FROM readings WHERE device_id = ? ORDER BY recorded_at DESC LIMIT 30",
            (payload.device_id,),
        ).fetchall()
        for r in recent_rds:
            conn.execute(
                """
                INSERT OR IGNORE INTO sensor_reading_refs (ref_id, reading_id, batch_id, device_id, source_table, linked_at)
                VALUES (?, ?, ?, ?, 'readings', ?)
                """,
                (new_id("ref"), r["reading_id"], payload.batch_id, payload.device_id, now),
            )

    return db.query_one("SELECT * FROM device_batch_map WHERE map_id = ?", (map_id,)) or {}


def get_freshguard_overview(user: Dict[str, Any], db: Optional[Database] = None) -> Dict[str, Any]:
    db = db or get_db()
    if user["role"] == "admin":
        batches = db.query_all("SELECT * FROM batches WHERE status IN ('active', 'partial') ORDER BY created_at DESC")
    else:
        batches = db.query_all(
            "SELECT * FROM batches WHERE uid = ? AND status IN ('active', 'partial') ORDER BY created_at DESC",
            (user["uid"],),
        )

    assessments = [assess_batch_freshness(b, user=user, db=db, persist=False) for b in batches]
    alerts = db.query_all(
        "SELECT * FROM alerts WHERE uid = ? ORDER BY acknowledged ASC, created_at DESC LIMIT 50",
        (user["uid"],),
    )
    for a in alerts:
        a["acknowledged"] = bool(a.get("acknowledged"))

    devices = db.query_all(
        """
        SELECT d.device_id, d.uid, d.sensor_type, d.status, d.last_seen,
               m.batch_id, m.crate_label
        FROM devices d
        LEFT JOIN device_batch_map m ON m.device_id = d.device_id AND m.active = 1
        WHERE d.uid = ? OR ? = 'admin'
        ORDER BY d.created_at DESC
        """,
        (user["uid"], user["role"]),
    )

    return {
        "assessments": assessments,
        "alerts": alerts,
        "devices": devices,
        "thresholds": get_user_thresholds(user["uid"], db=db),
        "moisture_sensor_type": user.get("moisture_sensor_type", "unconfigured"),
    }


def submit_manual_freshguard_reading(
    payload: ManualFreshGuardReading,
    user: Dict[str, Any],
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    batch = db.query_one("SELECT * FROM batches WHERE batch_id = ?", (payload.batch_id,))
    if not batch:
        raise KeyError("Batch not found")
    if user["role"] != "admin" and batch["uid"] != user["uid"]:
        raise PermissionError("Access denied")

    ingest = ReadingIngest(
        device_id="manual-entry",
        crate_id=payload.batch_id,
        temperature_c=payload.temperature_c,
        humidity_pct=payload.humidity_pct,
        weight_kg=payload.weight_kg,
        moisture_pct=payload.moisture_pct,
        source=SourceBadge.MANUAL,
    )
    res = ingest_sensor_reading(ingest, uid=batch["uid"], db=db)
    assessment = assess_batch_freshness(batch, user=user, db=db, persist=True)
    return {"reading": res["reading"], "assessment": assessment}


def update_user_thresholds(uid: str, payload: AlertThresholdUpdate, db: Optional[Database] = None) -> Dict[str, Any]:
    db = db or get_db()
    now = utc_now_iso()
    existing = db.query_one("SELECT threshold_id FROM alert_thresholds WHERE uid = ?", (uid,))
    if existing:
        db.execute(
            """
            UPDATE alert_thresholds
            SET temp_high_c = ?, temp_critical_c = ?, temp_low_c = ?,
                humidity_high_pct = ?, humidity_low_pct = ?, sudden_weight_drop_pct = ?,
                offline_minutes = ?, updated_at = ?
            WHERE uid = ?
            """,
            (
                payload.temp_high_c,
                payload.temp_critical_c,
                payload.temp_low_c,
                payload.humidity_high_pct,
                payload.humidity_low_pct,
                payload.sudden_weight_drop_pct,
                payload.offline_minutes,
                now,
                uid,
            ),
        )
    else:
        db.execute(
            """
            INSERT INTO alert_thresholds (
                threshold_id, uid, temp_high_c, temp_critical_c, temp_low_c,
                humidity_high_pct, humidity_low_pct, sudden_weight_drop_pct, offline_minutes, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_id("thr"),
                uid,
                payload.temp_high_c,
                payload.temp_critical_c,
                payload.temp_low_c,
                payload.humidity_high_pct,
                payload.humidity_low_pct,
                payload.sudden_weight_drop_pct,
                payload.offline_minutes,
                now,
            ),
        )
    return get_user_thresholds(uid, db=db)


def get_batch_freshguard_detail(
    batch_id: str,
    user: Dict[str, Any],
    time_range: str = "24h",
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    db = db or get_db()
    batch = db.query_one("SELECT * FROM batches WHERE batch_id = ?", (batch_id,))
    if not batch:
        raise KeyError("Batch not found")
    if user["role"] != "admin" and batch["uid"] != user["uid"]:
        raise PermissionError("Access denied")

    series = read_batch_sensor_series(batch_id, uid=batch["uid"], time_range=time_range, limit=120, db=db)
    assessment = assess_batch_freshness(batch, user=user, db=db, persist=True)
    return {"batch": batch, "telemetry": series, "assessment": assessment}
