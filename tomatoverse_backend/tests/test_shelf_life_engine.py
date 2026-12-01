from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    import pytest
except ImportError:  # pragma: no cover
    class _DummyPytest:
        @staticmethod
        def fixture(fn):
            return fn
    pytest = _DummyPytest()
from app.db.store import LocalEmulatorStore
from app.schemas.models import ReadingIngest, SourceBadge
from app.services.decision_engine import evaluate_crate_shelf_life
from app.services.ingestion import process_reading_ingest


@pytest.fixture
def store(tmp_path):
    s = LocalEmulatorStore(db_path=tmp_path / "test_db.json")
    s.reset_for_tests()
    return s


def test_shelf_life_range_and_moisture_isolation(store):
    today = datetime.now(timezone.utc).date().isoformat()
    crate = store.set(
        "crates",
        "CRATE-SL-1",
        {
            "crate_id": "CRATE-SL-1",
            "uid": "demo-farmer-mysuru",
            "label": "Green Crate",
            "variety": "arka_rakshak",
            "ripeness_stage": "mature_green",
            "harvest_date": today,
            "initial_weight_kg": 25.0,
            "current_weight_kg": 25.0,
            "farmer_damage_pct": 0.0,
            "status": "active",
        },
    )
    # 3 LIVE cool readings -> High confidence, HOLD category, moisture sensor ignored!
    for i in range(3):
        process_reading_ingest(
            ReadingIngest(
                device_id="esp32-1",
                crate_id="CRATE-SL-1",
                temperature_c=19.0,
                humidity_pct=88.0,
                moisture_pct=15.0,  # extreme soil dryness should NOT reduce shelf life!
                source=SourceBadge.LIVE,
            ),
            uid="demo-farmer-mysuru",
            store=store,
        )
    user_unconfigured = {"uid": "demo-farmer-mysuru", "moisture_sensor_type": "unconfigured"}
    ev = evaluate_crate_shelf_life(crate, user=user_unconfigured, store=store)
    assert ev["category"] == "HOLD"
    assert ev["confidence"] == "High"
    assert ev["shelf_life_source"] == "ESTIMATE"
    assert "about" in ev["shelf_life_label"]
    assert any("ignored" in f.lower() for f in ev["factors"])


def test_shelf_life_red_hot_damaged_is_sell_first_low_confidence_without_live(store):
    two_days_ago = (datetime.now(timezone.utc).date() - timedelta(days=2)).isoformat()
    crate = store.set(
        "crates",
        "CRATE-SL-2",
        {
            "crate_id": "CRATE-SL-2",
            "uid": "demo-farmer-mysuru",
            "label": "Hot Red Crate",
            "variety": "naati_local",
            "ripeness_stage": "red",
            "harvest_date": two_days_ago,
            "initial_weight_kg": 25.0,
            "current_weight_kg": 23.0,  # 8% shrink
            "farmer_damage_pct": 18.0,
            "status": "active",
        },
    )
    ev = evaluate_crate_shelf_life(crate, user={"moisture_sensor_type": "none"}, store=store)
    assert ev["category"] == "SELL_FIRST"
    assert ev["risk"] == "High"
    assert ev["confidence"] == "Low"  # No readings at all
    assert ev["estimated_grade"] == "C"
