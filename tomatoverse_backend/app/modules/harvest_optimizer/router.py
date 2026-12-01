from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query

from app.core.auth import require_roles
from app.modules.harvest_optimizer.service import generate_optimizer_plan, list_recommendation_history

router = APIRouter(prefix="/harvest-optimizer", tags=["HarvestOptimizer"])


@router.get("/recommendations")
async def api_get_recommendations(
    save: bool = Query(default=True),
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    plan = generate_optimizer_plan(user=user, persist=save)
    return {"success": True, **plan}


@router.get("/history")
async def api_recommendation_history(
    limit: int = Query(default=30, ge=1, le=200),
    user: Dict[str, Any] = Depends(require_roles("farmer", "admin")),
) -> Dict[str, Any]:
    rows = list_recommendation_history(uid=user["uid"], role=user["role"], limit=limit)
    return {"success": True, "history": rows, "count": len(rows)}
