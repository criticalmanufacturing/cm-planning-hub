"""`PUT /api/plan/{plan_id}`."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.features.release_plan.schemas import PlanProjectType, PlanUpdateRequest
from app.api.shared.auth.dependencies import require_user
from app.api.shared.release_plan.access import plan_access
from app.api.shared.release_plan.body import _parse_body
from app.api.shared.release_plan.errors import FORBIDDEN_RESPONSES, _error, _not_found
from app.api.shared.request_body import _read_json_object, _request_body
from app.core.db import get_session
from app.core.models import ReleasePlanRow
from app.core.plans import PlanDetailRecord, _detail

READ_ONLY = "You have read-only access to this release plan."


class PlanUpdateResponse(BaseModel):
    """The saved plan with its board."""

    model_config = ConfigDict(populate_by_name=True)

    id: int
    name: str
    project_type: PlanProjectType = Field(alias="projectType")
    project_name: str = Field(alias="projectName")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")
    state: dict[str, Any]


async def _update_plan(
    session: AsyncSession, plan_id: int, name: str, state: dict[str, Any]
) -> PlanDetailRecord | None:
    """Replace name and board and set `updated_at = now()`; the project type,
    name and owner never change. Last write wins. None when there is no such
    plan; access is checked by the caller."""
    result = await session.execute(select(ReleasePlanRow).where(ReleasePlanRow.id == plan_id))
    row = result.scalar_one_or_none()
    if row is None:
        return None
    row.name = name.strip()
    row.state = state
    row.updated_at = func.now()
    await session.commit()
    await session.refresh(row)
    return _detail(row)


async def update_plan(
    plan_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(require_user),
):
    """JSON `{name, state}`; extra keys are ignored. Last write wins. Needs
    ownership or write access: 403 with read access, 404 with none."""
    payload = _parse_body(await _read_json_object(request), PlanUpdateRequest, with_project=False)
    if isinstance(payload, JSONResponse):
        return payload
    access = await plan_access(session, plan_id, user_id)
    if access is None:
        return _not_found(plan_id)
    if access not in ("owner", "write"):
        return _error(403, READ_ONLY)
    updated = await _update_plan(session, plan_id, payload.name, payload.state)
    return PlanUpdateResponse.model_validate(updated, from_attributes=True) if updated else _not_found(plan_id)


def register(router: APIRouter) -> None:
    """Add `PUT /{plan_id}` to `router`."""
    router.put(
        "/{plan_id}",
        response_model=PlanUpdateResponse,
        response_model_by_alias=True,
        responses=FORBIDDEN_RESPONSES,
        openapi_extra=_request_body(PlanUpdateRequest),
    )(update_plan)
