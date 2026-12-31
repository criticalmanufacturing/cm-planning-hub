"""The signed-in user's access to a stored Release Plan."""

from typing import Literal

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.shared.errors import ApiError
from app.api.shared.release_plan.errors import _not_found_message
from app.core.models import ReleasePlanRow, ReleasePlanShare, ShareAccess
from app.core.plans import _valid_id

PlanAccess = Literal["owner", "write", "read"]
NOT_OWNER = "Only the owner can do this."


async def plan_access(session: AsyncSession, plan_id: int, user_id: int) -> Literal["owner"] | ShareAccess | None:
    """`owner`, or the level the plan is shared with `user_id` at; None when the
    plan is unknown or the user has no access (indistinguishable on purpose)."""
    if not _valid_id(plan_id):
        return None
    result = await session.execute(
        select(ReleasePlanRow.owner_id, ReleasePlanShare.access)
        .outerjoin(
            ReleasePlanShare,
            and_(ReleasePlanShare.plan_id == ReleasePlanRow.id, ReleasePlanShare.user_id == user_id),
        )
        .where(ReleasePlanRow.id == plan_id)
    )
    row = result.one_or_none()
    if row is None:
        return None
    owner_id, shared_access = row
    return "owner" if owner_id == user_id else shared_access


async def require_owner(session: AsyncSession, plan_id: int, user_id: int) -> None:
    """Refuse anyone but the owner of the plan.

    Raises:
        ApiError: 404 when the user has no access to the plan, 403 when the plan
            is only shared with them.
    """
    access = await plan_access(session, plan_id, user_id)
    if access is None:
        raise ApiError(404, _not_found_message(plan_id))
    if access != "owner":
        raise ApiError(403, NOT_OWNER)
