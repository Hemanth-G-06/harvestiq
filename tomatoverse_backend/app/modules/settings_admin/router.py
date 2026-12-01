from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.auth import (
    get_current_user,
    hash_password,
    hash_secret,
    normalize_mobile,
    require_admin,
    require_roles,
    sanitize_user_row,
    validate_password_strength,
    verify_password,
)
from app.core.config import (
    load_platform_rules,
    load_shelf_life_rules,
    settings,
    save_platform_rules,
    save_shelf_life_rules,
)
from app.db.database import get_db, new_id, utc_now_iso
from app.modules.settings_admin.test_mode import (
    get_test_mode_state,
    purge_sample_demo_data,
    seed_sample_demo_data,
    start_simulated_feed_if_enabled,
    stop_simulated_feed,
)
from app.schemas.models import (
    ChangePasswordRequest,
    MobileChangeRequestOtp,
    MobileChangeVerify,
    ProfileUpdate,
)
from app.services.sms_provider import get_sms_provider

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("/profile")
async def api_get_profile(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        "success": True,
        "user": {k: v for k, v in user.items() if k != "_session_token"},
        "test_mode": get_test_mode_state() if user["role"] != "buyer" else {"enabled": False},
    }


@router.patch("/profile")
async def api_update_profile(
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

    # Buyers only update profile/language fields
    if user["role"] == "buyer":
        allowed = {"name", "district", "state", "language", "preferred_language"}
        patch = {k: v for k, v in patch.items() if k in allowed}

    if patch:
        patch["updated_at"] = utc_now_iso()
        cols = ", ".join(f"{k} = ?" for k in patch.keys())
        db.execute(f"UPDATE users SET {cols} WHERE uid = ?", tuple(list(patch.values()) + [user["uid"]]))

    updated = db.query_one("SELECT * FROM users WHERE uid = ?", (user["uid"],))
    return {"success": True, "user": sanitize_user_row(updated)}


@router.post("/change-password")
async def api_change_password(
    payload: ChangePasswordRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    db = get_db()
    row = db.query_one("SELECT * FROM users WHERE uid = ?", (user["uid"],))
    if not row or not verify_password(payload.current_password, row.get("password_hash")):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="New passwords do not match")
    try:
        validate_password_strength(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.execute(
        "UPDATE users SET password_hash = ?, updated_at = ? WHERE uid = ?",
        (hash_password(payload.new_password), utc_now_iso(), user["uid"]),
    )
    return {"success": True, "message": "Password updated successfully"}


@router.post("/change-mobile/request-otp")
async def api_request_mobile_change_otp(
    payload: MobileChangeRequestOtp,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        mobile = normalize_mobile(payload.new_mobile_number)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db = get_db()
    if db.query_one("SELECT uid FROM users WHERE mobile_number = ? AND uid != ?", (mobile, user["uid"])):
        raise HTTPException(status_code=409, detail="This mobile number is already registered to another account")

    otp = f"{secrets.randbelow(1000000):06d}"
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=10)
    db.execute(
        """
        INSERT INTO password_reset_otps (
            otp_id, mobile_number, otp_hash, expires_at, attempts, max_attempts, used, last_sent_at, created_at
        ) VALUES (?, ?, ?, ?, 0, 5, 0, ?, ?)
        """,
        (new_id("otp"), mobile, hash_secret(f"{otp}:{mobile}:{settings.JWT_SECRET}"), expires.isoformat(), now.isoformat(), now.isoformat()),
    )
    sms_res = get_sms_provider().send_otp(mobile, otp)
    return {"success": True, "mobile_number": mobile, **sms_res}


@router.post("/change-mobile/verify")
async def api_verify_mobile_change(
    payload: MobileChangeVerify,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        mobile = normalize_mobile(payload.new_mobile_number)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db = get_db()
    otp_row = db.query_one(
        "SELECT * FROM password_reset_otps WHERE mobile_number = ? AND used = 0 ORDER BY created_at DESC LIMIT 1",
        (mobile,),
    )
    if not otp_row:
        raise HTTPException(status_code=400, detail="No active OTP found for this mobile number")
    if int(otp_row["attempts"]) >= int(otp_row["max_attempts"]):
        raise HTTPException(status_code=429, detail="OTP attempt limit reached. Request a new OTP.")
    if datetime.fromisoformat(otp_row["expires_at"].replace("Z", "+00:00")) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="OTP expired. Request a new OTP.")
    if otp_row["otp_hash"] != hash_secret(f"{payload.otp}:{mobile}:{settings.JWT_SECRET}"):
        db.execute("UPDATE password_reset_otps SET attempts = attempts + 1 WHERE otp_id = ?", (otp_row["otp_id"],))
        raise HTTPException(status_code=400, detail="Invalid OTP code")

    if db.query_one("SELECT uid FROM users WHERE mobile_number = ? AND uid != ?", (mobile, user["uid"])):
        raise HTTPException(status_code=409, detail="This mobile number is already registered")

    now = utc_now_iso()
    with db.transaction() as conn:
        conn.execute("UPDATE password_reset_otps SET used = 1 WHERE otp_id = ?", (otp_row["otp_id"],))
        conn.execute(
            "UPDATE users SET mobile_number = ?, phone = ?, needs_mobile_setup = 0, updated_at = ? WHERE uid = ?",
            (mobile, f"+91{mobile}", now, user["uid"]),
        )
    updated = db.query_one("SELECT * FROM users WHERE uid = ?", (user["uid"],))
    return {"success": True, "user": sanitize_user_row(updated)}


@router.get("/rules")
async def api_get_rules(_: Dict[str, Any] = Depends(require_roles("farmer", "admin"))) -> Dict[str, Any]:
    return {
        "success": True,
        "platform_rules": load_platform_rules(),
        "shelf_life_rules": load_shelf_life_rules(),
    }


@router.put("/rules")
async def api_update_rules(
    body: Dict[str, Any],
    _: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    if "platform_rules" in body and isinstance(body["platform_rules"], dict):
        curr = load_platform_rules()
        curr.update(body["platform_rules"])
        save_platform_rules(curr)
    if "shelf_life_rules" in body and isinstance(body["shelf_life_rules"], dict):
        curr_sl = load_shelf_life_rules()
        curr_sl.update(body["shelf_life_rules"])
        save_shelf_life_rules(curr_sl)
    return {
        "success": True,
        "platform_rules": load_platform_rules(),
        "shelf_life_rules": load_shelf_life_rules(),
    }


@router.get("/test-mode")
async def api_get_test_mode(_: Dict[str, Any] = Depends(require_roles("farmer", "admin"))) -> Dict[str, Any]:
    return {"success": True, **get_test_mode_state()}


@router.post("/test-mode")
async def api_toggle_test_mode(
    enabled: bool = Query(...),
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    if enabled:
        res = seed_sample_demo_data(admin_uid=admin["uid"])
        start_simulated_feed_if_enabled()
        return {"success": True, **res}
    stop_simulated_feed()
    res = purge_sample_demo_data(admin_uid=admin["uid"])
    return {"success": True, **res}
