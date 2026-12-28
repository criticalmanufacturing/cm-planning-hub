"""Validation, encryption and presentation of saved credentials, used by several
settings endpoints (see `app.core.credentials` for what a credential is)."""

from collections.abc import Iterable, Mapping
from typing import Any, TypeVar

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ado.url import AdoUrlError, parse_project_url
from app.core.config import Settings
from app.core.credentials import CredentialsUnavailableError, StoredPatUnreadableError, _fernet, decrypt_pat
from app.core.models import AdoCredential

R = TypeVar("R", bound=BaseModel)

NAME_MAX_CHARS = 200
PAT_MAX_CHARS = 1024
PAT_LAST4_MIN_CHARS = 8
NUL = "\x00"

NAME_REQUIRED = "Project name is required."
NAME_TOO_LONG = f"Project name must be at most {NAME_MAX_CHARS} characters."
NAME_INVALID_CHARS = "Project name contains invalid characters."
URL_REQUIRED = "Enter the Azure DevOps project URL."
PAT_REQUIRED = "Enter a Personal Access Token."
PAT_INVALID = "The Personal Access Token contains invalid characters or is too long."
DUPLICATE_URL = "A Personal Access Token is already saved for this project URL."


def encrypt_pat(settings: Settings, pat: str) -> str:
    """The Fernet token (url-safe text) of `pat`.

    Raises:
        CredentialsUnavailableError: the encryption key is missing or invalid.
    """
    return _fernet(settings).encrypt(pat.encode("utf-8")).decode("ascii")


def canonical_project_url(raw: str, allowed_hosts: Iterable[str]) -> str:
    """The canonical project URL of `raw` for either source (the settings form
    has no source field: the Collaboration Hub shape is tried first, then
    On-Prem, whose canonical form is the same for two-segment URLs).

    Raises:
        AdoUrlError: with the cloud message for cloud-style hosts, else the
            On-Prem one (https, host allowlist and shape rules of
            `parse_project_url`).
    """
    try:
        return parse_project_url("cloud", raw, allowed_hosts).project_url
    except AdoUrlError as cloud_error:
        try:
            return parse_project_url("onprem", raw, allowed_hosts).project_url
        except AdoUrlError as onprem_error:
            host = raw.strip().lower().removeprefix("https://").split("/", 1)[0]
            cloud_style = host == "dev.azure.com" or host.endswith(".visualstudio.com")
            raise (cloud_error if cloud_style else onprem_error) from None


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _encodable(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def credential_field_errors(
    data: Mapping[str, Any], allowed_hosts: Iterable[str], *, pat_required: bool
) -> tuple[list[str], str | None]:
    """The 422 messages of a create/update body, all failing fields together
    (name, URL, PAT), and the canonical project URL when it is valid. A
    non-blank `pat` is always checked; a blank one is an error only when
    `pat_required`."""
    errors: list[str] = []
    name = _text(data.get("projectName"))
    if not name:
        errors.append(NAME_REQUIRED)
    elif len(name) > NAME_MAX_CHARS:
        errors.append(NAME_TOO_LONG)
    elif NUL in name or not _encodable(name):
        errors.append(NAME_INVALID_CHARS)

    canonical: str | None = None
    raw_url = _text(data.get("projectUrl"))
    if not raw_url:
        errors.append(URL_REQUIRED)
    else:
        try:
            canonical = canonical_project_url(raw_url, allowed_hosts)
        except AdoUrlError as exc:
            errors.append(str(exc))

    pat = data.get("pat")
    if _text(pat):
        value = pat.strip()
        if len(value) > PAT_MAX_CHARS or any(ord(c) < 32 or ord(c) == 127 for c in value) or not _encodable(value):
            errors.append(PAT_INVALID)
    elif pat_required:
        errors.append(PAT_REQUIRED)
    return errors, canonical


def pat_last4(settings: Settings, token: str) -> str | None:
    """The last 4 characters of the PAT inside `token`, to help users tell
    their tokens apart. None when the PAT is shorter than 8 characters (short
    tokens are not exposed) or cannot be decrypted (unusable key, rotated key,
    corrupt token); never raises and never logs."""
    try:
        pat = decrypt_pat(settings, token)
    except (CredentialsUnavailableError, StoredPatUnreadableError):
        return None
    return pat[-4:] if len(pat) >= PAT_LAST4_MIN_CHARS else None


def to_response(row: AdoCredential, settings: Settings, response_model: type[R]) -> R:
    """The API view of a row: never the PAT, only that one is saved and its
    last 4 characters (`pat_last4`), as a `response_model`."""
    return response_model(
        id=row.id,
        projectName=row.project_name,
        projectUrl=row.project_url,
        hasPat=True,
        patLast4=pat_last4(settings, row.pat_encrypted),
    )


async def _duplicate_exists(
    session: AsyncSession, user_id: int, project_url: str, *, exclude_id: int | None = None
) -> bool:
    statement = select(AdoCredential.id).where(
        AdoCredential.user_id == user_id, func.lower(AdoCredential.project_url) == project_url.lower()
    )
    if exclude_id is not None:
        statement = statement.where(AdoCredential.id != exclude_id)
    return (await session.execute(statement.limit(1))).first() is not None
