"""`GET /api/auth/login`."""

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from app.api.shared.auth.oidc import _require_enabled, get_oidc_client
from app.core.config import Settings, get_settings


def callback_url(settings: Settings) -> str:
    """The redirect URI: `PUBLIC_BASE_URL` + `/api/auth/callback`. Never derived
    from request headers; the startup check requires `PUBLIC_BASE_URL` when
    authentication is enabled."""
    return f"{settings.public_base_url}/api/auth/callback"


async def login(
    request: Request,
    settings: Settings = Depends(get_settings),
    oidc: Any = Depends(get_oidc_client),
):
    """Start the login: redirect to the OIDC provider. Any previous session is dropped
    first, so only the new `state`/`nonce`/PKCE verifier live in it."""
    _require_enabled(settings)
    request.session.clear()
    redirect_uri = callback_url(settings)
    return await oidc.authorize_redirect(request, redirect_uri)


def register(router: APIRouter) -> None:
    """Add `GET /login` to `router`."""
    router.get("/login", status_code=302, response_class=RedirectResponse)(login)
