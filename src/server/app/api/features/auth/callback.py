"""`GET /api/auth/callback`."""

import logging
from typing import Any

from authlib.integrations.base_client.errors import MismatchingStateError, OAuthError
from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.shared.auth.dependencies import SESSION_USER_KEY
from app.api.shared.auth.oidc import _require_enabled, get_oidc_client
from app.core.auth import AuthError, profile_from_claims, upsert_user
from app.core.config import Settings, get_settings
from app.core.db import get_session

logger = logging.getLogger(__name__)

# Codes sent to the SPA as `/login?error=<code>`; the client maps them to messages.
ERROR_LOGIN_FAILED = "login_failed"
ERROR_ACCESS_DENIED = "access_denied"
ERROR_STATE_MISMATCH = "state_mismatch"


def _login_error(code: str) -> RedirectResponse:
    return RedirectResponse(f"/login?error={code}", status_code=302)


async def callback(
    request: Request,
    settings: Settings = Depends(get_settings),
    oidc: Any = Depends(get_oidc_client),
    session: AsyncSession = Depends(get_session),
):
    """Finish the login: exchange the code (authlib checks `state`, PKCE, the
    ID token signature, `iss`, `aud`, `exp` and `nonce`), require an
    email in an allowed domain, upsert the user and store only its id in a
    fresh session. Every failure redirects to `/login?error=<code>`."""
    _require_enabled(settings)
    try:
        token = await oidc.authorize_access_token(request)

        # Enrich name/email from the provider's userinfo endpoint; best effort,
        # the ID token claims are used when it is missing or unavailable.
        try:
            endpoint_info = await oidc.userinfo(token=token)
        except Exception:
            logger.warning("Could not fetch OIDC userinfo; using ID token claims", exc_info=True)
            endpoint_info = {}

        claims = dict(token.get("userinfo") or {})
        for key in ("email", "name"):
            if endpoint_info.get(key):
                claims[key] = endpoint_info[key]
        token["userinfo"] = claims

        profile = profile_from_claims(claims, settings.auth_allowed_email_domains)
        user = await upsert_user(session, profile)
    except AuthError as exc:
        request.session.clear()
        return _login_error(exc.code)
    except MismatchingStateError:
        request.session.clear()
        return _login_error(ERROR_STATE_MISMATCH)
    except OAuthError as exc:
        request.session.clear()
        return _login_error(ERROR_ACCESS_DENIED if exc.error == "access_denied" else ERROR_LOGIN_FAILED)
    except Exception:
        logger.exception("Login callback failed")
        request.session.clear()
        return _login_error(ERROR_LOGIN_FAILED)
    request.session.clear()
    request.session[SESSION_USER_KEY] = user.id
    return RedirectResponse("/", status_code=302)


def register(router: APIRouter) -> None:
    """Add `GET /callback` to `router`."""
    router.get("/callback", status_code=302, response_class=RedirectResponse)(callback)
