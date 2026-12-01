from __future__ import annotations

import asyncio
import random
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.core.auth import (
    DEMO_OTP_CODE,
    create_access_token,
    get_current_user,
    hash_secret,
    require_admin,
    verify_device_token,
)
from app.core.config import DATA_DIR, settings
from app.db.store import get_store, utc_now_iso
from app.schemas.models import (
    AssistantAskRequest,
    BatchCreate,
    CrateCreate,
    CrateUpdate,
    DeviceCalibrationUpdate,
    DeviceCreate,
    EmailAuthRequest,
    LossCreate,
    ManualReadingInput,
    NetReturnRequest,
    OnboardingUpdate,
    OutcomeRecordRequest,
    PhoneOtpRequest,
    PhoneOtpVerify,
    ReadingIngest,
    SaleCreate,
    SourceBadge,
)
from app.services.assistant import answer_farmer_question
from app.services.decision_engine import evaluate_crate_shelf_life
from app.services.events import event_bus
from app.services.ingestion import check_offline_devices, process_reading_ingest
from app.services.inventory_loss import export_farmer_csv, record_loss, record_sale
from app.services.learning_engine import compute_analytics_and_learning, propose_rule_calibration, record_outcome
from app.services.market_engine import SampleMarketAdapter, rank_markets_for_load
from app.services.rescue_engine import generate_rescue_options
from app.services.sensor_bridge import bridge_state, sensor_bridge_loop
from app.services.split_sale import optimize_split_sale_plan
from app.services.storage_advisor import get_storage_actions_for_crate, mark_action_done, verify_action_effectiveness

import sys
if str(DATA_DIR) not in sys.path:
    sys.path.insert(0, str(DATA_DIR))
from seed_demo import seed_demo_farmer_data  # noqa: E402


_simulator_tasks: Dict[str, asyncio.Task[Any]] = {}


async def _run_user_simulator(uid: str) -> None:
    """Switchable background simulator clearly tagged SIMULATED."""
    store = get_store()
    while True:
        user = store.get("users", uid)
        if not user or not user.get("simulator_enabled"):
            break
        crates = store.list("crates", {"uid": uid, "status": "active"})
        if crates:
            c = crates[0]
            curr_w = float(c.get("current_weight_kg") or c.get("initial_weight_kg") or 25.0)
            new_w = round(max(10.0, curr_w - random.uniform(0.01, 0.03)), 2)
            payload = ReadingIngest(
                device_id=c.get("device_id") or "sim-esp32",
                crate_id=c["crate_id"],
                temperature_c=round(random.uniform(26.0, 33.2), 1),
                humidity_pct=round(random.uniform(68.0, 93.0), 1),
                weight_kg=new_w,
                light_pct=round(random.uniform(20.0, 78.0), 1),
                source=SourceBadge.SIMULATED,
            )
            res = process_reading_ingest(payload, uid=uid, store=store)
            await event_bus.publish(uid, "reading", res["reading"])
        await asyncio.sleep(10.0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop_event = asyncio.Event()
    bridge_task = None
    if settings.ENABLE_SENSOR_BRIDGE_POLL:
        bridge_task = asyncio.create_task(sensor_bridge_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        if bridge_task:
            bridge_task.cancel()
        for task in _simulator_tasks.values():
            task.cancel()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="TOMATOVERSE – Smart Tomato Post-Harvest Intelligence Platform API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> Dict[str, Any]:
    return {
        "service": settings.APP_NAME,
        "status": "healthy",
        "firebase_mode": settings.USE_FIREBASE,
        "existing_sensor_bridge": {
            "url": settings.EXISTING_SENSOR_BRIDGE_URL,
            "connected": bridge_state.connected,
            "last_error": bridge_state.error,
        },
        "timestamp": utc_now_iso(),
    }


# ==================== AUTH & ONBOARDING ====================


@app.post("/auth/demo-farmer")
async def login_demo_farmer() -> Dict[str, Any]:
    store = get_store()
    uid = "demo-farmer-mysuru"
    seed_demo_farmer_data(store=store, uid=uid, force=False)
    user = store.get("users", uid)
    token = create_access_token(uid, "farmer")
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.post("/auth/demo-admin")
async def login_demo_admin() -> Dict[str, Any]:
    store = get_store()
    uid = "admin-tomatoverse"
    user = store.get("users", uid)
    token = create_access_token(uid, "admin")
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.post("/auth/phone/request-otp")
async def request_phone_otp(payload: PhoneOtpRequest) -> Dict[str, Any]:
    return {
        "sent": True,
        "phone": payload.phone,
        "mode": "firebase" if settings.USE_FIREBASE else "local_emulator",
        "demo_otp_hint": None if settings.USE_FIREBASE else DEMO_OTP_CODE,
    }


@app.post("/auth/phone/verify-otp")
async def verify_phone_otp(payload: PhoneOtpVerify) -> Dict[str, Any]:
    if not settings.USE_FIREBASE and payload.otp != DEMO_OTP_CODE:
        raise HTTPException(status_code=400, detail="Invalid OTP (local emulator OTP is 123456)")

    store = get_store()
    clean_phone = payload.phone.replace(" ", "")
    existing = next((u for u in store.list("users") if u.get("phone") == clean_phone), None)
    if existing:
        uid = existing["uid"]
        user = existing
    else:
        uid = f"farmer_{hash_secret(clean_phone)[:10]}"
        user = store.set(
            "users",
            uid,
            {
                "uid": uid,
                "phone": clean_phone,
                "email": None,
                "name": "Farmer",
                "village": "Mysuru",
                "district": "Mysuru",
                "language": "en",
                "role": "farmer",
                "default_market_id": "mysuru_apmc",
                "moisture_sensor_type": "unconfigured",
                "moisture_prompt_answered": False,
                "onboarding_complete": False,
                "simulator_enabled": False,
                "created_at": utc_now_iso(),
            },
        )
    token = create_access_token(uid, user.get("role", "farmer"))
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.post("/auth/email")
async def auth_email(payload: EmailAuthRequest) -> Dict[str, Any]:
    store = get_store()
    email = payload.email.strip().lower()
    existing = next((u for u in store.list("users") if (u.get("email") or "").lower() == email), None)
    if payload.is_signup:
        if existing:
            raise HTTPException(status_code=409, detail="Email already registered")
        uid = f"farmer_{hash_secret(email)[:10]}"
        user = store.set(
            "users",
            uid,
            {
                "uid": uid,
                "phone": None,
                "email": email,
                "password_hash": hash_secret(payload.password),
                "name": payload.name or email.split("@")[0],
                "village": "Mysuru",
                "district": "Mysuru",
                "language": "en",
                "role": "farmer",
                "default_market_id": "mysuru_apmc",
                "moisture_sensor_type": "unconfigured",
                "moisture_prompt_answered": False,
                "onboarding_complete": False,
                "simulator_enabled": False,
                "created_at": utc_now_iso(),
            },
        )
    else:
        if not existing:
            raise HTTPException(status_code=401, detail="Account not found")
        if existing.get("password_hash") and existing["password_hash"] != hash_secret(payload.password):
            raise HTTPException(status_code=401, detail="Invalid password")
        uid = existing["uid"]
        user = existing
    token = create_access_token(uid, user.get("role", "farmer"))
    return {"access_token": token, "token_type": "bearer", "user": user}


@app.get("/me")
async def get_profile(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return user


@app.patch("/me/onboarding")
async def update_profile(
    payload: OnboardingUpdate,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    store = get_store()
    patch = {k: v.value if hasattr(v, "value") else v for k, v in payload.model_dump(exclude_none=True).items()}
    updated = store.update("users", user["uid"], patch)
    return updated or user


@app.post("/demo/load-sample")
async def load_sample_for_user(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    store = get_store()
    res = seed_demo_farmer_data(store=store, uid=user["uid"], force=True)
    return res


# ==================== INGESTION, SENSOR BRIDGE & DEVICES ====================


@app.post("/ingest/reading")
async def ingest_reading(
    payload: ReadingIngest,
    device: Dict[str, Any] = Depends(verify_device_token),
) -> Dict[str, Any]:
    store = get_store()
    uid = device.get("uid", "demo-farmer-mysuru")
    result = process_reading_ingest(payload, uid=uid, device=device, store=store)
    await event_bus.publish(uid, "reading", result["reading"])
    return {"success": True, **result}


@app.post("/readings/manual")
async def submit_manual_reading(
    payload: ManualReadingInput,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    store = get_store()
    crate = store.get("crates", payload.crate_id)
    if not crate or crate.get("uid") != user["uid"]:
        raise HTTPException(status_code=404, detail="Crate not found")
    ingest = ReadingIngest(
        device_id="manual-entry",
        crate_id=payload.crate_id,
        temperature_c=payload.temperature_c,
        humidity_pct=payload.humidity_pct,
        weight_kg=payload.weight_kg,
        moisture_pct=payload.moisture_pct,
        light_pct=payload.light_pct,
        source=SourceBadge.MANUAL,
    )
    res = process_reading_ingest(ingest, uid=user["uid"], store=store)
    await event_bus.publish(user["uid"], "reading", res["reading"])
    return {"success": True, **res}


@app.get("/sensor-bridge/status")
async def get_sensor_bridge_status(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    store = get_store()
    check_offline_devices(user["uid"], store=store)
    return {
        "feature_name": "Crate & Storage Sensor Bridge (Live ESP32)",
        "existing_bridge_url": settings.EXISTING_SENSOR_BRIDGE_URL,
        "bridge_connected": bridge_state.connected,
        "last_error": bridge_state.error,
        "last_payload": bridge_state.last_payload,
        "simulator_enabled": bool(user.get("simulator_enabled", False)),
    }


@app.post("/simulator/toggle")
async def toggle_simulator(
    enabled: bool = Query(...),
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    store = get_store()
    uid = user["uid"]
    store.update("users", uid, {"simulator_enabled": enabled})
    existing = _simulator_tasks.get(uid)
    if existing and not existing.done():
        existing.cancel()
    if enabled:
        _simulator_tasks[uid] = asyncio.create_task(_run_user_simulator(uid))
    return {"simulator_enabled": enabled, "source_label": SourceBadge.SIMULATED.value}


@app.get("/devices")
async def list_devices(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    store = get_store()
    devices = store.list("devices", {"uid": user["uid"]})
    # Never expose token hash
    for d in devices:
        d.pop("device_token_hash", None)
    return {"devices": devices}


@app.post("/devices")
async def register_device(
    payload: DeviceCreate,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    store = get_store()
    raw_token = f"tv_dev_{payload.device_id}_{hash_secret(user['uid'])[:8]}"
    doc = store.set(
        "devices",
        payload.device_id,
        {
            "device_id": payload.device_id,
            "uid": user["uid"],
            "device_token_hash": hash_secret(raw_token),
            "crate_id": payload.crate_id,
            "sensor_type": payload.sensor_type,
            "temp_offset": payload.temp_offset,
            "humidity_offset": payload.humidity_offset,
            "weight_tare": payload.weight_tare,
            "weight_scale": payload.weight_scale,
            "status": "registered",
            "last_seen": None,
        },
    )
    if payload.crate_id and store.get("crates", payload.crate_id):
        store.update("crates", payload.crate_id, {"device_id": payload.device_id})
    doc.pop("device_token_hash", None)
    return {"device": doc, "device_token_once": raw_token}


@app.patch("/devices/{device_id}/calibration")
async def update_device_calibration(
    device_id: str,
    payload: DeviceCalibrationUpdate,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    store = get_store()
    dev = store.get("devices", device_id)
    if not dev or dev.get("uid") != user["uid"]:
        raise HTTPException(status_code=404, detail="Device not found")
    patch = payload.model_dump(exclude_none=True)
    updated = store.update("devices", device_id, patch)
    if payload.crate_id and store.get("crates", payload.crate_id):
        store.update("crates", payload.crate_id, {"device_id": device_id})
    if updated:
        updated.pop("device_token_hash", None)
    return {"device": updated}


# ==================== CRATES, BATCHES, ALERTS ====================


@app.get("/crates")
async def list_crates(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    store = get_store()
    crates = store.list("crates", {"uid": user["uid"]})
    enriched = []
    for c in crates:
        ev = evaluate_crate_shelf_life(c, user=user, store=store)
        enriched.append({**c, "status_eval": ev})
    return {"crates": enriched}


@app.post("/crates")
async def create_crate(
    payload: CrateCreate,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    store = get_store()
    crate_id = store.new_id("CRATE").upper()
    curr_w = payload.current_weight_kg if payload.current_weight_kg is not None else payload.initial_weight_kg
    doc = store.set(
        "crates",
        crate_id,
        {
            "crate_id": crate_id,
            "uid": user["uid"],
            "batch_id": payload.batch_id,
            "label": payload.label,
            "variety": payload.variety,
            "ripeness_stage": payload.ripeness_stage.value,
            "harvest_date": payload.harvest_date,
            "initial_weight_kg": round(payload.initial_weight_kg, 2),
            "current_weight_kg": round(curr_w, 2),
            "weight_source": SourceBadge.MANUAL.value,
            "weight_loss_pct": round(max(0.0, ((payload.initial_weight_kg - curr_w) / payload.initial_weight_kg) * 100.0), 2),
            "device_id": payload.device_id,
            "farmer_damage_pct": payload.farmer_damage_pct,
            "storage_type": payload.storage_type,
            "qr_payload": f"TOMATOVERSE:{crate_id}",
            "status": "active",
            "notes": payload.notes,
            "created_at": utc_now_iso(),
        },
    )
    if payload.device_id and store.get("devices", payload.device_id):
        store.update("devices", payload.device_id, {"crate_id": crate_id})
    await event_bus.publish(user["uid"], "crate_created", doc)
    return {"crate": doc, "status_eval": evaluate_crate_shelf_life(doc, user=user, store=store)}


@app.patch("/crates/{crate_id}")
async def update_crate(
    crate_id: str,
    payload: CrateUpdate,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    store = get_store()
    crate = store.get("crates", crate_id)
    if not crate or crate.get("uid") != user["uid"]:
        raise HTTPException(status_code=404, detail="Crate not found")
    patch = {k: v.value if hasattr(v, "value") else v for k, v in payload.model_dump(exclude_none=True).items()}
    if "current_weight_kg" in patch:
        init_w = float(crate.get("initial_weight_kg") or patch["current_weight_kg"])
        patch["weight_loss_pct"] = round(max(0.0, ((init_w - float(patch["current_weight_kg"])) / init_w) * 100.0), 2)
        patch["weight_source"] = SourceBadge.MANUAL.value
    updated = store.update("crates", crate_id, patch)
    return {"crate": updated, "status_eval": evaluate_crate_shelf_life(updated, user=user, store=store)}


@app.delete("/crates/{crate_id}")
async def delete_crate(crate_id: str, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    store = get_store()
    crate = store.get("crates", crate_id)
    if not crate or crate.get("uid") != user["uid"]:
        raise HTTPException(status_code=404, detail="Crate not found")
    store.delete("crates", crate_id)
    return {"deleted": True, "crate_id": crate_id}


@app.get("/crates/{crate_id}/status")
async def get_crate_status(crate_id: str, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    store = get_store()
    crate = store.get("crates", crate_id)
    if not crate or crate.get("uid") != user["uid"]:
        raise HTTPException(status_code=404, detail="Crate not found")
    ev = evaluate_crate_shelf_life(crate, user=user, store=store)
    mkt = rank_markets_for_load(
        weight_kg=ev["weight_kg"],
        grade=ev["estimated_grade"],
        risk=ev["risk"],
        transport_rate_per_km=user.get("transport_rate_override_inr_km"),
        store=store,
    )
    return {"crate": crate, "evaluation": ev, "best_market": mkt["best_market"]}


@app.get("/crates/{crate_id}/readings")
async def get_crate_readings(
    crate_id: str,
    limit: int = Query(30, ge=1, le=200),
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    store = get_store()
    crate = store.get("crates", crate_id)
    if not crate or crate.get("uid") != user["uid"]:
        raise HTTPException(status_code=404, detail="Crate not found")
    readings = store.list("readings", {"uid": user["uid"], "crate_id": crate_id})
    if not readings and crate.get("device_id"):
        readings = store.list("readings", {"uid": user["uid"], "device_id": crate["device_id"]})
    readings.sort(key=lambda r: r.get("recorded_at", ""))
    return {"crate_id": crate_id, "readings": readings[-limit:]}


@app.get("/alerts")
async def list_alerts(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    store = get_store()
    alerts = store.list("alerts", {"uid": user["uid"]})
    alerts.sort(key=lambda a: a.get("created_at", ""), reverse=True)
    return {"alerts": alerts}


@app.post("/alerts/{alert_id}/ack")
async def acknowledge_alert(alert_id: str, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    store = get_store()
    al = store.get("alerts", alert_id)
    if not al or al.get("uid") != user["uid"]:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"alert": store.update("alerts", alert_id, {"acknowledged": True})}


# ==================== SELL-FIRST BOARD, MARKETS, SPLIT-SALE, RESCUE, ADVISOR ====================


@app.get("/recommendations/sell-first")
async def get_sell_first_board(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    store = get_store()
    crates = store.list("crates", {"uid": user["uid"], "status": "active"})
    ranked = []
    for c in crates:
        ev = evaluate_crate_shelf_life(c, user=user, store=store)
        mkt = rank_markets_for_load(
            weight_kg=ev["weight_kg"],
            grade=ev["estimated_grade"],
            risk=ev["risk"],
            transport_rate_per_km=user.get("transport_rate_override_inr_km"),
            store=store,
        )
        best = mkt["best_market"]

        rec_id = store.new_id("rec")
        store.set(
            "recommendations",
            rec_id,
            {
                "rec_id": rec_id,
                "uid": user["uid"],
                "crate_id": c["crate_id"],
                "category": ev["category"],
                "shelf_life_min_days": ev["shelf_life_min_days"],
                "shelf_life_max_days": ev["shelf_life_max_days"],
                "risk": ev["risk"],
                "confidence": ev["confidence"],
                "best_market_id": best["market_id"] if best else None,
                "expected_net_inr": best["net_return_total_inr"] if best else 0.0,
                "factors": ev["factors"],
                "created_at": utc_now_iso(),
            },
        )
        ranked.append(
            {
                **ev,
                "rec_id": rec_id,
                "variety": c.get("variety"),
                "ripeness_stage": c.get("ripeness_stage"),
                "harvest_date": c.get("harvest_date"),
                "device_id": c.get("device_id"),
                "farmer_damage_pct": c.get("farmer_damage_pct", 0.0),
                "qr_payload": c.get("qr_payload"),
                "best_market": best,
                "rescue_recommended": ev["risk"] == "High" or ev["shelf_life_max_days"] <= 2.0,
            }
        )

    cat_order = {"SELL_FIRST": 0, "SELL_SOON": 1, "HOLD": 2}
    ranked.sort(key=lambda r: (cat_order.get(r["category"], 3), r["shelf_life_min_days"]))
    return {"board": ranked, "total_crates": len(ranked), "total_kg": round(sum(r["weight_kg"] for r in ranked), 2)}


@app.get("/markets")
async def list_markets(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    store = get_store()
    markets = SampleMarketAdapter().get_markets_with_prices(store)
    return {"markets": markets, "source": SourceBadge.SAMPLE.value, "agmarknet_adapter": "stub_not_implemented"}


@app.post("/markets/net-return")
async def calculate_net_return(
    payload: NetReturnRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    store = get_store()
    weight_kg = payload.weight_kg
    grade = payload.grade
    risk = payload.risk.value

    if payload.crate_id:
        crate = store.get("crates", payload.crate_id)
        if not crate or crate.get("uid") != user["uid"]:
            raise HTTPException(status_code=404, detail="Crate not found")
        ev = evaluate_crate_shelf_life(crate, user=user, store=store)
        weight_kg = ev["weight_kg"]
        grade = ev["estimated_grade"]
        risk = ev["risk"]

    return rank_markets_for_load(
        weight_kg=weight_kg,
        grade=grade,
        risk=risk,
        transport_rate_per_km=payload.transport_rate_per_km or user.get("transport_rate_override_inr_km"),
        flat_transport_override_inr=payload.flat_transport_override_inr,
        shared_crates_in_trip=payload.shared_crates_in_trip,
        store=store,
    )


@app.get("/plan/split-sale")
async def get_split_sale_plan(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return optimize_split_sale_plan(user["uid"], user=user, store=get_store())


@app.get("/rescue/{crate_id}")
async def get_rescue_mode(crate_id: str, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    res = generate_rescue_options(crate_id, user["uid"], user=user, store=get_store())
    if "error" in res:
        raise HTTPException(status_code=404, detail=res["error"])
    return res


@app.get("/advisor/{crate_id}")
async def get_advisor(crate_id: str, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    res = get_storage_actions_for_crate(crate_id, user["uid"], store=get_store())
    if "error" in res:
        raise HTTPException(status_code=404, detail=res["error"])
    return res


@app.post("/advisor/actions/{action_id}/done")
async def advisor_mark_done(action_id: str, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    updated = mark_action_done(action_id, user["uid"], store=get_store())
    if not updated:
        raise HTTPException(status_code=404, detail="Action not found")
    return {"action": updated}


@app.post("/advisor/actions/{action_id}/verify")
async def advisor_verify(action_id: str, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    updated = verify_action_effectiveness(action_id, user["uid"], store=get_store())
    if not updated:
        raise HTTPException(status_code=404, detail="Action not found")
    return {"action": updated}


# ==================== INVENTORY, LOSSES, OUTCOMES, ANALYTICS, ASSISTANT ====================


@app.get("/batches")
async def list_batches(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    store = get_store()
    return {
        "batches": store.list("batches", {"uid": user["uid"]}),
        "sales": store.list("sales", {"uid": user["uid"]}),
        "losses": store.list("losses", {"uid": user["uid"]}),
    }


@app.post("/batches")
async def create_batch(payload: BatchCreate, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    store = get_store()
    bid = store.new_id("BATCH").upper()
    doc = store.set(
        "batches",
        bid,
        {
            "batch_id": bid,
            "uid": user["uid"],
            "name": payload.name,
            "harvest_date": payload.harvest_date,
            "variety": payload.variety,
            "total_crates": payload.total_crates,
            "initial_kg": payload.initial_kg,
            "sold_kg": 0.0,
            "remaining_kg": payload.initial_kg,
            "spoiled_kg": 0.0,
            "revenue_inr": 0.0,
            "estimated_loss_inr": 0.0,
            "created_at": utc_now_iso(),
        },
    )
    return {"batch": doc}


@app.post("/sales")
async def create_sale(payload: SaleCreate, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    try:
        sale = record_sale(payload, user["uid"], store=get_store())
        return {"sale": sale}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/losses")
async def create_loss(payload: LossCreate, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    try:
        loss = record_loss(payload, user["uid"], store=get_store())
        return {"loss": loss}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/outcomes")
async def create_outcome(
    payload: OutcomeRecordRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        doc = record_outcome(payload, user["uid"], store=get_store())
        return {"outcome": doc}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/analytics/summary")
async def analytics_summary(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return compute_analytics_and_learning(user["uid"], store=get_store())


@app.post("/assistant/ask")
async def ask_assistant(
    payload: AssistantAskRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    return answer_farmer_question(
        question=payload.question,
        uid=user["uid"],
        language=payload.language,
        crate_id=payload.crate_id,
        user=user,
        store=get_store(),
    )


@app.get("/export/csv")
async def export_csv(user: Dict[str, Any] = Depends(get_current_user)) -> Response:
    csv_text = export_farmer_csv(user["uid"], store=get_store())
    return Response(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="tomatoverse_{user["uid"]}.csv"'},
    )


@app.get("/events/stream")
async def sse_events(token: Optional[str] = Query(default=None)):
    if not token:
        raise HTTPException(status_code=401, detail="Missing token query param for SSE")
    from app.core.auth import decode_token

    claims = decode_token(token)
    uid = claims.get("sub")
    if not uid:
        raise HTTPException(status_code=401, detail="Invalid token")
    return StreamingResponse(event_bus.stream(uid), media_type="text/event-stream")


# ==================== ADMIN ENDPOINTS ====================


@app.get("/admin/stats")
async def admin_stats(_: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    store = get_store()
    users = store.list("users")
    crates = store.list("crates")
    sales = store.list("sales")
    losses = store.list("losses")
    outcomes = store.list("outcomes")
    return {
        "total_farmers": sum(1 for u in users if u.get("role") == "farmer"),
        "total_crates": len(crates),
        "total_sold_kg": round(sum(float(s.get("sold_kg", 0)) for s in sales), 2),
        "total_spoiled_kg": round(sum(float(l.get("spoiled_kg", 0)) for l in losses), 2),
        "total_outcomes": len(outcomes),
        "anonymised_districts": list({u.get("district", "Mysuru") for u in users}),
    }


@app.put("/admin/markets/{market_id}")
async def admin_update_market(
    market_id: str,
    patch: Dict[str, Any],
    _: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    store = get_store()
    updated = store.update("markets", market_id, patch)
    if not updated:
        raise HTTPException(status_code=404, detail="Market not found")
    return {"market": updated}


@app.get("/admin/rules")
async def admin_get_rules(_: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    return {"rules": get_store().get("rules_config", "active")}


@app.put("/admin/rules")
async def admin_update_rules(
    patch: Dict[str, Any],
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    store = get_store()
    patch["updated_by"] = admin["uid"]
    patch["updated_at"] = utc_now_iso()
    updated = store.update("rules_config", "active", patch)
    return {"rules": updated}


@app.post("/admin/rules/propose-calibration")
async def admin_propose_calibration(admin: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    return propose_rule_calibration(admin["uid"], store=get_store())


@app.post("/admin/rules/approve/{proposal_id}")
async def admin_approve_calibration(
    proposal_id: str,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    store = get_store()
    rules = store.get("rules_config", "active") or {}
    pending = rules.get("pending_adjustments", [])
    target = next((p for p in pending if p.get("proposal_id") == proposal_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Calibration proposal not found")

    stage = target["ripeness_stage"]
    stages = rules.get("ripeness_stages", {})
    if stage in stages:
        stages[stage]["calibrated_multiplier"] = target["suggested_multiplier"]
    remaining = [p for p in pending if p.get("proposal_id") != proposal_id]
    updated = store.update(
        "rules_config",
        "active",
        {
            "ripeness_stages": stages,
            "pending_adjustments": remaining,
            "updated_by": admin["uid"],
            "updated_at": utc_now_iso(),
        },
    )
    return {"approved": target, "rules": updated}
