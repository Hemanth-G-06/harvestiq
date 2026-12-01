from __future__ import annotations

import asyncio
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.config import DATA_DIR
from app.db.database import Database, get_db, new_id, utc_now_iso
from app.modules.harvest_vision.service import register_batch
from app.modules.mandi_connect.service import register_buyer, submit_offer
from app.modules.smart_logistics.service import add_transport_option, create_transport_request
from app.schemas.models import (
    BatchCreateRequest,
    BuyerCreateRequest,
    OfferCreateRequest,
    RipenessStage,
    TransportOptionCreateRequest,
    TransportRequestCreate,
)
from app.services.events import event_bus

_sim_task: Optional[asyncio.Task[Any]] = None


def get_test_mode_state(db: Optional[Database] = None) -> Dict[str, Any]:
    db = db or get_db()
    row = db.query_one("SELECT value_json, updated_at FROM app_settings WHERE key = 'test_mode_enabled'")
    if not row:
        return {"enabled": False, "updated_at": None}
    val = json.loads(row["value_json"])
    return {"enabled": bool(val.get("enabled", False)), "updated_at": row["updated_at"]}


async def _simulated_feed_loop() -> None:
    """Writes SIMULATED readings ONLY to `test_sensor_readings`, never into real `readings`."""
    while True:
        db = get_db()
        if not get_test_mode_state(db)["enabled"]:
            break
        sample_batches = db.query_all("SELECT batch_id, uid FROM batches WHERE is_sample = 1 AND status IN ('active', 'partial') LIMIT 3")
        for b in sample_batches:
            db.execute(
                """
                INSERT INTO test_sensor_readings (
                    reading_id, uid, batch_id, device_id, temperature_c, humidity_pct,
                    weight_kg, moisture_pct, light_pct, source, is_valid, validation_flags_json, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'SIMULATED', 1, '[]', ?)
                """,
                (
                    new_id("sim"),
                    b["uid"],
                    b["batch_id"],
                    f"sim-{b['batch_id'][-4:]}",
                    round(random.uniform(25.5, 33.8), 1),
                    round(random.uniform(70.0, 94.0), 1),
                    None,
                    round(random.uniform(35.0, 55.0), 1),
                    round(random.uniform(15.0, 65.0), 1),
                    utc_now_iso(),
                ),
            )
            await event_bus.publish(b["uid"], "simulated_reading", {"batch_id": b["batch_id"], "source": "SIMULATED"})
        await asyncio.sleep(10.0)


def seed_sample_demo_data(admin_uid: str, db: Optional[Database] = None) -> Dict[str, Any]:
    """
    Seeds clearly labelled SAMPLE batches, mandi prices (with history), buyers, offers,
    vehicles, and initial SIMULATED sensor readings (in `test_sensor_readings` only).
    """
    db = db or get_db()
    now = datetime.now(timezone.utc)
    today = now.date()

    # 1. Seed SAMPLE mandi prices + 4 days of historical prices for trend chart
    markets_path = DATA_DIR / "sample_markets.json"
    if markets_path.exists():
        with markets_path.open("r", encoding="utf-8") as f:
            mkts = json.load(f).get("markets", [])
        for m in mkts:
            mid = m["market_id"]
            for day_offset in range(4, -1, -1):
                ts = (now - timedelta(days=day_offset)).isoformat()
                for grade, base_p in m.get("prices_by_grade", {}).items():
                    delta = (-1.5 + day_offset * 0.4) if day_offset > 0 else 0.0
                    pid = f"smp_{mid}_{grade}_{day_offset}"
                    db.execute(
                        """
                        INSERT OR IGNORE INTO market_prices (
                            price_id, market_id, variety, grade, price_per_kg_inr,
                            source, recorded_at, entered_by, is_sample
                        ) VALUES (?, ?, 'all', ?, ?, 'SAMPLE', ?, ?, 1)
                        """,
                        (pid, mid, grade, round(max(5.0, float(base_p) + delta), 2), ts, admin_uid),
                    )

    # 2. Seed SAMPLE batches for demo-farmer-mysuru (and admin for immediate visibility)
    target_uid = "demo-farmer-mysuru"
    sample_batches_spec = [
        BatchCreateRequest(
            batch_name="Varuna Naati Red Lot",
            variety="naati_local",
            harvest_date=(today - timedelta(days=2)).isoformat(),
            quantity_crates=4,
            initial_weight_kg=100.0,
            location="Varuna, Mysuru",
            ripeness_stage=RipenessStage.RED,
            grade="C",
            defect_pct=14.0,
            storage_type="tin_roof_shed",
            notes="Sample urgent red lot (SAMPLE)",
            idempotency_key="sample_batch_01",
        ),
        BatchCreateRequest(
            batch_name="Arka Rakshak Pink Plot-2",
            variety="arka_rakshak",
            harvest_date=(today - timedelta(days=1)).isoformat(),
            quantity_crates=5,
            initial_weight_kg=125.0,
            location="Nanjangud Rd, Mysuru",
            ripeness_stage=RipenessStage.PINK,
            grade="B",
            defect_pct=3.0,
            storage_type="ventilated_shed",
            notes="Sample firm pink lot (SAMPLE)",
            idempotency_key="sample_batch_02",
        ),
        BatchCreateRequest(
            batch_name="Sahoo Mature Green Morning",
            variety="hybrid_sahoo",
            harvest_date=today.isoformat(),
            quantity_crates=6,
            initial_weight_kg=150.0,
            location="Varuna, Mysuru",
            ripeness_stage=RipenessStage.GREEN,
            grade="A",
            defect_pct=0.5,
            storage_type="evaporative_shade",
            notes="Sample long-shelf mature green lot (SAMPLE)",
            idempotency_key="sample_batch_03",
        ),
    ]

    created_batch_ids = []
    for spec in sample_batches_spec:
        existing = db.query_one("SELECT batch_id FROM batches WHERE idempotency_key = ?", (spec.idempotency_key,))
        if existing:
            created_batch_ids.append(existing["batch_id"])
            continue
        res = register_batch(spec, uid=target_uid, db=db, is_sample=True)
        created_batch_ids.append(res["batch"]["batch_id"])

    # 3. Seed isolated SIMULATED sensor readings in `test_sensor_readings`
    sim_profiles = [
        (created_batch_ids[0], 33.2, 70.0, 96.0),
        (created_batch_ids[1], 26.8, 84.0, 124.0),
        (created_batch_ids[2], 19.5, 88.0, 149.5),
    ]
    for bid, temp_c, hum_pct, w_kg in sim_profiles:
        for step in range(3):
            ts = (now - timedelta(minutes=(2 - step) * 20)).isoformat()
            db.execute(
                """
                INSERT INTO test_sensor_readings (
                    reading_id, uid, batch_id, device_id, temperature_c, humidity_pct,
                    weight_kg, moisture_pct, light_pct, source, is_valid, validation_flags_json, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'SIMULATED', 1, '[]', ?)
                """,
                (new_id("sim"), target_uid, bid, f"sim-{bid[-4:]}", round(temp_c + step * 0.3, 1), hum_pct, w_kg, 41.0, 35.0, ts),
            )

    # 4. Seed SAMPLE buyers & open offers
    buyers_path = DATA_DIR / "sample_buyers.json"
    if buyers_path.exists() and not db.query_one("SELECT 1 FROM buyers WHERE is_sample = 1"):
        with buyers_path.open("r", encoding="utf-8") as f:
            bdocs = json.load(f).get("buyers", [])
        for idx, b in enumerate(bdocs):
            created_b = register_buyer(
                BuyerCreateRequest(
                    name=b["name"],
                    buyer_type=b.get("category_label", b.get("category", "wholesale")),
                    contact=b["phone"],
                    whatsapp=b.get("whatsapp"),
                    location=b["district"],
                    district=b["district"].split("(")[0].strip(),
                    distance_km=float(b["distance_km"]),
                    accepted_grades=[g for g in b.get("accepted_qualities", ["A", "B"]) if g in ("A", "B", "C")] or ["B"],
                    accepted_quantity_kg=float(b.get("min_kg", 20.0)) * 4.0,
                    min_quantity_kg=float(b.get("min_kg", 10.0)),
                    notes=b.get("notes"),
                ),
                uid="demo-buyer-mysuru",
                is_sample=True,
                db=db,
            )
            submit_offer(
                OfferCreateRequest(
                    buyer_id=created_b["buyer_id"],
                    grade="A" if idx == 3 else ("C" if idx in (0, 2) else "B"),
                    price_per_kg_inr=round((float(b["price_band_min_inr"]) + float(b["price_band_max_inr"])) / 2.0 + 3.0, 2),
                    quantity_kg=80.0 if idx == 1 else 60.0,
                    valid_until=(today + timedelta(days=2)).isoformat(),
                    pickup_terms="farm_pickup" if idx in (1, 3) else "buyer_hub",
                    delivery_cost_inr=0.0 if idx in (1, 3) else 180.0,
                ),
                is_sample=True,
                db=db,
            )

    # 5. Seed SAMPLE transport vehicles & 2 compatible sample transport requests for shared-delivery demo
    if not db.query_one("SELECT 1 FROM transport_options WHERE is_sample = 1"):
        v1 = add_transport_option(
            TransportOptionCreateRequest(
                vehicle_type="Tata Ace Mini-Tempo (Sample)",
                capacity_kg=750.0,
                rate_per_km_inr=16.0,
                flat_fee_inr=100.0,
                loading_charge_inr=100.0,
                base_location="Bandipalya, Mysuru",
                contact="+919845000777",
            ),
            uid=admin_uid,
            is_sample=True,
            db=db,
        )
        add_transport_option(
            TransportOptionCreateRequest(
                vehicle_type="Mahindra Bolero Pickup (Sample)",
                capacity_kg=1200.0,
                rate_per_km_inr=19.0,
                flat_fee_inr=150.0,
                loading_charge_inr=150.0,
                base_location="Varuna, Mysuru",
                contact="+919845000888",
            ),
            uid=admin_uid,
            is_sample=True,
            db=db,
        )
        # Create two compatible open requests to showcase shared-delivery matching
        req_dt = (now + timedelta(hours=3)).replace(minute=0, second=0, microsecond=0).isoformat()
        if len(created_batch_ids) >= 2:
            create_transport_request(
                TransportRequestCreate(
                    batch_id=created_batch_ids[0],
                    pickup_location="Varuna Plot-1",
                    destination="Mysuru APMC (Bandipalya)",
                    destination_district="Mysuru",
                    quantity_kg=80.0,
                    required_datetime=req_dt,
                    window_hours=4.0,
                    vehicle_id=v1["vehicle_id"],
                    estimated_distance_km=14.0,
                ),
                uid=target_uid,
                role="admin",
                is_sample=True,
                db=db,
            )
            create_transport_request(
                TransportRequestCreate(
                    batch_id=created_batch_ids[1],
                    pickup_location="Nanjangud Rd Shed",
                    destination="Mysuru APMC (Bandipalya)",
                    destination_district="Mysuru",
                    quantity_kg=100.0,
                    required_datetime=req_dt,
                    window_hours=4.0,
                    vehicle_id=v1["vehicle_id"],
                    estimated_distance_km=16.0,
                ),
                uid=target_uid,
                role="admin",
                is_sample=True,
                db=db,
            )

    db.execute(
        "INSERT OR REPLACE INTO app_settings (key, value_json, updated_at) VALUES ('test_mode_enabled', ?, ?)",
        (json.dumps({"enabled": True, "updated_by": admin_uid}), utc_now_iso()),
    )

    return {
        "enabled": True,
        "seeded_batches": created_batch_ids,
        "message": "TEST MODE enabled: SAMPLE batches, prices, buyers, offers, vehicles, and SIMULATED sensor feed active.",
    }


def purge_sample_demo_data(admin_uid: str, db: Optional[Database] = None) -> Dict[str, Any]:
    """Removes all SAMPLE & SIMULATED data in one click without touching real user or sensor data."""
    db = db or get_db()
    with db.transaction() as conn:
        conn.execute("DELETE FROM test_sensor_readings")
        conn.execute("DELETE FROM sales WHERE is_sample = 1")
        conn.execute("DELETE FROM transport_requests WHERE is_sample = 1")
        conn.execute("DELETE FROM transport_options WHERE is_sample = 1")
        conn.execute("DELETE FROM offers WHERE is_sample = 1")
        conn.execute("DELETE FROM buyers WHERE is_sample = 1")
        conn.execute("DELETE FROM market_prices WHERE is_sample = 1")
        conn.execute("DELETE FROM batches WHERE is_sample = 1")
        conn.execute(
            "INSERT OR REPLACE INTO app_settings (key, value_json, updated_at) VALUES ('test_mode_enabled', ?, ?)",
            (json.dumps({"enabled": False, "updated_by": admin_uid}), utc_now_iso()),
        )
    return {
        "enabled": False,
        "message": "All SAMPLE and SIMULATED demo records removed. Real user accounts and real sensor readings preserved.",
    }


def start_simulated_feed_if_enabled() -> None:
    global _sim_task
    from app.core.config import settings

    if not settings.ENABLE_SENSOR_BRIDGE_POLL:
        return
    if get_test_mode_state()["enabled"]:
        if _sim_task is None or _sim_task.done():
            _sim_task = asyncio.create_task(_simulated_feed_loop())


def stop_simulated_feed() -> None:
    global _sim_task
    if _sim_task and not _sim_task.done():
        _sim_task.cancel()
        _sim_task = None
