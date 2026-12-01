from __future__ import annotations

import asyncio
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

import httpx
from app.core.config import settings
from app.db.store import get_store
from app.main import app


class SyncASGIClient:
    """Synchronous wrapper over httpx.AsyncClient + ASGITransport (avoids anyio portal socketpair on Windows)."""

    def __init__(self, asgi_app):
        self._app = asgi_app

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        async def _call():
            transport = httpx.ASGITransport(app=self._app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.request(method, url, **kwargs)

        return asyncio.run(_call())

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def patch(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PATCH", url, **kwargs)


@pytest.fixture
def client(tmp_path):
    settings.ENABLE_SENSOR_BRIDGE_POLL = False
    store = get_store()
    store.db_path = tmp_path / "api_test.json"
    store.reset_for_tests()
    return SyncASGIClient(app)


def test_end_to_end_demo_farmer_and_uid_isolation(client):
    # 1. One-tap Demo Farmer login
    r = client.post("/auth/demo-farmer")
    assert r.status_code == 200
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Sell-First Board has 4 ranked crates with Why? explanations
    board = client.get("/recommendations/sell-first", headers=headers).json()
    assert board["total_crates"] == 4
    assert board["board"][0]["category"] == "SELL_FIRST"
    assert len(board["board"][0]["factors"]) >= 2

    # 3. Rescue Mode triggers for hot/damaged Crate A
    rescue = client.get("/rescue/CRATE-MYS-001", headers=headers).json()
    assert rescue["rescue_triggered"] is True
    assert len(rescue["ranked_buyers"]) >= 3
    assert rescue["ranked_buyers"][0]["whatsapp_link"].startswith("https://wa.me/")

    # 4. Storage Advisor Done -> Verify loop
    adv = client.get("/advisor/CRATE-MYS-001", headers=headers).json()
    first_act = adv["actions"][0]
    done_res = client.post(f"/advisor/actions/{first_act['action_id']}/done", headers=headers)
    assert done_res.status_code == 200
    assert done_res.json()["action"]["status"] == "done_verifying"

    # Submit cooler manual reading -> verify reports "worked"
    client.post(
        "/readings/manual",
        json={"crate_id": "CRATE-MYS-001", "temperature_c": 24.0, "humidity_pct": 86.0},
        headers=headers,
    )
    ver_res = client.post(f"/advisor/actions/{first_act['action_id']}/verify", headers=headers).json()
    assert ver_res["action"]["status"] == "worked"

    # 5. Learning Engine enforces "not enough data yet" when outcomes < 5
    analytics = client.get("/analytics/summary", headers=headers).json()
    assert analytics["loss_pattern_insight"]["ready"] is False
    assert "not enough data yet" in analytics["loss_pattern_insight"]["message"].lower()

    # 6. Grounded Assistant in Kannada & English
    kn_res = client.post(
        "/assistant/ask",
        json={"question": "ಯಾವ ಕ್ರೇಟ್ ಮೊದಲು ಮಾರಬೇಕು?", "language": "kn"},
        headers=headers,
    ).json()
    assert kn_res["intent"] == "sell_first"
    assert "Crate A" in kn_res["reply"]

    # 7. CSV Export
    csv_res = client.get("/export/csv", headers=headers)
    assert csv_res.status_code == 200
    assert "CRATE-MYS-001" in csv_res.text

    # 8. Strict UID isolation: another farmer cannot view demo farmer's crate
    otp_res = client.post("/auth/phone/verify-otp", json={"phone": "+919900001111", "otp": "123456"}).json()
    other_headers = {"Authorization": f"Bearer {otp_res['access_token']}"}
    assert client.get("/crates/CRATE-MYS-001/status", headers=other_headers).status_code == 404
