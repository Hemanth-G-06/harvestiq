from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.core.auth import (
    DEMO_OTP_CODE,
    create_access_token,
    decode_token,
    get_current_user,
    hash_secret,
    sanitize_user_row,
    verify_device_token,
)
from app.core.config import settings
from app.core.logging_config import register_exception_handlers
from app.db.database import get_db, utc_now_iso
from app.modules.dashboard.router import router as dashboard_router
from app.modules.fresh_guard.router import router as fresh_guard_router
from app.modules.harvest_optimizer.router import router as harvest_optimizer_router
from app.modules.harvest_vision.router import router as harvest_vision_router
from app.modules.mandi_connect.router import router as mandi_connect_router
from app.modules.settings_admin.router import router as settings_router
from app.modules.settings_admin.test_mode import start_simulated_feed_if_enabled, stop_simulated_feed
from app.modules.smart_logistics.router import router as smart_logistics_router
from app.schemas.models import EmailAuthRequest, PhoneOtpRequest, PhoneOtpVerify, ProfileUpdate, ReadingIngest
from app.services.events import event_bus
from app.services.sensor_bridge import bridge_state, sensor_bridge_loop
from app.services.sensor_ingestion import ingest_sensor_reading


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_db()
    stop_event = asyncio.Event()
    bridge_task = None
    if settings.ENABLE_SENSOR_BRIDGE_POLL:
        bridge_task = asyncio.create_task(sensor_bridge_loop(stop_event))
    start_simulated_feed_if_enabled()
    try:
        yield
    finally:
        stop_event.set()
        if bridge_task:
            bridge_task.cancel()
        stop_simulated_feed()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="TOMATOVERSE – Smart Tomato Post-Harvest Intelligence Platform (5 Modules)",
    lifespan=lifespan,
    openapi_tags=[
        {"name": "Auth", "description": "Authentication, roles (farmer, buyer, admin), and profile"},
        {"name": "Dashboard", "description": "Unified summary across all 5 modules & grounded Voice Assistant"},
        {"name": "HarvestVision", "description": "Batch registration, OpenCV/Pillow HSV quality check, QR code & scan"},
        {"name": "FreshGuard", "description": "Read-only ESP32 storage monitoring, alerts, and explainable freshness risk"},
        {"name": "MandiConnect", "description": "Mandi prices, adapter providers, buyer offers, and net-return math"},
        {"name": "HarvestOptimizer", "description": "Rule-based sell-first ranking, split-sale, and auditable calculations"},
        {"name": "SmartLogistics", "description": "Transport options, shared-delivery matching, status flow, and atomic sales"},
        {"name": "Settings", "description": "Sensor preferences, editable rules config, and Admin Test Mode"},
        {"name": "SensorIngestion", "description": "Preserved ESP32 hardware ingestion endpoint"},
    ],
)

register_exception_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Dashboard"])
async def health() -> Dict[str, Any]:
    return {
        "success": True,
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "healthy",
        "existing_sensor_bridge": {
            "url": settings.EXISTING_SENSOR_BRIDGE_URL,
            "connected": bridge_state.connected,
            "last_error": bridge_state.error,
        },
        "timestamp": utc_now_iso(),
    }


# ==================== AUTHENTICATION ====================

@app.post("/auth/phone/request-otp", tags=["Auth"])
async def request_phone_otp(payload: PhoneOtpRequest) -> Dict[str, Any]:
    return {
        "success": True,
        "sent": True,
        "phone": payload.phone,
        "mode": "firebase" if settings.USE_FIREBASE else "local_emulator",
        "demo_otp_hint": None if settings.USE_FIREBASE else DEMO_OTP_CODE,
    }


@app.post("/auth/phone/verify-otp", tags=["Auth"])
async def verify_phone_otp(payload: PhoneOtpVerify) -> Dict[str, Any]:
    if not settings.USE_FIREBASE and payload.otp != DEMO_OTP_CODE:
        raise HTTPException(status_code=400, detail="Invalid OTP (local demo OTP is 123456)")

    db = get_db()
    clean_phone = payload.phone.replace(" ", "")
    existing = db.query_one("SELECT * FROM users WHERE phone = ?", (clean_phone,))
    if existing:
        user = existing
    else:
        uid = f"{payload.role.value}_{hash_secret(clean_phone)[:10]}"
        now = utc_now_iso()
        db.execute(
            """
            INSERT INTO users (
                uid, phone, name, village, district, language, role, default_market_id,
                moisture_sensor_type, moisture_prompt_answered, onboarding_complete, is_sample, created_at
            ) VALUES (?, ?, ?, ?, ?, 'en', ?, 'mysuru_apmc', 'unconfigured', 0, 0, 0, ?)
            """,
            (uid, clean_phone, payload.role.value.capitalize(), "Mysuru", "Mysuru", payload.role.value, now),
        )
        user = db.query_one("SELECT * FROM users WHERE uid = ?", (uid,))

    clean = sanitize_user_row(user)
    token = create_access_token(clean["uid"], clean["role"])
    return {"success": True, "access_token": token, "token_type": "bearer", "user": clean}


@app.post("/auth/email", tags=["Auth"])
async def auth_email(payload: EmailAuthRequest) -> Dict[str, Any]:
    db = get_db()
    email = payload.email.strip().lower()
    existing = db.query_one("SELECT * FROM users WHERE LOWER(email) = ?", (email,))
    if payload.is_signup:
        if existing:
            raise HTTPException(status_code=409, detail="Email already registered")
        if payload.role.value == "admin":
            raise HTTPException(status_code=403, detail="Admin accounts cannot be self-registered")
        uid = f"{payload.role.value}_{hash_secret(email)[:10]}"
        now = utc_now_iso()
        db.execute(
            """
            INSERT INTO users (
                uid, email, password_hash, name, village, district, language, role, default_market_id,
                moisture_sensor_type, moisture_prompt_answered, onboarding_complete, is_sample, created_at
            ) VALUES (?, ?, ?, ?, 'Mysuru', 'Mysuru', 'en', ?, 'mysuru_apmc', 'unconfigured', 0, 0, 0, ?)
            """,
            (uid, email, hash_secret(payload.password), payload.name or email.split("@")[0], payload.role.value, now),
        )
        user = db.query_one("SELECT * FROM users WHERE uid = ?", (uid,))
    else:
        if not existing:
            raise HTTPException(status_code=401, detail="Account not found")
        if existing.get("password_hash") and existing["password_hash"] != hash_secret(payload.password):
            raise HTTPException(status_code=401, detail="Invalid password")
        user = existing

    clean = sanitize_user_row(user)
    token = create_access_token(clean["uid"], clean["role"])
    return {"success": True, "access_token": token, "token_type": "bearer", "user": clean}


@app.get("/me", tags=["Auth"])
async def get_me(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return user


@app.patch("/me/onboarding", tags=["Auth"])
async def update_me_onboarding(
    payload: ProfileUpdate,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    db = get_db()
    patch = {k: v.value if hasattr(v, "value") else v for k, v in payload.model_dump(exclude_none=True).items()}
    if "moisture_prompt_answered" in patch:
        patch["moisture_prompt_answered"] = 1 if patch["moisture_prompt_answered"] else 0
    if "onboarding_complete" in patch:
        patch["onboarding_complete"] = 1 if patch["onboarding_complete"] else 0
    if patch:
        patch["updated_at"] = utc_now_iso()
        cols = ", ".join(f"{k} = ?" for k in patch.keys())
        db.execute(f"UPDATE users SET {cols} WHERE uid = ?", tuple(list(patch.values()) + [user["uid"]]))
    updated = db.query_one("SELECT * FROM users WHERE uid = ?", (user["uid"],))
    return sanitize_user_row(updated)


# ==================== PRESERVED SENSOR INGESTION & SSE ====================

@app.post("/ingest/reading", tags=["SensorIngestion"])
async def ingest_reading(
    payload: ReadingIngest,
    device: Dict[str, Any] = Depends(verify_device_token),
) -> Dict[str, Any]:
    uid = device.get("uid", "demo-farmer-mysuru")
    res = ingest_sensor_reading(payload, uid=uid, device=device)
    await event_bus.publish(uid, "reading", res["reading"])
    return {"success": True, **res}


@app.get("/sensor-bridge/status", tags=["SensorIngestion"])
async def sensor_bridge_status(_: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        "success": True,
        "feature_name": "Crate & Storage Sensor Bridge (Live ESP32)",
        "existing_bridge_url": settings.EXISTING_SENSOR_BRIDGE_URL,
        "bridge_connected": bridge_state.connected,
        "last_error": bridge_state.error,
        "last_payload": bridge_state.last_payload,
    }


@app.get("/events/stream", tags=["Dashboard"])
async def sse_events(token: Optional[str] = Query(default=None)):
    if not token:
        raise HTTPException(status_code=401, detail="Missing token query param for SSE")
    claims = decode_token(token)
    uid = claims.get("sub")
    if not uid:
        raise HTTPException(status_code=401, detail="Invalid token")
    return StreamingResponse(event_bus.stream(uid), media_type="text/event-stream")


# ==================== FIVE CORE MODULES + DASHBOARD + SETTINGS ====================

app.include_router(harvest_vision_router)
app.include_router(fresh_guard_router)
app.include_router(mandi_connect_router)
app.include_router(harvest_optimizer_router)
app.include_router(smart_logistics_router)
app.include_router(dashboard_router)
app.include_router(settings_router)
