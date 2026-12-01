from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends

from app.core.auth import get_current_user
from app.modules.dashboard.assistant import answer_farmer_question
from app.modules.dashboard.service import get_dashboard_summary
from app.schemas.models import AssistantAskRequest

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard/summary")
async def api_dashboard_summary(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return {"success": True, **get_dashboard_summary(user=user)}


@router.post("/assistant/ask")
async def api_assistant_ask(
    payload: AssistantAskRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    return answer_farmer_question(
        question=payload.question,
        user=user,
        language=payload.language,
        batch_id=payload.batch_id,
    )
