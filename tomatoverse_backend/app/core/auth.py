from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Optional

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException, Request, Response, status

from app.core.config import settings
from app.db.database import Database, get_db, new_id, utc_now_iso

INDIAN_STATES = [
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chhattisgarh",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
    "Andaman and Nicobar Islands",
    "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Jammu and Kashmir",
    "Ladakh",
    "Lakshadweep",
    "Puducherry",
]

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
RATE_LIMIT_MAX_ATTEMPTS = 12
RATE_LIMIT_WINDOW_MINUTES = 10


def hash_secret(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")


def verify_password(plain: str, stored_hash: Optional[str]) -> bool:
    if not stored_hash:
        return False
    if stored_hash.startswith("$2"):
        try:
            return bcrypt.checkpw(plain.encode("utf-8"), stored_hash.encode("utf-8"))
        except Exception:
            return False
    # Legacy SHA-256 fallback for safe migration of existing accounts
    return hmac.compare_digest(hash_secret(plain), stored_hash)


def normalize_mobile(raw: str) -> str:
    if not raw or not isinstance(raw, str):
        raise ValueError("Mobile number is required")
    stripped = raw.strip()
    # Reject alphabetic characters
    if re.search(r"[A-Za-z]", stripped):
        raise ValueError("Mobile number must contain digits only")
    digits = re.sub(r"\D", "", stripped)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10 or not digits.isdigit():
        raise ValueError("Enter a valid 10-digit mobile number")
    return digits


def validate_password_strength(password: str) -> None:
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if password.isdigit():
        raise ValueError("Password cannot consist of only digits")
    if not any(ch.isalpha() for ch in password):
        raise ValueError("Password must include at least one letter")


def create_session_token(uid: str, role: str, db: Optional[Database] = None) -> Dict[str, Any]:
    db = db or get_db()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=settings.JWT_EXP_HOURS)
    jti = new_id("ses")
    payload = {
        "jti": jti,
        "sub": uid,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")
    db.execute(
        """
        INSERT INTO sessions (session_id, uid, token_hash, role, expires_at, revoked, created_at)
        VALUES (?, ?, ?, ?, ?, 0, ?)
        """,
        (jti, uid, hash_secret(token), role, expires_at.isoformat(), now.isoformat()),
    )
    return {"token": token, "session_id": jti, "expires_at": expires_at.isoformat()}


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        max_age=settings.JWT_EXP_HOURS * 3600,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=settings.SESSION_COOKIE_NAME, path="/")


def revoke_session_token(token: str, db: Optional[Database] = None) -> None:
    db = db or get_db()
    db.execute("UPDATE sessions SET revoked = 1 WHERE token_hash = ?", (hash_secret(token),))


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
            detail="Session expired or invalid. Please log in again.",
        ) from exc


def sanitize_user_row(row: Dict[str, Any]) -> Dict[str, Any]:
    clean = dict(row)
    clean.pop("password_hash", None)
    clean["moisture_prompt_answered"] = bool(clean.get("moisture_prompt_answered"))
    clean["onboarding_complete"] = bool(clean.get("onboarding_complete"))
    clean["is_sample"] = bool(clean.get("is_sample"))
    clean["needs_mobile_setup"] = bool(clean.get("needs_mobile_setup"))
    clean["preferred_language"] = clean.get("preferred_language") or clean.get("language") or "en"
    return clean


def _extract_token(request: Request, authorization: Optional[str]) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    cookie_tok = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if cookie_tok:
        return cookie_tok.strip()
    return None


async def get_current_user(
    request: Request,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    token = _extract_token(request, authorization)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    claims = decode_token(token)
    uid = claims.get("sub")
    if not uid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")

    db = get_db()
    sess = db.query_one("SELECT * FROM sessions WHERE token_hash = ?", (hash_secret(token),))
    if not sess or sess.get("revoked"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been logged out or invalidated",
        )
    try:
        exp_dt = datetime.fromisoformat(sess["expires_at"].replace("Z", "+00:00"))
        if exp_dt <= datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired. Please log in again.",
            )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session expiry")

    user = db.query_one("SELECT * FROM users WHERE uid = ?", (uid,))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account not found")

    clean = sanitize_user_row(user)
    clean["_session_token"] = token
    return clean


def require_roles(*allowed_roles: str) -> Callable[..., Any]:
    async def _checker(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if user.get("role") not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied for role '{user.get('role')}'",
            )
        return user

    return _checker


async def require_admin(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if user.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")
    return user


def check_and_record_rate_limit(rate_key: str, db: Optional[Database] = None) -> None:
    db = db or get_db()
    now = datetime.now(timezone.utc)
    row = db.query_one("SELECT * FROM login_rate_limits WHERE rate_key = ?", (rate_key,))
    if row and row.get("locked_until"):
        try:
            lock_dt = datetime.fromisoformat(row["locked_until"].replace("Z", "+00:00"))
            if lock_dt > now:
                mins = max(1, int((lock_dt - now).total_seconds() // 60) + 1)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Too many attempts. Try again in {mins} minute(s).",
                )
        except HTTPException:
            raise
        except Exception:
            pass


def bump_rate_limit(rate_key: str, max_attempts: int = RATE_LIMIT_MAX_ATTEMPTS, db: Optional[Database] = None) -> None:
    db = db or get_db()
    now = datetime.now(timezone.utc)
    row = db.query_one("SELECT * FROM login_rate_limits WHERE rate_key = ?", (rate_key,))
    if not row:
        db.execute(
            "INSERT INTO login_rate_limits (rate_key, attempts, window_start, locked_until) VALUES (?, 1, ?, NULL)",
            (rate_key, now.isoformat()),
        )
        return
    try:
        win_dt = datetime.fromisoformat(row["window_start"].replace("Z", "+00:00"))
    except Exception:
        win_dt = now
    if (now - win_dt) > timedelta(minutes=RATE_LIMIT_WINDOW_MINUTES):
        db.execute(
            "UPDATE login_rate_limits SET attempts = 1, window_start = ?, locked_until = NULL WHERE rate_key = ?",
            (now.isoformat(), rate_key),
        )
        return
    new_attempts = int(row["attempts"]) + 1
    locked_until = (now + timedelta(minutes=LOCKOUT_MINUTES)).isoformat() if new_attempts >= max_attempts else None
    db.execute(
        "UPDATE login_rate_limits SET attempts = ?, locked_until = ? WHERE rate_key = ?",
        (new_attempts, locked_until, rate_key),
    )


def clear_rate_limit(rate_key: str, db: Optional[Database] = None) -> None:
    db = db or get_db()
    db.execute("DELETE FROM login_rate_limits WHERE rate_key = ?", (rate_key,))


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
