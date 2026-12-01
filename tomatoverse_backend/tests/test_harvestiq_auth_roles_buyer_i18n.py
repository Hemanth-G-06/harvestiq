from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import httpx

from app.core.auth import hash_secret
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


def test_mandatory_auth_states_and_sensor_token(db):
    settings.ENABLE_SENSOR_BRIDGE_POLL = False
    c = SyncASGIClient(app)

    # States list is public
    st = c.get("/auth/states")
    assert st.status_code == 200
    assert "Karnataka" in st.json()["states"]

    # Unauthenticated calls fail with 401
    for path in (
        "/me",
        "/dashboard/summary",
        "/harvest-vision/batches",
        "/fresh-guard/overview",
        "/mandi-connect/buyer/batches",
        "/notifications",
        "/sensor-bridge/status",
    ):
        r = c.get(path)
        assert r.status_code == 401, f"Expected 401 for {path}, got {r.status_code}"
        assert "no-store" in r.headers.get("cache-control", "")

    # ESP32 device ingestion endpoint continues to work with X-Device-Token without user login
    ing = c.post(
        "/ingest/reading",
        headers={"X-Device-Token": "tv_dev_demo_token_001"},
        json={"device_id": "esp32-crate-01", "temperature_c": 24.5, "humidity_pct": 85.0, "source": "LIVE"},
    )
    assert ing.status_code == 200


def test_registration_validation_role_mismatch_and_lockout(db):
    settings.ENABLE_SENSOR_BRIDGE_POLL = False
    c = SyncASGIClient(app)

    # Invalid mobile numbers rejected (9 digits, alpha)
    for bad_mobile in ("987654321", "98abc12345"):
        r_bad = c.post(
            "/auth/register",
            json={
                "full_name": "Invalid Mobile",
                "mobile_number": bad_mobile,
                "password": "Password123",
                "confirm_password": "Password123",
                "district": "Mysuru",
                "state": "Karnataka",
                "role": "farmer",
            },
        )
        assert r_bad.status_code in (400, 422)

    # Weak / digits-only password rejected
    r_weak = c.post(
        "/auth/register",
        json={
            "full_name": "Weak Pass",
            "mobile_number": "9900112233",
            "password": "12345678",
            "confirm_password": "12345678",
            "district": "Mysuru",
            "state": "Karnataka",
            "role": "farmer",
        },
    )
    assert r_weak.status_code == 400

    # +91 normalization succeeds
    r_ok = c.post(
        "/auth/register",
        json={
            "full_name": "Kaveri Grower",
            "mobile_number": "+91 9900112233",
            "password": "Password123",
            "confirm_password": "Password123",
            "district": "Mysuru",
            "state": "Karnataka",
            "role": "farmer",
        },
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["user"]["mobile_number"] == "9900112233"
    assert r_ok.json()["user"]["role"] == "farmer"

    # Duplicate mobile fails with 409 even on different role
    r_dup = c.post(
        "/auth/register",
        json={
            "full_name": "Dup Buyer",
            "mobile_number": "9900112233",
            "password": "Password123",
            "confirm_password": "Password123",
            "district": "Mysuru",
            "state": "Karnataka",
            "role": "buyer",
        },
    )
    assert r_dup.status_code == 409

    # Wrong role at login yields explicit role mismatch error
    r_wrong_role = c.post(
        "/auth/login",
        json={"mobile_number": "9900112233", "password": "Password123", "role": "buyer"},
    )
    assert r_wrong_role.status_code == 403
    assert "registered as a Farmer" in r_wrong_role.json()["detail"]

    # Non-existent mobile returns generic error (does not leak existence)
    r_no_user = c.post(
        "/auth/login",
        json={"mobile_number": "9111222333", "password": "Password123", "role": "farmer"},
    )
    assert r_no_user.status_code == 401
    assert "Invalid mobile number or password" in r_no_user.json()["detail"]

    # Repeated failed attempts trigger lockout (429)
    for _ in range(5):
        c.post(
            "/auth/login",
            json={"mobile_number": "9900112233", "password": "WrongPassword1", "role": "farmer"},
        )
    r_locked = c.post(
        "/auth/login",
        json={"mobile_number": "9900112233", "password": "Password123", "role": "farmer"},
    )
    assert r_locked.status_code == 429


def test_session_cookie_logout_and_forgot_password_otp_flow(db):
    settings.ENABLE_SENSOR_BRIDGE_POLL = False
    c = SyncASGIClient(app)

    reg = c.post(
        "/auth/register",
        json={
            "full_name": "Reset Buyer",
            "mobile_number": "9845112233",
            "password": "OldPassword1",
            "confirm_password": "OldPassword1",
            "district": "Mysuru",
            "state": "Karnataka",
            "role": "buyer",
        },
    )
    assert reg.status_code == 200
    token = reg.json()["access_token"]
    cookie_val = reg.cookies.get(settings.SESSION_COOKIE_NAME)
    assert cookie_val == token

    # Valid session works
    me = c.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200

    # Logout invalidates server-side session
    out = c.post("/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert out.status_code == 200
    me_after = c.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert me_after.status_code == 401

    # Forgot Password OTP flow (DEV MODE banner)
    req_otp = c.post("/auth/forgot-password/request", json={"mobile_number": "9845112233"})
    assert req_otp.status_code == 200
    body = req_otp.json()
    assert "DEV MODE" in (body.get("banner") or "")
    otp = body["dev_otp"]
    assert len(otp) == 6 and otp.isdigit()

    # Wrong OTP increments attempts and rejects
    bad_ver = c.post("/auth/forgot-password/verify", json={"mobile_number": "9845112233", "otp": "000000"})
    assert bad_ver.status_code == 400

    # Correct OTP verifies and resets password once
    ok_ver = c.post("/auth/forgot-password/verify", json={"mobile_number": "9845112233", "otp": otp})
    assert ok_ver.status_code == 200
    ok_rst = c.post(
        "/auth/forgot-password/reset",
        json={
            "mobile_number": "9845112233",
            "otp": otp,
            "new_password": "NewPassword9",
            "confirm_password": "NewPassword9",
        },
    )
    assert ok_rst.status_code == 200

    # Reusing the same OTP must fail
    reuse = c.post(
        "/auth/forgot-password/reset",
        json={
            "mobile_number": "9845112233",
            "otp": otp,
            "new_password": "NewPassword10",
            "confirm_password": "NewPassword10",
        },
    )
    assert reuse.status_code == 400

    # Expired OTP rejection
    past = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
    db.execute(
        """
        INSERT INTO password_reset_otps (
            otp_id, mobile_number, otp_hash, expires_at, attempts, max_attempts, used, last_sent_at, created_at
        ) VALUES ('otp_exp_1', '9845112233', ?, ?, 0, 5, 0, ?, ?)
        """,
        (hash_secret(f"654321:9845112233:{settings.JWT_SECRET}"), past, past, past),
    )
    exp_res = c.post("/auth/forgot-password/verify", json={"mobile_number": "9845112233", "otp": "654321"})
    assert exp_res.status_code == 400

    # New password works for login
    login_new = c.post(
        "/auth/login",
        json={"mobile_number": "9845112233", "password": "NewPassword9", "role": "buyer"},
    )
    assert login_new.status_code == 200


def test_role_isolation_marketplace_privacy_and_8lang_buyer_assistant(db):
    settings.ENABLE_SENSOR_BRIDGE_POLL = False
    c = SyncASGIClient(app)

    # Register Farmer & Buyer
    f_res = c.post(
        "/auth/register",
        json={
            "full_name": "Siddappa Farmer",
            "mobile_number": "9845223344",
            "password": "Password123",
            "confirm_password": "Password123",
            "district": "Mysuru",
            "state": "Karnataka",
            "role": "farmer",
            "preferred_language": "kn",
        },
    ).json()
    f_hdr = {"Authorization": f"Bearer {f_res['access_token']}"}

    b_res = c.post(
        "/auth/register",
        json={
            "full_name": "Metro Hotel",
            "mobile_number": "9845334455",
            "password": "Password123",
            "confirm_password": "Password123",
            "district": "Mysuru",
            "state": "Karnataka",
            "role": "buyer",
            "preferred_language": "ur",
        },
    ).json()
    b_hdr = {"Authorization": f"Bearer {b_res['access_token']}"}

    # Buyer is strictly blocked from all farmer modules (403)
    for farmer_path in (
        "/dashboard/summary",
        "/harvest-vision/batches",
        "/fresh-guard/overview",
        "/harvest-optimizer/recommendations",
        "/smart-logistics/requests",
        "/mandi-connect/buyers",
        "/sensor-bridge/status",
    ):
        assert c.get(farmer_path, headers=b_hdr).status_code == 403

    # Farmer is blocked from buyer portal endpoints
    assert c.get("/mandi-connect/buyer/batches", headers=f_hdr).status_code == 403
    assert c.get("/mandi-connect/buyer/offers", headers=f_hdr).status_code == 403

    # Empty inventory: buyer assistant across all 8 languages honestly says unavailable (no fake stock)
    for lang in ("en", "kn", "hi", "te", "ta", "ml", "mr", "ur"):
        res_empty = c.post(
            "/assistant/ask",
            json={"question": "Which batches are available?", "language": lang},
            headers=b_hdr,
        )
        assert res_empty.status_code == 200
        assert res_empty.json()["language"] == lang
        assert "batches" not in res_empty.json()["grounded_data"]
        assert len(res_empty.json()["reply"]) > 5

    # Farmer creates a batch & publishes it for buyers
    b_created = c.post(
        "/harvest-vision/batches",
        json={
            "batch_name": "Nanjangud Red Lot",
            "variety": "Arka Rakshak",
            "harvest_date": datetime.now(timezone.utc).date().isoformat(),
            "quantity_crates": 10,
            "initial_weight_kg": 250.0,
            "location": "Mysuru",
            "grade": "A",
            "ripeness_stage": "pink",
        },
        headers=f_hdr,
    )
    assert b_created.status_code == 200
    batch_id = b_created.json()["batch"]["batch_id"]

    pub = c.post(
        f"/harvest-vision/batches/{batch_id}/publish",
        json={"published": True, "published_quantity_kg": 200.0, "asking_price_per_kg_inr": 32.0},
        headers=f_hdr,
    )
    assert pub.status_code == 200

    # Buyer browses & filters published batches; phone MUST be locked before offer acceptance
    browse = c.get("/mandi-connect/buyer/batches?district=Mysuru&grade=A&min_qty=100", headers=b_hdr)
    assert browse.status_code == 200
    listings = browse.json()["batches"]
    assert len(listings) == 1
    assert listings[0]["batch_id"] == batch_id
    assert listings[0]["contact_locked"] is True
    assert listings[0]["seller_phone"] is None

    # Populated inventory: all 8 languages return grounded batch name in reply
    for lang, q in (
        ("en", "Which batches are available near me?"),
        ("kn", "ಹತ್ತಿರ ಲಭ್ಯವಿರುವ ಟೊಮೆಟೊ ಬ್ಯಾಚ್ ಯಾವುದು?"),
        ("hi", "मेरे पास कौन से बैच उपलब्ध हैं?"),
        ("te", "నా దగ్గర ఏ బ్యాచ్‌లు అందుబాటులో ఉన్నాయి?"),
        ("ta", "என் அருகில் என்ன தக்காளி தொகுப்புகள் உள்ளன?"),
        ("ml", "സമീപം ഏതൊക്കെ ബാച്ചുകൾ ലഭ്യമാണ്?"),
        ("mr", "जवळ कोणते बॅच उपलब्ध आहेत?"),
        ("ur", "میرے قریب کون سے بیچ دستیاب ہیں؟"),
    ):
        va = c.post("/assistant/ask", json={"question": q, "language": lang}, headers=b_hdr)
        assert va.status_code == 200
        assert "Nanjangud Red Lot" in va.json()["reply"]

    # Buyer submits purchase offer
    offer_res = c.post(
        "/mandi-connect/buyer/offers",
        json={
            "batch_id": batch_id,
            "price_per_kg_inr": 31.0,
            "quantity_kg": 100.0,
            "valid_until": (datetime.now(timezone.utc) + timedelta(days=2)).date().isoformat(),
            "pickup_terms": "delivery",
            "note": "Need morning delivery",
        },
        headers=b_hdr,
    )
    assert offer_res.status_code == 200
    offer_id = offer_res.json()["offer"]["offer_id"]

    # Still locked before acceptance
    my_offers_before = c.get("/mandi-connect/buyer/offers", headers=b_hdr).json()["offers"]
    assert my_offers_before[0]["contact_locked"] is True
    assert my_offers_before[0]["seller_phone"] is None

    # Farmer accepts offer -> unlocks seller phone, syncs quantity, creates SmartLogistics delivery, notifies buyer
    acc = c.post(
        f"/mandi-connect/offers/{offer_id}/respond",
        json={"action": "accept"},
        headers=f_hdr,
    )
    assert acc.status_code == 200

    my_offers_after = c.get("/mandi-connect/buyer/offers", headers=b_hdr).json()["offers"]
    assert my_offers_after[0]["status"] == "accepted"
    assert my_offers_after[0]["contact_locked"] is False
    assert "9845223344" in (my_offers_after[0]["seller_phone"] or "")
    assert my_offers_after[0]["delivery"] is not None
    assert my_offers_after[0]["delivery"]["status"] == "Requested"

    # Batch remaining/published quantity adjusted
    updated_batch = c.get(f"/harvest-vision/batches/{batch_id}", headers=f_hdr).json()["batch"]
    assert float(updated_batch["published_quantity_kg"]) == 100.0

    # Buyer notification created
    notifs = c.get("/notifications", headers=b_hdr).json()["notifications"]
    assert any("Accepted" in n["title"] or "Accepted" in n["message"] for n in notifs)
