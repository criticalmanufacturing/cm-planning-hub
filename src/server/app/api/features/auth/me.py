"""`GET /api/auth/me`."""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.shared.auth.dependencies import get_user, require_user
from app.api.shared.errors import ApiError, ErrorResponse
from app.core.db import get_session


class UserResponse(BaseModel):
    """The signed-in user (`GET /api/auth/me`)."""

    id: int
    name: str
    email: str
    pictureUrl: str | None = None


UNAUTHENTICATED = {401: {"model": ErrorResponse}}
# What `/me` answers when `AUTH_ENABLED` is false (dev/test), so the SPA still works.
DEV_USER = UserResponse(id=0, name="Local developer", email="dev@localhost", pictureUrl=None)


async def me(
    request: Request,
    user_id: int | None = Depends(require_user),
    session: AsyncSession = Depends(get_session),
):
    if user_id is None:
        return DEV_USER
    user = await get_user(session, user_id)
    if user is None:
        request.session.clear()
        raise ApiError(401, "Authentication required.")
    return UserResponse(id=user.id, name=user.name, email=user.email, pictureUrl=user.picture_url)


def register(router: APIRouter) -> None:
    """Add `GET /me` to `router`."""
    router.get("/me", response_model=UserResponse, responses=UNAUTHENTICATED)(me)
