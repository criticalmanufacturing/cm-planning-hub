"""`DELETE /api/plan/{plan_id}`."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.shared.auth.dependencies import require_user
from app.api.shared.release_plan.errors import ERROR_RESPONSES, _not_found
from app.core.db import get_session
from app.core.models import ReleasePlanRow
from app.core.plans import _valid_id, _visible


async def _delete_plan(session: AsyncSession, plan_id: int, owner_id: int | None = None) -> bool:
    """Delete a plan; False when the id is unknown or not visible to `owner_id`."""
    if not _valid_id(plan_id):
        return False
    result = await session.execute(
        delete(ReleasePlanRow).where(ReleasePlanRow.id == plan_id, *_visible(owner_id))
    )
    await session.commit()
    return result.rowcount > 0


async def delete_plan(
    plan_id: int, session: AsyncSession = Depends(get_session), user_id: int | None = Depends(require_user)
):
    if not await _delete_plan(session, plan_id, user_id):
        return _not_found(plan_id)
    return Response(status_code=204)


def register(router: APIRouter) -> None:
    """Add `DELETE /{plan_id}` to `router`."""
    router.delete("/{plan_id}", status_code=204, responses=ERROR_RESPONSES)(delete_plan)
