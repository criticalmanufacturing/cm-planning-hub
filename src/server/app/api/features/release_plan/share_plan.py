"""`POST /api/plan/{plan_id}/share`."""

from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.shared.auth.dependencies import require_user
from app.api.shared.release_plan.access import require_owner
from app.api.shared.release_plan.errors import FORBIDDEN_RESPONSES
from app.core.db import get_session
from app.core.models import ReleasePlanShare, ShareAccess, User

SELF_SHARE = "You can't share a plan with yourself."
# User ids are an int4 `serial`; anything outside is unknown without a query.
MAX_USER_ID = 2**31 - 1


class SharePlanRequest(BaseModel):
    """`POST /api/plan/{id}/share` body: at least one user id, and the access
    level to give."""

    user_ids: list[StrictInt] = Field(alias="userIds", min_length=1)
    access: Literal["read"]


class SharedUser(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    user_id: int = Field(alias="userId")
    name: str
    email: str
    access: ShareAccess


class SharePlanResponse(BaseModel):
    items: list[SharedUser]


async def _find_users(session: AsyncSession, user_ids: list[int]) -> list[tuple[int, str, str]]:
    """`(id, name, email)` of the users among `user_ids`, ordered by name."""
    known = [user_id for user_id in user_ids if 1 <= user_id <= MAX_USER_ID]
    if not known:
        return []
    result = await session.execute(
        select(User.id, User.name, User.email).where(User.id.in_(known)).order_by(User.name, User.email, User.id)
    )
    return [tuple(row) for row in result.all()]


def _share_errors(user_ids: list[int], found: set[int], owner_id: int) -> list[str]:
    """Every problem with the users of a share request."""
    errors = [SELF_SHARE] if owner_id in user_ids else []
    errors += [f"Unknown user: {user_id}." for user_id in user_ids if user_id != owner_id and user_id not in found]
    return errors


async def _save_shares(session: AsyncSession, plan_id: int, user_ids: list[int], access: ShareAccess) -> None:
    """Give all the users `access` in one transaction, replacing the level of
    those who already have one. The plan itself is not touched."""
    statement = insert(ReleasePlanShare).values(
        [{"plan_id": plan_id, "user_id": user_id, "access": access} for user_id in user_ids]
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[ReleasePlanShare.plan_id, ReleasePlanShare.user_id],
            set_={"access": statement.excluded.access},
        )
    )
    await session.commit()


async def share_plan(
    plan_id: int,
    payload: SharePlanRequest,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(require_user),
):
    """JSON `{userIds, access}`; only the owner may share. All the users are
    added, or none when anything is wrong."""
    await require_owner(session, plan_id, user_id)
    user_ids = list(dict.fromkeys(payload.user_ids))  # repeated ids count once
    users = await _find_users(session, user_ids)
    errors = _share_errors(user_ids, {found_id for found_id, _, _ in users}, user_id)
    if errors:
        return JSONResponse(status_code=422, content={"errors": errors})
    access = ShareAccess(payload.access)
    await _save_shares(session, plan_id, sorted(user_ids), access)
    return SharePlanResponse(
        items=[SharedUser(userId=found_id, name=name, email=email, access=access) for found_id, name, email in users]
    )


def register(router: APIRouter) -> None:
    """Add `POST /{plan_id}/share` to `router`."""
    router.post(
        "/{plan_id}/share",
        response_model=SharePlanResponse,
        response_model_by_alias=True,
        responses=FORBIDDEN_RESPONSES,
    )(share_plan)
