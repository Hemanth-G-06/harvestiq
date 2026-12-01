from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from app.core.auth import get_current_user, require_roles
from app.db.database import get_db
from app.modules.dashboard.assistant import answer_farmer_question
from app.modules.dashboard.buyer_assistant import answer_buyer_question
from app.modules.dashboard.service import get_dashboard_summary
from app.schemas.models import AssistantAskRequest

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard/summary")
async def api_dashboard_summary(user: Dict[str, Any] = Depends(require_roles("farmer", "admin"))) -> Dict[str, Any]:
    return {"success": True, **get_dashboard_summary(user=user)}


@router.post("/assistant/ask")
async def api_assistant_ask(
    payload: AssistantAskRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    if user.get("role") == "buyer":
        return answer_buyer_question(
            question=payload.question,
            buyer_user=user,
            language=payload.language,
        )
    return answer_farmer_question(
        question=payload.question,
        user=user,
        language=payload.language,
        batch_id=payload.batch_id,
    )


@router.get("/notifications")
async def api_list_notifications(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    db = get_db()
    rows = db.query_all(
        "SELECT * FROM notifications WHERE uid = ? ORDER BY is_read ASC, created_at DESC LIMIT 30",
        (user["uid"],),
    )
    for r in rows:
        r["is_read"] = bool(r.get("is_read"))
    unread = sum(1 for r in rows if not r["is_read"])
    return {"success": True, "notifications": rows, "unread_count": unread}


@router.post("/notifications/{notification_id}/read")
async def api_mark_notification_read(
    notification_id: str,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    db = get_db()
    row = db.query_one("SELECT * FROM notifications WHERE notification_id = ?", (notification_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found")
    if row["uid"] != user["uid"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Access denied")
    db.execute("UPDATE notifications SET is_read = 1 WHERE notification_id = ?", (notification_id,))
    return {"success": True}
