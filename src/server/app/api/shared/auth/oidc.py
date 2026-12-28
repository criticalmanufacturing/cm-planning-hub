"""OIDC login (plans/oauth-authentication.md): the OIDC client of
the `/api/auth` endpoints.

The authorization-code flow runs on the server with PKCE, `state` and `nonce`;
authlib stores them in the (signed) session between `/login` and `/callback`
and verifies the ID token signature, `iss`, `aud`, `exp` and `nonce`.
"""

from functools import lru_cache
from typing import Any

from authlib.integrations.starlette_client import OAuth
from fastapi import Depends

from app.api.shared.errors import ApiError
from app.core.config import Settings, get_settings


@lru_cache
def _oauth_client(metadata_url: str, client_id: str, client_secret: str, scopes: str) -> Any:
    oauth = OAuth()
    client_kwargs: dict[str, str] = {"scope": scopes, "code_challenge_method": "S256"}
    if not client_secret:
        # Public client: PKCE only, no client authentication at the token endpoint.
        client_kwargs["token_endpoint_auth_method"] = "none"
    return oauth.register(
        name="oidc",
        client_id=client_id,
        client_secret=client_secret or None,
        server_metadata_url=metadata_url,
        client_kwargs=client_kwargs,
    )


def build_oidc_client(settings: Settings) -> Any:
    """The authlib Starlette client for the OIDC provider (cached per
    metadata URL, client id, secret and scopes). Without a secret it is a public
    client (PKCE, no client authentication). It exposes
    `authorize_redirect(request, redirect_uri)` and `authorize_access_token(request)`;
    the latter returns the token with the validated claims in `userinfo`. Tests
    replace it with a fake."""
    return _oauth_client(
        settings.oidc_metadata_url, settings.oidc_client_id, settings.oidc_client_secret, settings.oidc_scopes
    )


def get_oidc_client(settings: Settings = Depends(get_settings)) -> Any:
    """The OIDC client; tests override this dependency with a fake."""
    return build_oidc_client(settings)


def _require_enabled(settings: Settings) -> None:
    if not settings.auth_enabled:
        raise ApiError(503, "Authentication is disabled.")
