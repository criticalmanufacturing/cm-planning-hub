"""`POST /api/plan`."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.features.release_plan.schemas import PlanCreateRequest, PlanDetail
from app.api.shared.auth.dependencies import require_user
from app.api.shared.release_plan.body import _parse_body
from app.api.shared.release_plan.errors import ERROR_RESPONSES
from app.api.shared.request_body import _read_json_object, _request_body
from app.core import plans
from app.core.db import get_session


async def create_plan(
    request: Request, session: AsyncSession = Depends(get_session), user_id: int | None = Depends(require_user)
):
    """JSON `{name, projectType, projectName, state}`; the plan is owned by the
    signed-in user. The body is read manually so the name/state 422s carry the
    contract's exact messages."""
    payload = _parse_body(await _read_json_object(request), PlanCreateRequest, with_project=True)
    if isinstance(payload, JSONResponse):
        return payload
    created = await plans.create_plan(
        session, payload.name, payload.project_type, payload.project_name, payload.state, user_id
    )
    detail = PlanDetail.model_validate(created, from_attributes=True)
    return JSONResponse(status_code=201, content=detail.model_dump(mode="json", by_alias=True))


def register(router: APIRouter) -> None:
    """Add `POST /api/plan` to `router`."""
    router.post(
        "",
        status_code=201,
        response_model=PlanDetail,
        response_model_by_alias=True,
        responses=ERROR_RESPONSES,
        openapi_extra=_request_body(PlanCreateRequest),
    )(create_plan)
