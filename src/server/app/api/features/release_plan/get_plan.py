"""`GET /api/plan/{plan_id}`."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.features.release_plan.schemas import PlanDetail
from app.api.shared.auth.dependencies import require_user
from app.api.shared.release_plan.errors import ERROR_RESPONSES, _not_found
from app.core import plans
from app.core.db import get_session


async def get_plan(
    plan_id: int, session: AsyncSession = Depends(get_session), user_id: int | None = Depends(require_user)
):
    plan = await plans.get_plan(session, plan_id, user_id)
    return PlanDetail.model_validate(plan, from_attributes=True) if plan else _not_found(plan_id)


def register(router: APIRouter) -> None:
    """Add `GET /{plan_id}` to `router`."""
    router.get("/{plan_id}", response_model=PlanDetail, response_model_by_alias=True, responses=ERROR_RESPONSES)(
        get_plan
    )
