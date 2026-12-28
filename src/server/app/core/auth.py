"""The signed-in identity, shared by the browser login and the MCP bearer token:
the checks on the verified token claims and the user upsert.
"""

from dataclasses import dataclass
from typing import Any, Mapping

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import User

# Codes sent to the SPA as `/login?error=<code>`; the client maps them to messages.
ERROR_INVALID_CLAIMS = "invalid_claims"
ERROR_DOMAIN_NOT_ALLOWED = "domain_not_allowed"


class AuthError(Exception):
    """A failed login; `code` is the `error` query value of the redirect to `/login`."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class OidcProfile:
    """The identity taken from a verified OIDC ID token."""

    sub: str
    email: str
    name: str
    picture_url: str | None


def profile_from_claims(claims: Mapping[str, Any], allowed_domains: tuple[str, ...]) -> OidcProfile:
    """Check the ID token claims and extract the profile.

    Raises:
        AuthError: `invalid_claims` (no `sub`/`email`) or `domain_not_allowed`
            (the email domain is not in `allowed_domains`, when that is set).
    """
    sub = claims.get("sub")
    email = claims.get("email")
    if not isinstance(sub, str) or not sub or not isinstance(email, str) or "@" not in email:
        raise AuthError(ERROR_INVALID_CLAIMS)
    if allowed_domains and email.rsplit("@", 1)[1].lower() not in allowed_domains:
        raise AuthError(ERROR_DOMAIN_NOT_ALLOWED)
    name = next(
        (v.strip() for v in (claims.get("name"), claims.get("preferred_username")) if isinstance(v, str) and v.strip()),
        email,
    )
    picture = claims.get("picture")
    return OidcProfile(
        sub=sub,
        email=email,
        name=name,
        picture_url=picture if isinstance(picture, str) and picture else None,
    )


async def upsert_user(session: AsyncSession, profile: OidcProfile) -> User:
    """Insert the user, or refresh email/name/picture and `last_login_at` of the
    existing one with the same `sub`; commits and returns the row."""
    insert_stmt = insert(User).values(
        sub=profile.sub, email=profile.email, name=profile.name, picture_url=profile.picture_url
    )
    statement = insert_stmt.on_conflict_do_update(
        index_elements=[User.sub],
        set_={
            "email": insert_stmt.excluded.email,
            "name": insert_stmt.excluded.name,
            "picture_url": insert_stmt.excluded.picture_url,
            "last_login_at": func.now(),
        },
    ).returning(User)
    user = (await session.execute(statement)).scalar_one()
    await session.commit()
    return user
