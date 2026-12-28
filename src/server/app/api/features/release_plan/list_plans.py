"""`GET /api/plan`."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.features.release_plan.schemas import PlanSummary
from app.api.shared.auth.dependencies import require_user
from app.api.shared.release_plan.errors import ERROR_RESPONSES
from app.core import plans
from app.core.db import get_session
from app.core.plans import PLAN_PAGE_SIZE


class PlanListResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    items: list[PlanSummary]
    total: int
    page: int
    page_size: int = Field(alias="pageSize")


async def list_plans(
    page: int = Query(1, ge=1),
    session: AsyncSession = Depends(get_session),
    user_id: int | None = Depends(require_user),
):
    """One page of the user's visible plans (own and unowned), most recently updated first."""
    items, total = await plans.list_plans(session, page, user_id)
    return PlanListResponse(
        items=[PlanSummary.model_validate(item, from_attributes=True) for item in items],
        total=total,
        page=page,
        pageSize=PLAN_PAGE_SIZE,
    )


def register(router: APIRouter) -> None:
    """Add `GET /api/plan` to `router`."""
    router.get("", response_model=PlanListResponse, response_model_by_alias=True, responses=ERROR_RESPONSES)(
        list_plans
    )
