"""`PUT /api/plan/{plan_id}`."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.features.release_plan.schemas import PlanDetail, PlanUpdateRequest
from app.api.shared.auth.dependencies import require_user
from app.api.shared.release_plan.body import _parse_body
from app.api.shared.release_plan.errors import ERROR_RESPONSES, _not_found
from app.api.shared.request_body import _read_json_object, _request_body
from app.core import plans
from app.core.db import get_session


async def update_plan(
    plan_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user_id: int | None = Depends(require_user),
):
    """JSON `{name, state}`; extra keys are ignored. Last write wins. 404 for a
    plan owned by someone else."""
    payload = _parse_body(await _read_json_object(request), PlanUpdateRequest, with_project=False)
    if isinstance(payload, JSONResponse):
        return payload
    updated = await plans.update_plan(session, plan_id, payload.name, payload.state, user_id)
    return PlanDetail.model_validate(updated, from_attributes=True) if updated else _not_found(plan_id)


def register(router: APIRouter) -> None:
    """Add `PUT /{plan_id}` to `router`."""
    router.put(
        "/{plan_id}",
        response_model=PlanDetail,
        response_model_by_alias=True,
        responses=ERROR_RESPONSES,
        openapi_extra=_request_body(PlanUpdateRequest),
    )(update_plan)
