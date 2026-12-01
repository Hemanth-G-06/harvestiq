from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.modules.fresh_guard.risk_engine import assess_batch_freshness
from app.modules.fresh_guard.sensor_reader import read_batch_sensor_series
from app.modules.fresh_guard.service import link_device_to_batch, update_user_thresholds
from app.modules.harvest_vision.service import register_batch
from app.schemas.models import (
    AlertThresholdUpdate,
    BatchCreateRequest,
    DeviceBatchLinkRequest,
    ReadingIngest,
    RipenessStage,
    SourceBadge,
)
from app.services.sensor_ingestion import ingest_sensor_reading


def test_freshguard_read_only_esp32_link_offline_moisture_and_alerts(db):
    batch = register_batch(
        BatchCreateRequest(
            batch_name="FreshGuard Lot",
            variety="naati_local",
            harvest_date=datetime.now(timezone.utc).date().isoformat(),
            quantity_crates=3,
            initial_weight_kg=75.0,
            location="Varuna",
            ripeness_stage=RipenessStage.RED,
        ),
        uid="demo-farmer-mysuru",
        db=db,
    )["batch"]
    bid = batch["batch_id"]

    # Link existing device esp32-01 via separate mapping table
    link = link_device_to_batch(DeviceBatchLinkRequest(device_id="esp32-01", batch_id=bid), uid="demo-farmer-mysuru", db=db)
    assert link["batch_id"] == bid

    # 1. Sparse/no readings -> Low confidence & Offline message
    user = db.query_one("SELECT * FROM users WHERE uid = ?", ("demo-farmer-mysuru",))
    fg_empty = assess_batch_freshness(batch, user=user, db=db, persist=False)
    assert fg_empty["confidence"] == "Low"
    assert "Offline" in fg_empty["connection_status"]

    # 2. Old stale LIVE reading (>30 min ago) -> Offline with exact last reading timestamp
    stale_ts = (datetime.now(timezone.utc) - timedelta(minutes=35)).isoformat()
    ingest_sensor_reading(
        ReadingIngest(
            device_id="esp32-01",
            temperature_c=27.0,
            humidity_pct=84.0,
            moisture_pct=92.0,
            source=SourceBadge.LIVE,
            recorded_at=stale_ts,
        ),
        uid="demo-farmer-mysuru",
        db=db,
    )
    series_stale = read_batch_sensor_series(bid, uid="demo-farmer-mysuru", db=db)
    assert series_stale["connection_status"] == "Offline"
    assert stale_ts in series_stale["status_message"]

    # 3. Moisture isolation: soil_preharvest moisture 92% must NEVER reduce shelf life or count as storage humidity
    db.execute("UPDATE users SET moisture_sensor_type = 'soil_preharvest' WHERE uid = ?", ("demo-farmer-mysuru",))
    user_soil = db.query_one("SELECT * FROM users WHERE uid = ?", ("demo-farmer-mysuru",))
    fg_soil = assess_batch_freshness(batch, user=user_soil, db=db, persist=False)
    assert fg_soil["moisture_used_in_freshness"] is False
    assert "Soil Moisture (optional, pre-harvest)" in fg_soil["moisture_label"]

    db.execute("UPDATE users SET moisture_sensor_type = 'none' WHERE uid = ?", ("demo-farmer-mysuru",))
    user_none = db.query_one("SELECT * FROM users WHERE uid = ?", ("demo-farmer-mysuru",))
    fg_none = assess_batch_freshness(batch, user=user_none, db=db, persist=False)
    assert (fg_soil["days_left_min"], fg_soil["days_left_max"]) == (fg_none["days_left_min"], fg_none["days_left_max"])

    # 4. Recent hot + high-humidity + sudden weight-drop readings -> High confidence, High risk, deduplicated alerts
    update_user_thresholds(
        "demo-farmer-mysuru",
        AlertThresholdUpdate(temp_high_c=29.0, temp_critical_c=33.0, humidity_high_pct=93.0, sudden_weight_drop_pct=3.0),
        db=db,
    )
    now = datetime.now(timezone.utc)
    for i, w in enumerate([75.0, 74.5, 70.0]):
        ingest_sensor_reading(
            ReadingIngest(
                device_id="esp32-01",
                temperature_c=34.2,
                humidity_pct=96.0,
                weight_kg=w,
                source=SourceBadge.LIVE,
                recorded_at=(now - timedelta(minutes=2 - i)).isoformat(),
            ),
            uid="demo-farmer-mysuru",
            db=db,
        )

    fg_hot = assess_batch_freshness(batch, user=user_none, db=db, persist=True)
    assert fg_hot["connection_status"] == "Online"
    assert fg_hot["confidence"] == "High"
    assert fg_hot["risk_level"] == "High"
    assert len(fg_hot["storage_actions"]) >= 2

    # Deduplication check: running assessment twice does not duplicate unacked alerts
    count_before = len(db.query_all("SELECT * FROM alerts WHERE uid = ? AND acknowledged = 0", ("demo-farmer-mysuru",)))
    assess_batch_freshness(batch, user=user_none, db=db, persist=False)
    count_after = len(db.query_all("SELECT * FROM alerts WHERE uid = ? AND acknowledged = 0", ("demo-farmer-mysuru",)))
    assert count_before == count_after
    assert count_before >= 2  # temp_critical + humidity_high + sudden_weight_drop
