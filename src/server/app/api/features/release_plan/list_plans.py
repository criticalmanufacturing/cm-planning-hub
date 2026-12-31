"""`GET /api/plan`."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.features.release_plan.schemas import PlanSummary
from app.api.shared.auth.dependencies import require_user
from app.api.shared.release_plan.access import PlanAccess
from app.api.shared.release_plan.errors import ERROR_RESPONSES
from app.core.db import get_session
from app.core.models import ReleasePlanRow, ReleasePlanShare
from app.core.plans import PLAN_PAGE_SIZE, PlanRecord, _summary


class PlanListResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    items: list[PlanSummary]
    total: int
    page: int
    page_size: int = Field(alias="pageSize")


async def _list_plans(
    session: AsyncSession, page: int, user_id: int
) -> tuple[list[tuple[PlanRecord, PlanAccess]], int]:
    """One page of the plans `user_id` owns or was given access to (most
    recently updated first), each with that access, and their total count."""
    own_share = and_(ReleasePlanShare.plan_id == ReleasePlanRow.id, ReleasePlanShare.user_id == user_id)
    visible = or_(ReleasePlanRow.owner_id == user_id, ReleasePlanShare.user_id.is_not(None))
    total = await session.scalar(
        select(func.count()).select_from(ReleasePlanRow).outerjoin(ReleasePlanShare, own_share).where(visible)
    ) or 0
    result = await session.execute(
        select(ReleasePlanRow, ReleasePlanShare.access)
        .outerjoin(ReleasePlanShare, own_share)
        .where(visible)
        .order_by(ReleasePlanRow.updated_at.desc(), ReleasePlanRow.id.desc())
        .limit(PLAN_PAGE_SIZE)
        .offset((page - 1) * PLAN_PAGE_SIZE)
    )
    return [(_summary(row), "owner" if row.owner_id == user_id else access) for row, access in result.all()], total


async def list_plans(
    page: int = Query(1, ge=1),
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(require_user),
):
    """One page of the user's own and shared plans, most recently updated first."""
    items, total = await _list_plans(session, page, user_id)
    return PlanListResponse(
        items=[PlanSummary.model_validate({**vars(record), "access": access}) for record, access in items],
        total=total,
        page=page,
        pageSize=PLAN_PAGE_SIZE,
    )


def register(router: APIRouter) -> None:
    """Add `GET /api/plan` to `router`."""
    router.get("", response_model=PlanListResponse, response_model_by_alias=True, responses=ERROR_RESPONSES)(
        list_plans
    )
