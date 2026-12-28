"""Per-user Azure DevOps credentials (plans/oauth-authentication.md, Phase 3):
the PAT is Fernet-encrypted with `PAT_ENCRYPTION_KEY` before it is stored and
is never returned, logged or put in an error message.

A credential is identified by the canonical project URL from
`parse_project_url` (host lower-cased, no trailing slash, query and fragment
dropped). URLs are compared case-insensitively, since Azure DevOps project
names are, so `.../Alpha` and `.../alpha/` are the same project.
"""

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, is_valid_fernet_key
from app.core.models import AdoCredential

KEY_NOT_CONFIGURED = "Stored credentials are unavailable: PAT_ENCRYPTION_KEY is not configured correctly on the server."
STORED_PAT_UNREADABLE = "The saved Personal Access Token cannot be read. Enter it again in Settings."


class CredentialsUnavailableError(Exception):
    """`PAT_ENCRYPTION_KEY` is missing or invalid, so no PAT can be stored or read."""


class StoredPatUnreadableError(Exception):
    """A stored PAT does not decrypt with the current key (e.g. the key was rotated)."""


def _fernet(settings: Settings) -> Fernet:
    key = settings.pat_encryption_key
    if not key or not is_valid_fernet_key(key):
        raise CredentialsUnavailableError(KEY_NOT_CONFIGURED)
    return Fernet(key.encode("ascii"))


def decrypt_pat(settings: Settings, token: str) -> str:
    """The PAT inside a stored Fernet token.

    Raises:
        CredentialsUnavailableError: the encryption key is missing or invalid.
        StoredPatUnreadableError: the token was not made with the current key.
    """
    try:
        return _fernet(settings).decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeError):
        raise StoredPatUnreadableError(STORED_PAT_UNREADABLE) from None


async def list_credentials(session: AsyncSession, user_id: int) -> list[AdoCredential]:
    """The user's credentials, ordered by project name then id."""
    result = await session.execute(
        select(AdoCredential)
        .where(AdoCredential.user_id == user_id)
        .order_by(func.lower(AdoCredential.project_name), AdoCredential.id)
    )
    return list(result.scalars())


async def find_pat(session: AsyncSession, settings: Settings, user_id: int, project_url: str) -> str | None:
    """The decrypted PAT the user saved for the canonical `project_url`, or None.

    Raises:
        CredentialsUnavailableError: the encryption key is missing or invalid.
        StoredPatUnreadableError: the stored token does not decrypt.
    """
    result = await session.execute(
        select(AdoCredential.pat_encrypted)
        .where(AdoCredential.user_id == user_id, func.lower(AdoCredential.project_url) == project_url.lower())
        .limit(1)
    )
    token = result.scalar_one_or_none()
    return None if token is None else decrypt_pat(settings, token)
