from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

# Ensure backend package is importable when invoked as a standalone script
REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "tomatoverse_backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.auth import hash_secret  # noqa: E402
from app.db.store import LocalEmulatorStore, get_store, utc_now_iso  # noqa: E402
from app.schemas.models import ReadingIngest, SourceBadge  # noqa: E402
from app.services.ingestion import process_reading_ingest  # noqa: E402


def seed_demo_farmer_data(store: LocalEmulatorStore | None = None, uid: str = "demo-farmer-mysuru", force: bool = False) -> dict:
    store = store or get_store()
    existing_crates = store.list("crates", {"uid": uid})
    if existing_crates and not force:
        return {"seeded": False, "crates": len(existing_crates), "message": "Demo data already present"}

    today = datetime.now(timezone.utc).date()
    d_minus_2 = (today - timedelta(days=2)).isoformat()
    d_minus_1 = (today - timedelta(days=1)).isoformat()
    d_today = today.isoformat()

    # Register demo ESP32 device (links to Crate 1)
    store.set(
        "devices",
        "esp32-crate-01",
        {
            "device_id": "esp32-crate-01",
            "uid": uid,
            "device_token_hash": hash_secret("tv_dev_demo_token_001"),
            "crate_id": "CRATE-MYS-001",
            "sensor_type": "DHT22+HX711",
            "temp_offset": 0.0,
            "humidity_offset": 0.0,
            "weight_tare": 0.0,
            "weight_scale": 1.0,
            "status": "standby",
            "last_seen": utc_now_iso(),
        },
    )
    # Also map existing RootPulse ESP32 ID `esp32-01` if user connects existing hardware
    store.set(
        "devices",
        "esp32-01",
        {
            "device_id": "esp32-01",
            "uid": uid,
            "device_token_hash": hash_secret("tv_dev_existing_01"),
            "crate_id": "CRATE-MYS-002",
            "sensor_type": "Existing-RootPulse-Bridge",
            "temp_offset": 0.0,
            "humidity_offset": 0.0,
            "weight_tare": 0.0,
            "weight_scale": 1.0,
            "status": "standby",
            "last_seen": None,
        },
    )

    batch_id = "BATCH-VARUNA-01"
    store.set(
        "batches",
        batch_id,
        {
            "batch_id": batch_id,
            "uid": uid,
            "name": "Varuna Plot-1 Morning Harvest",
            "harvest_date": d_minus_1,
            "variety": "arka_rakshak",
            "total_crates": 4,
            "initial_kg": 102.0,
            "sold_kg": 24.0,
            "remaining_kg": 74.5,
            "spoiled_kg": 3.5,
            "revenue_inr": 528.0,
            "estimated_loss_inr": 77.0,
            "source": SourceBadge.SAMPLE.value,
            "created_at": utc_now_iso(),
        },
    )

    demo_crates = [
        {
            "crate_id": "CRATE-MYS-001",
            "uid": uid,
            "batch_id": batch_id,
            "label": "Crate A (Naati Red - Tin Shed)",
            "variety": "naati_local",
            "ripeness_stage": "red",
            "harvest_date": d_minus_2,
            "initial_weight_kg": 26.0,
            "current_weight_kg": 24.3,
            "weight_source": SourceBadge.SAMPLE.value,
            "weight_loss_pct": 6.54,
            "device_id": "esp32-crate-01",
            "farmer_damage_pct": 12.0,
            "storage_type": "tin_roof_shed",
            "qr_payload": "TOMATOVERSE:CRATE-MYS-001",
            "status": "active",
            "notes": "Hot shed corner; soft fruits spotted on top layer.",
            "created_at": utc_now_iso(),
        },
        {
            "crate_id": "CRATE-MYS-002",
            "uid": uid,
            "batch_id": batch_id,
            "label": "Crate B (Arka Rakshak Pink)",
            "variety": "arka_rakshak",
            "ripeness_stage": "pink",
            "harvest_date": d_minus_1,
            "initial_weight_kg": 25.0,
            "current_weight_kg": 24.6,
            "weight_source": SourceBadge.SAMPLE.value,
            "weight_loss_pct": 1.6,
            "device_id": "esp32-01",
            "farmer_damage_pct": 2.0,
            "storage_type": "ventilated_shed",
            "qr_payload": "TOMATOVERSE:CRATE-MYS-002",
            "status": "active",
            "notes": "Firm transport grade; ready for Mysuru or Bengaluru.",
            "created_at": utc_now_iso(),
        },
        {
            "crate_id": "CRATE-MYS-003",
            "uid": uid,
            "batch_id": batch_id,
            "label": "Crate C (Mature Green - Cool Shade)",
            "variety": "arka_rakshak",
            "ripeness_stage": "mature_green",
            "harvest_date": d_today,
            "initial_weight_kg": 26.0,
            "current_weight_kg": 25.9,
            "weight_source": SourceBadge.SAMPLE.value,
            "weight_loss_pct": 0.38,
            "device_id": None,
            "farmer_damage_pct": 0.0,
            "storage_type": "evaporative_shade",
            "qr_payload": "TOMATOVERSE:CRATE-MYS-003",
            "status": "active",
            "notes": "Fresh morning pick; kept under wet gunny cloth shade.",
            "created_at": utc_now_iso(),
        },
        {
            "crate_id": "CRATE-MYS-004",
            "uid": uid,
            "batch_id": batch_id,
            "label": "Crate D (Sahoo Turning Grade-A)",
            "variety": "hybrid_sahoo",
            "ripeness_stage": "turning",
            "harvest_date": d_minus_1,
            "initial_weight_kg": 25.0,
            "current_weight_kg": 24.8,
            "weight_source": SourceBadge.SAMPLE.value,
            "weight_loss_pct": 0.8,
            "device_id": None,
            "farmer_damage_pct": 1.0,
            "storage_type": "ventilated_shed",
            "qr_payload": "TOMATOVERSE:CRATE-MYS-004",
            "status": "active",
            "notes": "Ideal for pooling with Crate B in a shared tempo trip.",
            "created_at": utc_now_iso(),
        },
    ]

    for c in demo_crates:
        store.set("crates", c["crate_id"], c)

    # Seed clearly marked SAMPLE sensor readings for demo crates
    sample_readings = [
        ("CRATE-MYS-001", "esp32-crate-01", 32.4, 68.0, 24.3, 38.0, 78.0),
        ("CRATE-MYS-002", "esp32-01", 26.2, 84.0, 24.6, 42.0, 25.0),
        ("CRATE-MYS-003", "manual", 20.8, 88.0, 25.9, None, 15.0),
        ("CRATE-MYS-004", "manual", 24.5, 85.0, 24.8, None, 20.0),
    ]
    for cid, did, t, h, w, m, light in sample_readings:
        process_reading_ingest(
            ReadingIngest(
                device_id=did,
                crate_id=cid,
                temperature_c=t,
                humidity_pct=h,
                weight_kg=w,
                moisture_pct=m,
                light_pct=light,
                source=SourceBadge.SAMPLE,
            ),
            uid=uid,
            store=store,
        )

    # Seed 2 sample historical sale & loss records so Inventory & Analytics are non-empty,
    # while outcomes stay <5 so Learning Engine accurately reports "not enough data yet"!
    store.set(
        "sales",
        "sale_demo_01",
        {
            "sale_id": "sale_demo_01",
            "uid": uid,
            "crate_id": "CRATE-MYS-004",
            "batch_id": batch_id,
            "market_or_buyer": "Mysuru APMC (Bandipalya)",
            "sold_kg": 24.0,
            "price_per_kg_inr": 24.0,
            "transport_cost_inr": 26.0,
            "commission_inr": 22.0,
            "net_received_inr": 528.0,
            "source": SourceBadge.SAMPLE.value,
            "sold_at": utc_now_iso(),
        },
    )
    store.set(
        "losses",
        "loss_demo_01",
        {
            "loss_id": "loss_demo_01",
            "uid": uid,
            "crate_id": "CRATE-MYS-001",
            "batch_id": batch_id,
            "spoiled_kg": 3.5,
            "estimated_loss_inr": 77.0,
            "cause": "Afternoon shed heat > 32°C & bruised fruit",
            "source": SourceBadge.SAMPLE.value,
            "recorded_at": utc_now_iso(),
            "audit_trail": [{"event": "seeded_sample", "at": utc_now_iso()}],
        },
    )
    store.set(
        "outcomes",
        "out_demo_01",
        {
            "outcome_id": "out_demo_01",
            "uid": uid,
            "crate_id": "CRATE-MYS-004",
            "ripeness_stage": "turning",
            "rec_id": None,
            "predicted_shelf_life_mid_days": 4.2,
            "farmer_action": "Followed recommendation: sold at Mysuru APMC",
            "actual_shelf_life_days": 4.0,
            "actual_spoilage_pct": 3.0,
            "actual_price_per_kg": 24.0,
            "actual_transport_inr": 130.0,
            "dominant_cause": "none",
            "source": SourceBadge.SAMPLE.value,
            "recorded_at": utc_now_iso(),
        },
    )

    return {"seeded": True, "crates": len(demo_crates), "message": "Seeded 4 demo crates + sample market/loss history."}


if __name__ == "__main__":
    result = seed_demo_farmer_data(force=True)
    print(result)
