"""`POST /api/auth/logout`."""

from fastapi import APIRouter, Depends, Request, Response

from app.api.shared.auth.dependencies import require_csrf


async def logout(request: Request) -> Response:
    request.session.clear()
    return Response(status_code=204)


def register(router: APIRouter) -> None:
    """Add `POST /logout` to `router`."""
    router.post("/logout", status_code=204, dependencies=[Depends(require_csrf)])(logout)
