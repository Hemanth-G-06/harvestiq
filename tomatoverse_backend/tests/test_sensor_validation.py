from __future__ import annotations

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
from app.services.ingestion import process_reading_ingest
from app.services.sensor_bridge import normalize_existing_node_payload


@pytest.fixture
def store(tmp_path):
    s = LocalEmulatorStore(db_path=tmp_path / "test_db.json")
    s.reset_for_tests()
    return s


def test_implausible_reading_rejected_and_alerted(store):
    res = process_reading_ingest(
        ReadingIngest(
            device_id="esp32-test",
            temperature_c=95.0,
            humidity_pct=130.0,
            weight_kg=25.0,
            source=SourceBadge.LIVE,
        ),
        uid="demo-farmer-mysuru",
        store=store,
    )
    assert res["reading"]["is_valid"] is False
    assert any("implausible_temperature" in f for f in res["reading"]["validation_flags"])
    assert any(a["type"] == "implausible_reading" for a in res["alerts"])


def test_calibration_offsets_and_weight_loss_alert(store):
    crate = store.set(
        "crates",
        "CRATE-T1",
        {
            "crate_id": "CRATE-T1",
            "uid": "demo-farmer-mysuru",
            "label": "Test Crate",
            "variety": "arka_rakshak",
            "ripeness_stage": "turning",
            "harvest_date": "2026-12-01",
            "initial_weight_kg": 25.0,
            "current_weight_kg": 25.0,
            "status": "active",
        },
    )
    device = {
        "device_id": "esp32-cal",
        "uid": "demo-farmer-mysuru",
        "crate_id": crate["crate_id"],
        "temp_offset": -1.5,
        "humidity_offset": 2.0,
        "weight_tare": 0.5,
        "weight_scale": 1.0,
    }
    res = process_reading_ingest(
        ReadingIngest(
            device_id="esp32-cal",
            temperature_c=33.0,  # calibrated -> 31.5°C -> too_hot alert
            humidity_pct=70.0,   # calibrated -> 72.0% -> too_dry alert
            weight_kg=23.0,      # tared -> 22.5 kg -> 10% drop -> sudden_weight_drop alert
            source=SourceBadge.LIVE,
        ),
        uid="demo-farmer-mysuru",
        device=device,
        store=store,
    )
    rd = res["reading"]
    assert rd["is_valid"] is True
    assert rd["temperature_c"] == 31.5
    assert rd["humidity_pct"] == 72.0
    assert rd["weight_kg"] == 22.5
    alert_types = {a["type"] for a in res["alerts"]}
    assert "too_hot" in alert_types
    assert "too_dry" in alert_types
    assert "sudden_weight_drop" in alert_types


def test_existing_node_sensor_bridge_preserves_truthfulness():
    # Static initial_default placeholder from untouched Node server must be ignored
    assert normalize_existing_node_payload({"source": "initial_default", "telemetry": {"temperature": 27.3}}) is None

    # Real MQTT/ESP32 payload from untouched Node server maps temp, humidity, soilPct, ldrPct without faking weight
    norm = normalize_existing_node_payload(
        {
            "source": "memory_cache",
            "telemetry": {
                "deviceId": "esp32-01",
                "temperature": 29.4,
                "humidity": 78.2,
                "soilPct": 44,
                "ldrPct": 82,
                "timestamp": "2026-12-01T06:00:00Z",
            },
        }
    )
    assert norm is not None
    assert norm.temperature_c == 29.4
    assert norm.humidity_pct == 78.2
    assert norm.moisture_pct == 44.0
    assert norm.light_pct == 82.0
    assert norm.weight_kg is None
    assert norm.source == SourceBadge.LIVE
