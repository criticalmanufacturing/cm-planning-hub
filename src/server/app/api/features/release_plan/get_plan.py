"""`GET /api/plan/{plan_id}`."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.features.release_plan.schemas import PlanDetail
from app.api.shared.auth.dependencies import require_user
from app.api.shared.release_plan.access import plan_access
from app.api.shared.release_plan.errors import ERROR_RESPONSES, _not_found
from app.core.db import get_session
from app.core.models import ReleasePlanRow
from app.core.plans import PlanDetailRecord, _detail


async def _get_plan(session: AsyncSession, plan_id: int) -> PlanDetailRecord | None:
    """The plan, or None when there is none; access is checked by the caller."""
    result = await session.execute(select(ReleasePlanRow).where(ReleasePlanRow.id == plan_id))
    row = result.scalar_one_or_none()
    return _detail(row) if row else None


async def get_plan(
    plan_id: int, session: AsyncSession = Depends(get_session), user_id: int = Depends(require_user)
):
    """The plan and its board, for its owner and the users it is shared with."""
    access = await plan_access(session, plan_id, user_id)
    plan = await _get_plan(session, plan_id) if access else None
    return PlanDetail.model_validate({**vars(plan), "access": access}) if plan else _not_found(plan_id)


def register(router: APIRouter) -> None:
    """Add `GET /{plan_id}` to `router`."""
    router.get("/{plan_id}", response_model=PlanDetail, response_model_by_alias=True, responses=ERROR_RESPONSES)(
        get_plan
    )
