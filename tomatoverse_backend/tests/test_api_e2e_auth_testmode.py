from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import httpx

from app.core.config import settings
from app.main import app


class SyncASGIClient:
    def __init__(self, asgi_app):
        self._app = asgi_app

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        async def _call():
            transport = httpx.ASGITransport(app=self._app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.request(method, url, **kwargs)

        return asyncio.run(_call())

    def get(self, url: str, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs):
        return self.request("POST", url, **kwargs)

    def patch(self, url: str, **kwargs):
        return self.request("PATCH", url, **kwargs)

    def put(self, url: str, **kwargs):
        return self.request("PUT", url, **kwargs)


def test_e2e_auth_roles_test_mode_and_voice_assistant(db):
    settings.ENABLE_SENSOR_BRIDGE_POLL = False
    c = SyncASGIClient(app)

    # 1. Register Farmer & Buyer, login Admin
    r_farmer = c.post(
        "/auth/register",
        json={
            "full_name": "Raju Farmer",
            "mobile_number": "9880011223",
            "password": "Password123",
            "confirm_password": "Password123",
            "district": "Mysuru",
            "state": "Karnataka",
            "role": "farmer",
            "preferred_language": "en",
        },
    )
    assert r_farmer.status_code == 200
    f_hdr = {"Authorization": f"Bearer {r_farmer.json()['access_token']}"}

    r_buyer = c.post(
        "/auth/register",
        json={
            "full_name": "Hotel B",
            "mobile_number": "9880011224",
            "password": "Password123",
            "confirm_password": "Password123",
            "district": "Mysuru",
            "state": "Karnataka",
            "role": "buyer",
            "preferred_language": "en",
        },
    )
    assert r_buyer.status_code == 200
    b_hdr = {"Authorization": f"Bearer {r_buyer.json()['access_token']}"}

    r_admin = c.post(
        "/auth/login",
        json={"mobile_number": "9845000999", "password": "admin1234", "role": "farmer"},
    )
    assert r_admin.status_code == 200
    a_hdr = {"Authorization": f"Bearer {r_admin.json()['access_token']}"}

    # 2. Role permissions: farmer cannot toggle admin Test Mode (403) or call buyer portal offer endpoint (403)
    assert c.post("/settings/test-mode?enabled=true", headers=f_hdr).status_code == 403
    assert c.post("/mandi-connect/buyer/offers", json={"batch_id": "x", "price_per_kg_inr": 20, "quantity_kg": 10, "valid_until": "2026-12-10"}, headers=f_hdr).status_code == 403
    assert c.post("/harvest-vision/batches", json={"batch_name": "X", "harvest_date": "2026-12-01", "quantity_crates": 1, "initial_weight_kg": 25}, headers=b_hdr).status_code == 403

    # 3. Empty DB Dashboard works cleanly without fake numbers
    dash_empty = c.get("/dashboard/summary", headers=f_hdr).json()
    assert dash_empty["active_batches_count"] == 0
    assert dash_empty["sensor_summary"]["source"] == "OFFLINE"

    # 4. Farmer registers real batch + ESP32 sends real LIVE reading
    real_batch = c.post(
        "/harvest-vision/batches",
        json={"batch_name": "Real Farmer Lot", "harvest_date": datetime.now(timezone.utc).date().isoformat(), "quantity_crates": 2, "initial_weight_kg": 50.0, "location": "Varuna"},
        headers=f_hdr,
    )
    assert real_batch.status_code == 200
    real_bid = real_batch.json()["batch"]["batch_id"]

    # Cross-user isolation: another farmer/buyer cannot mutate farmer's batch
    assert c.patch(f"/harvest-vision/batches/{real_bid}", json={"location": "Hacked"}, headers=b_hdr).status_code == 403

    # Preserved ESP32 reading ingestion
    ing = c.post(
        "/ingest/reading",
        headers={"X-Device-Token": "tv_dev_demo_token_001"},
        json={"device_id": "esp32-crate-01", "temperature_c": 26.5, "humidity_pct": 84.0, "source": "LIVE"},
    )
    assert ing.status_code == 200
    real_readings_before = len(db.query_all("SELECT * FROM readings"))

    # 5. Admin enables TEST MODE -> seeds SAMPLE data + SIMULATED feed in separate table (never into `readings`)
    tm_on = c.post("/settings/test-mode?enabled=true", headers=a_hdr)
    assert tm_on.status_code == 200
    assert tm_on.json()["enabled"] is True
    assert len(db.query_all("SELECT * FROM batches WHERE is_sample = 1")) == 3
    assert len(db.query_all("SELECT * FROM test_sensor_readings")) >= 3
    assert len(db.query_all("SELECT * FROM readings")) == real_readings_before  # Real sensor table untouched!

    # 6. Voice Assistant works across modules in English & Kannada
    va_en = c.post("/assistant/ask", json={"question": "Which batch should I sell first?", "language": "en"}, headers=a_hdr).json()
    assert va_en["intent"] == "sell_first"
    assert "TV-" in va_en["reply"]
    va_kn = c.post("/assistant/ask", json={"question": "ಯಾವ ಬ್ಯಾಚ್ ಮೊದಲು ಮಾರಬೇಕು?", "language": "kn"}, headers=a_hdr).json()
    assert va_kn["intent"] == "sell_first"

    # 7. Admin disables TEST MODE -> purges all SAMPLE/SIMULATED data while preserving real farmer batch & real readings
    tm_off = c.post("/settings/test-mode?enabled=false", headers=a_hdr)
    assert tm_off.status_code == 200
    assert len(db.query_all("SELECT * FROM batches WHERE is_sample = 1")) == 0
    assert len(db.query_all("SELECT * FROM test_sensor_readings")) == 0
    assert db.query_one("SELECT * FROM batches WHERE batch_id = ?", (real_bid,)) is not None
    assert len(db.query_all("SELECT * FROM readings")) == real_readings_before
