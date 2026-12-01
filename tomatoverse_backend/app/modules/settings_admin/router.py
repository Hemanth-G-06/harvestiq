from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query

from app.core.auth import get_current_user, require_admin
from app.core.config import (
    load_platform_rules,
    load_shelf_life_rules,
    save_platform_rules,
    save_shelf_life_rules,
)
from app.db.database import get_db, utc_now_iso
from app.modules.settings_admin.test_mode import (
    get_test_mode_state,
    purge_sample_demo_data,
    seed_sample_demo_data,
    start_simulated_feed_if_enabled,
    stop_simulated_feed,
)
from app.schemas.models import ProfileUpdate

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("/profile")
async def api_get_profile(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return {"success": True, "user": user, "test_mode": get_test_mode_state()}


@router.patch("/profile")
async def api_update_profile(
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
    if updated:
        updated.pop("password_hash", None)
        updated["moisture_prompt_answered"] = bool(updated.get("moisture_prompt_answered"))
        updated["onboarding_complete"] = bool(updated.get("onboarding_complete"))
        updated["is_sample"] = bool(updated.get("is_sample"))
    return {"success": True, "user": updated}


@router.get("/rules")
async def api_get_rules(_: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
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
async def api_get_test_mode(_: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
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
