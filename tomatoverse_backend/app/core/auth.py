from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, Optional

import jwt
from fastapi import Depends, Header, HTTPException, status

from app.core.config import settings
from app.db.database import get_db, utc_now_iso

DEMO_OTP_CODE = "123456"


def hash_secret(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_access_token(uid: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": uid,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=settings.JWT_EXP_HOURS)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def decode_token(token: str) -> Dict[str, Any]:
    if settings.USE_FIREBASE:
        try:
            import firebase_admin
            from firebase_admin import auth as fb_auth

            if not firebase_admin._apps:
                firebase_admin.initialize_app()
            decoded = fb_auth.verify_id_token(token)
            return {"sub": decoded["uid"], "role": decoded.get("role", "farmer")}
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid Firebase ID token: {exc}",
            ) from exc

    try:
        return jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from exc


def sanitize_user_row(row: Dict[str, Any]) -> Dict[str, Any]:
    clean = dict(row)
    clean.pop("password_hash", None)
    clean["moisture_prompt_answered"] = bool(clean.get("moisture_prompt_answered"))
    clean["onboarding_complete"] = bool(clean.get("onboarding_complete"))
    clean["is_sample"] = bool(clean.get("is_sample"))
    return clean


async def get_current_user(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token",
        )
    token = authorization.split(" ", 1)[1].strip()
    claims = decode_token(token)
    uid = claims.get("sub")
    if not uid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing uid")

    db = get_db()
    user = db.query_one("SELECT * FROM users WHERE uid = ?", (uid,))
    if not user:
        now = utc_now_iso()
        role = claims.get("role", "farmer")
        if role not in ("farmer", "buyer", "admin"):
            role = "farmer"
        db.execute(
            """
            INSERT INTO users (
                uid, name, village, district, language, role, default_market_id,
                moisture_sensor_type, moisture_prompt_answered, onboarding_complete, is_sample, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (uid, "Farmer", "Varuna", "Mysuru", "en", role, "mysuru_apmc", "unconfigured", 0, 0, now),
        )
        user = db.query_one("SELECT * FROM users WHERE uid = ?", (uid,))
    return sanitize_user_row(user)


def require_roles(*allowed_roles: str) -> Callable[..., Any]:
    async def _checker(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if user.get("role") not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role in {list(allowed_roles)}; current role is '{user.get('role')}'",
            )
        return user

    return _checker


async def require_admin(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if user.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")
    return user


async def verify_device_token(
    x_device_token: Optional[str] = Header(default=None, alias="X-Device-Token"),
) -> Dict[str, Any]:
    if not x_device_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing X-Device-Token header")

    db = get_db()
    token_hash = hash_secret(x_device_token)
    for dev in db.query_all("SELECT * FROM devices"):
        stored_hash = dev.get("device_token_hash")
        if stored_hash and hmac.compare_digest(stored_hash, token_hash):
            return dev

    if x_device_token == "tv_dev_demo_token_001":
        demo_dev = db.query_one("SELECT * FROM devices WHERE device_id = ?", ("esp32-crate-01",))
        if demo_dev:
            return demo_dev
        return {
            "device_id": "esp32-crate-01",
            "uid": "demo-farmer-mysuru",
            "sensor_type": "DHT22+HX711",
            "temp_offset": 0.0,
            "humidity_offset": 0.0,
            "weight_tare": 0.0,
            "weight_scale": 1.0,
        }

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid device token")
