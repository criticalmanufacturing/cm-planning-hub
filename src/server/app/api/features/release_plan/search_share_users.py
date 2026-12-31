"""`GET /api/plan/{plan_id}/share/users`."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.shared.auth.dependencies import require_user
from app.api.shared.release_plan.access import require_owner
from app.api.shared.release_plan.errors import FORBIDDEN_RESPONSES, _error
from app.core.db import get_session
from app.core.models import ReleasePlanShare, User
from app.core.plans import NUL

SEARCH_MIN_CHARS = 2
SEARCH_LIMIT = 10
SEARCH_TOO_SHORT = f"Type at least {SEARCH_MIN_CHARS} characters to search."
SEARCH_INVALID_CHARS = "Search contains invalid characters."


class ShareCandidate(BaseModel):
    id: int
    name: str
    email: str


class ShareCandidatesResponse(BaseModel):
    items: list[ShareCandidate]


async def _search_users(session: AsyncSession, plan_id: int, owner_id: int, text: str) -> list[ShareCandidate]:
    """The first users, by name then email, whose name or email contains `text`
    (ignoring case), without the owner and those who already have access."""
    has_access = exists().where(ReleasePlanShare.plan_id == plan_id, ReleasePlanShare.user_id == User.id)
    result = await session.execute(
        select(User.id, User.name, User.email)
        .where(
            User.id != owner_id,
            ~has_access,
            or_(User.name.icontains(text, autoescape=True), User.email.icontains(text, autoescape=True)),
        )
        .order_by(User.name, User.email, User.id)
        .limit(SEARCH_LIMIT)
    )
    return [ShareCandidate.model_validate(row, from_attributes=True) for row in result.all()]


async def search_share_users(
    plan_id: int,
    search: str | None = Query(None),
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(require_user),
):
    """Users the plan can be shared with, for its owner. `search` is optional
    here so that a missing one gets the same message as a short one."""
    await require_owner(session, plan_id, user_id)
    text = (search or "").strip()
    if NUL in text:
        return _error(422, SEARCH_INVALID_CHARS)
    if len(text) < SEARCH_MIN_CHARS:
        return _error(422, SEARCH_TOO_SHORT)
    return ShareCandidatesResponse(items=await _search_users(session, plan_id, user_id, text))


def register(router: APIRouter) -> None:
    """Add `GET /{plan_id}/share/users` to `router`."""
    router.get("/{plan_id}/share/users", response_model=ShareCandidatesResponse, responses=FORBIDDEN_RESPONSES)(
        search_share_users
    )
