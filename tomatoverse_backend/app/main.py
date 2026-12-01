from __future__ import annotations

import asyncio
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.core.auth import (
    INDIAN_STATES,
    LOCKOUT_MINUTES,
    MAX_FAILED_ATTEMPTS,
    bump_rate_limit,
    check_and_record_rate_limit,
    clear_rate_limit,
    clear_session_cookie,
    create_session_token,
    decode_token,
    get_current_user,
    hash_password,
    hash_secret,
    normalize_mobile,
    require_roles,
    revoke_session_token,
    sanitize_user_row,
    set_session_cookie,
    validate_password_strength,
    verify_device_token,
    verify_password,
)
from app.core.config import settings
from app.core.logging_config import register_exception_handlers
from app.db.database import get_db, new_id, utc_now_iso
from app.modules.dashboard.router import router as dashboard_router
from app.modules.fresh_guard.router import router as fresh_guard_router
from app.modules.harvest_optimizer.router import router as harvest_optimizer_router
from app.modules.harvest_vision.router import router as harvest_vision_router
from app.modules.mandi_connect.router import router as mandi_connect_router
from app.modules.settings_admin.router import router as settings_router
from app.modules.settings_admin.test_mode import start_simulated_feed_if_enabled, stop_simulated_feed
from app.modules.smart_logistics.router import router as smart_logistics_router
from app.schemas.models import (
    ForgotPasswordRequest,
    ForgotPasswordReset,
    ForgotPasswordVerify,
    LegacyMobileSetupRequest,
    MobileLoginRequest,
    MobileRegisterRequest,
    ProfileUpdate,
    ReadingIngest,
)
from app.services.events import event_bus
from app.services.sensor_bridge import bridge_state, sensor_bridge_loop
from app.services.sensor_ingestion import ingest_sensor_reading
from app.services.sms_provider import get_sms_provider

OTP_EXPIRY_MINUTES = 10
OTP_RESEND_COOLDOWN_SECONDS = 45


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
    description="HARVESTIQ – Smart Tomato Post-Harvest Intelligence Platform (Farmer & Buyer Role Portals)",
    lifespan=lifespan,
    openapi_tags=[
        {"name": "Auth", "description": "Mandatory 10-digit mobile authentication, sessions, OTP reset, and roles"},
        {"name": "Dashboard", "description": "Farmer 5-module summary, notifications & multilingual Voice Assistant"},
        {"name": "HarvestVision", "description": "Farmer batch registration, OpenCV/Pillow HSV quality check, QR code & scan"},
        {"name": "FreshGuard", "description": "Farmer read-only ESP32 storage monitoring, alerts & freshness risk"},
        {"name": "MandiConnect", "description": "Farmer & Buyer mandi prices, published batches, offers & net return"},
        {"name": "HarvestOptimizer", "description": "Farmer sell-first ranking, split-sale & auditable calculations"},
        {"name": "SmartLogistics", "description": "Farmer transport options, shared deliveries, status flow & atomic sales"},
        {"name": "Settings", "description": "Profile, password/mobile update, moisture preferences & rules"},
        {"name": "SensorIngestion", "description": "Preserved ESP32 hardware ingestion endpoint (X-Device-Token)"},
    ],
)

register_exception_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Dashboard"])
async def health() -> Dict[str, Any]:
    return {
        "success": True,
        "service": settings.APP_NAME,
        "brand": settings.DISPLAY_BRAND,
        "version": settings.APP_VERSION,
        "status": "healthy",
        "timestamp": utc_now_iso(),
    }


# ==================== AUTHENTICATION (MANDATORY MOBILE + PASSWORD + OTP) ====================

@app.get("/auth/states", tags=["Auth"])
async def get_indian_states() -> Dict[str, Any]:
    return {"success": True, "states": INDIAN_STATES}


@app.post("/auth/register", tags=["Auth"])
async def register_mobile_account(
    payload: MobileRegisterRequest,
    request: Request,
    response: Response,
) -> Dict[str, Any]:
    client_ip = request.client.host if request.client else "unknown"
    ip_key = f"reg_ip:{client_ip}"
    check_and_record_rate_limit(ip_key)

    try:
        mobile = normalize_mobile(payload.mobile_number)
    except ValueError as exc:
        bump_rate_limit(ip_key)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")

    try:
        validate_password_strength(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.state.strip() not in INDIAN_STATES:
        raise HTTPException(status_code=400, detail="Please select a valid Indian state")

    db = get_db()
    existing = db.query_one("SELECT uid FROM users WHERE mobile_number = ?", (mobile,))
    if existing:
        bump_rate_limit(ip_key)
        raise HTTPException(status_code=409, detail="This mobile number is already registered")

    uid = f"{payload.role.value}_{hash_secret(mobile)[:10]}"
    now = utc_now_iso()
    lang = payload.preferred_language if payload.preferred_language in ("en", "kn", "hi", "te", "ta", "ml", "mr", "ur") else "en"

    db.execute(
        """
        INSERT INTO users (
            uid, phone, mobile_number, password_hash, name, village, district, state,
            language, preferred_language, role, default_market_id, moisture_sensor_type,
            moisture_prompt_answered, onboarding_complete, needs_mobile_setup, is_sample, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'mysuru_apmc', ?, ?, 1, 0, 0, ?, ?)
        """,
        (
            uid,
            f"+91{mobile}",
            mobile,
            hash_password(payload.password),
            payload.full_name.strip(),
            payload.district.strip(),
            payload.district.strip(),
            payload.state.strip(),
            lang,
            lang,
            payload.role.value,
            "none" if payload.role.value == "buyer" else "unconfigured",
            1 if payload.role.value == "buyer" else 0,
            now,
            now,
        ),
    )

    user = db.query_one("SELECT * FROM users WHERE uid = ?", (uid,))
    sess = create_session_token(uid, payload.role.value, db=db)
    set_session_cookie(response, sess["token"])
    clear_rate_limit(ip_key, db=db)

    return {
        "success": True,
        "access_token": sess["token"],
        "token_type": "bearer",
        "expires_at": sess["expires_at"],
        "user": sanitize_user_row(user),
    }


@app.post("/auth/login", tags=["Auth"])
async def login_mobile_password(
    payload: MobileLoginRequest,
    request: Request,
    response: Response,
) -> Dict[str, Any]:
    client_ip = request.client.host if request.client else "unknown"
    ip_key = f"login_ip:{client_ip}"
    check_and_record_rate_limit(ip_key)

    try:
        mobile = normalize_mobile(payload.mobile_number)
    except ValueError as exc:
        bump_rate_limit(ip_key)
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    mob_key = f"login_mob:{mobile}"
    check_and_record_rate_limit(mob_key)

    db = get_db()
    user = db.query_one("SELECT * FROM users WHERE mobile_number = ?", (mobile,))

    # Check user-level lockout
    if user and user.get("locked_until"):
        try:
            lock_dt = datetime.fromisoformat(user["locked_until"].replace("Z", "+00:00"))
            if lock_dt > datetime.now(timezone.utc):
                raise HTTPException(
                    status_code=429,
                    detail="Account temporarily locked due to repeated failed attempts. Try again later or reset password.",
                )
        except HTTPException:
            raise
        except Exception:
            pass

    # Verify password first without leaking whether mobile exists
    if not user or not verify_password(payload.password, user.get("password_hash")):
        bump_rate_limit(ip_key, db=db)
        bump_rate_limit(mob_key, max_attempts=MAX_FAILED_ATTEMPTS, db=db)
        if user:
            fails = int(user.get("failed_login_count") or 0) + 1
            locked_until = (
                (datetime.now(timezone.utc) + timedelta(minutes=LOCKOUT_MINUTES)).isoformat()
                if fails >= MAX_FAILED_ATTEMPTS
                else None
            )
            db.execute(
                "UPDATE users SET failed_login_count = ?, locked_until = ? WHERE uid = ?",
                (fails, locked_until, user["uid"]),
            )
        raise HTTPException(status_code=401, detail="Invalid mobile number or password")

    # Enforce strict 1-role-per-mobile check (admin accesses via farmer card)
    registered_role = user.get("role", "farmer")
    if registered_role != payload.role.value and not (registered_role == "admin" and payload.role.value == "farmer"):
        role_label = "Buyer" if registered_role == "buyer" else "Farmer" if registered_role == "farmer" else "Admin"
        raise HTTPException(
            status_code=403,
            detail=f"This number is registered as a {role_label}",
        )

    # Upgrade legacy SHA-256 hash to bcrypt seamlessly on login
    now = utc_now_iso()
    pw_hash = user.get("password_hash") or ""
    if not pw_hash.startswith("$2"):
        db.execute(
            "UPDATE users SET password_hash = ?, failed_login_count = 0, locked_until = NULL, updated_at = ? WHERE uid = ?",
            (hash_password(payload.password), now, user["uid"]),
        )
    else:
        db.execute(
            "UPDATE users SET failed_login_count = 0, locked_until = NULL, updated_at = ? WHERE uid = ?",
            (now, user["uid"]),
        )

    clear_rate_limit(ip_key, db=db)
    clear_rate_limit(mob_key, db=db)

    sess = create_session_token(user["uid"], registered_role, db=db)
    set_session_cookie(response, sess["token"])
    fresh_user = db.query_one("SELECT * FROM users WHERE uid = ?", (user["uid"],))

    return {
        "success": True,
        "access_token": sess["token"],
        "token_type": "bearer",
        "expires_at": sess["expires_at"],
        "user": sanitize_user_row(fresh_user),
    }


@app.post("/auth/logout", tags=["Auth"])
async def logout(
    request: Request,
    response: Response,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    elif request.cookies.get(settings.SESSION_COOKIE_NAME):
        token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if token:
        revoke_session_token(token)
    clear_session_cookie(response)
    return {"success": True, "message": "Logged out"}


@app.post("/auth/forgot-password/request", tags=["Auth"])
async def forgot_password_request(payload: ForgotPasswordRequest) -> Dict[str, Any]:
    try:
        mobile = normalize_mobile(payload.mobile_number)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db = get_db()
    # Resend cooldown check
    last_otp = db.query_one(
        "SELECT * FROM password_reset_otps WHERE mobile_number = ? ORDER BY created_at DESC LIMIT 1",
        (mobile,),
    )
    if last_otp and last_otp.get("last_sent_at"):
        try:
            last_dt = datetime.fromisoformat(last_otp["last_sent_at"].replace("Z", "+00:00"))
            elapsed = (datetime.now(timezone.utc) - last_dt).total_seconds()
            if elapsed < OTP_RESEND_COOLDOWN_SECONDS:
                wait_s = int(OTP_RESEND_COOLDOWN_SECONDS - elapsed) + 1
                raise HTTPException(status_code=429, detail=f"Please wait {wait_s}s before requesting another OTP.")
        except HTTPException:
            raise
        except Exception:
            pass

    user = db.query_one("SELECT uid FROM users WHERE mobile_number = ?", (mobile,))
    otp = f"{secrets.randbelow(1000000):06d}"
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=OTP_EXPIRY_MINUTES)

    # Always store OTP record if user exists; if user does not exist, still respond generically
    sms_res: Dict[str, Any] = {
        "delivered": False,
        "mode": "dev_test_mode" if not get_sms_provider().is_configured() else "live_sms",
        "banner": None if get_sms_provider().is_configured() else "DEV MODE: SMS not configured",
        "dev_otp": None,
    }
    if user:
        db.execute(
            """
            INSERT INTO password_reset_otps (
                otp_id, mobile_number, otp_hash, expires_at, attempts, max_attempts, used, last_sent_at, created_at
            ) VALUES (?, ?, ?, ?, 0, 5, 0, ?, ?)
            """,
            (
                new_id("otp"),
                mobile,
                hash_secret(f"{otp}:{mobile}:{settings.JWT_SECRET}"),
                expires.isoformat(),
                now.isoformat(),
                now.isoformat(),
            ),
        )
        sms_res = get_sms_provider().send_otp(mobile, otp)

    return {
        "success": True,
        "message": "If this mobile number is registered, a password reset OTP has been generated.",
        "expires_in_minutes": OTP_EXPIRY_MINUTES,
        "cooldown_seconds": OTP_RESEND_COOLDOWN_SECONDS,
        **sms_res,
    }


def _verify_reset_otp_record(db: Any, mobile: str, otp: str) -> Dict[str, Any]:
    otp_row = db.query_one(
        "SELECT * FROM password_reset_otps WHERE mobile_number = ? AND used = 0 ORDER BY created_at DESC LIMIT 1",
        (mobile,),
    )
    if not otp_row:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")
    if int(otp_row["attempts"]) >= int(otp_row["max_attempts"]):
        raise HTTPException(status_code=429, detail="Maximum OTP attempts exceeded. Request a new OTP.")
    exp_dt = datetime.fromisoformat(otp_row["expires_at"].replace("Z", "+00:00"))
    if exp_dt <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="OTP has expired. Request a new OTP.")
    expected_hash = hash_secret(f"{otp}:{mobile}:{settings.JWT_SECRET}")
    if otp_row["otp_hash"] != expected_hash:
        db.execute("UPDATE password_reset_otps SET attempts = attempts + 1 WHERE otp_id = ?", (otp_row["otp_id"],))
        raise HTTPException(status_code=400, detail="Invalid OTP code")
    return otp_row


@app.post("/auth/forgot-password/verify", tags=["Auth"])
async def forgot_password_verify(payload: ForgotPasswordVerify) -> Dict[str, Any]:
    try:
        mobile = normalize_mobile(payload.mobile_number)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db = get_db()
    _verify_reset_otp_record(db, mobile, payload.otp.strip())
    return {"success": True, "verified": True}


@app.post("/auth/forgot-password/reset", tags=["Auth"])
async def forgot_password_reset(payload: ForgotPasswordReset) -> Dict[str, Any]:
    try:
        mobile = normalize_mobile(payload.mobile_number)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    try:
        validate_password_strength(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db = get_db()
    otp_row = _verify_reset_otp_record(db, mobile, payload.otp.strip())
    user = db.query_one("SELECT uid FROM users WHERE mobile_number = ?", (mobile,))
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")

    now = utc_now_iso()
    with db.transaction() as conn:
        conn.execute("UPDATE password_reset_otps SET used = 1 WHERE otp_id = ?", (otp_row["otp_id"],))
        conn.execute(
            """
            UPDATE users
            SET password_hash = ?, failed_login_count = 0, locked_until = NULL,
                needs_mobile_setup = 0, updated_at = ?
            WHERE uid = ?
            """,
            (hash_password(payload.new_password), now, user["uid"]),
        )
        conn.execute("UPDATE sessions SET revoked = 1 WHERE uid = ?", (user["uid"],))

    clear_rate_limit(f"login_mob:{mobile}", db=db)
    return {"success": True, "message": "Password reset successfully. Please log in with your new password."}


@app.post("/auth/complete-legacy-setup", tags=["Auth"])
async def complete_legacy_setup(
    payload: LegacyMobileSetupRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        mobile = normalize_mobile(payload.mobile_number)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    try:
        validate_password_strength(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db = get_db()
    if db.query_one("SELECT uid FROM users WHERE mobile_number = ? AND uid != ?", (mobile, user["uid"])):
        raise HTTPException(status_code=409, detail="This mobile number is already registered")

    db.execute(
        """
        UPDATE users
        SET mobile_number = ?, phone = ?, password_hash = ?, needs_mobile_setup = 0, updated_at = ?
        WHERE uid = ?
        """,
        (mobile, f"+91{mobile}", hash_password(payload.password), utc_now_iso(), user["uid"]),
    )
    updated = db.query_one("SELECT * FROM users WHERE uid = ?", (user["uid"],))
    return {"success": True, "user": sanitize_user_row(updated)}


@app.get("/me", tags=["Auth"])
async def get_me(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return {k: v for k, v in user.items() if k != "_session_token"}


@app.patch("/me/onboarding", tags=["Auth"])
async def update_me_onboarding(
    payload: ProfileUpdate,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    db = get_db()
    patch = {k: v.value if hasattr(v, "value") else v for k, v in payload.model_dump(exclude_none=True).items()}
    if "preferred_language" in patch:
        patch["language"] = patch["preferred_language"]
    elif "language" in patch:
        patch["preferred_language"] = patch["language"]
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
async def sensor_bridge_status(_: Dict[str, Any] = Depends(require_roles("farmer", "admin"))) -> Dict[str, Any]:
    return {
        "success": True,
        "feature_name": "Crate & Storage Sensor Bridge (Live ESP32)",
        "existing_bridge_url": settings.EXISTING_SENSOR_BRIDGE_URL,
        "bridge_connected": bridge_state.connected,
        "last_error": bridge_state.error,
        "last_payload": bridge_state.last_payload,
    }


@app.get("/events/stream", tags=["Dashboard"])
async def sse_events(
    request: Request,
    token: Optional[str] = Query(default=None),
):
    raw_token = token or request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(status_code=401, detail="Missing session token for SSE")
    claims = decode_token(raw_token)
    uid = claims.get("sub")
    if not uid:
        raise HTTPException(status_code=401, detail="Invalid token")
    db = get_db()
    sess = db.query_one("SELECT revoked FROM sessions WHERE token_hash = ?", (hash_secret(raw_token),))
    if not sess or sess.get("revoked"):
        raise HTTPException(status_code=401, detail="Session revoked")
    return StreamingResponse(event_bus.stream(uid), media_type="text/event-stream")


# ==================== FIVE CORE MODULES + DASHBOARD + SETTINGS ====================

app.include_router(harvest_vision_router)
app.include_router(fresh_guard_router)
app.include_router(mandi_connect_router)
app.include_router(harvest_optimizer_router)
app.include_router(smart_logistics_router)
app.include_router(dashboard_router)
app.include_router(settings_router)
