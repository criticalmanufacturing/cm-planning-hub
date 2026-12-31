"""`DELETE /api/plan/{plan_id}`."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.shared.auth.dependencies import require_user
from app.api.shared.release_plan.access import require_owner
from app.api.shared.release_plan.errors import FORBIDDEN_RESPONSES, _not_found
from app.core.db import get_session
from app.core.models import ReleasePlanRow
from app.core.plans import _valid_id


async def _delete_plan(session: AsyncSession, plan_id: int, owner_id: int) -> bool:
    """Delete a plan; False when the id is unknown or not owned by `owner_id`."""
    if not _valid_id(plan_id):
        return False
    result = await session.execute(
        delete(ReleasePlanRow).where(ReleasePlanRow.id == plan_id, ReleasePlanRow.owner_id == owner_id)
    )
    await session.commit()
    return result.rowcount > 0


async def delete_plan(
    plan_id: int, session: AsyncSession = Depends(get_session), user_id: int = Depends(require_user)
):
    """Only the owner may delete the plan."""
    await require_owner(session, plan_id, user_id)
    if not await _delete_plan(session, plan_id, user_id):
        return _not_found(plan_id)
    return Response(status_code=204)


def register(router: APIRouter) -> None:
    """Add `DELETE /{plan_id}` to `router`."""
    router.delete("/{plan_id}", status_code=204, responses=FORBIDDEN_RESPONSES)(delete_plan)
