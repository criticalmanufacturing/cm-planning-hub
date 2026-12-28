"""`PUT /api/settings/ado-credentials/{credential_id}`."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.features.settings.schemas import AdoCredentialRequest, AdoCredentialResponse
from app.api.shared.auth.dependencies import require_user
from app.api.shared.request_body import _read_json_object, _request_body
from app.api.shared.settings.credentials import (
    DUPLICATE_URL,
    _duplicate_exists,
    credential_field_errors,
    encrypt_pat,
    to_response,
)
from app.api.shared.settings.errors import ERROR_RESPONSES, _error, _not_found, _unavailable, _user
from app.core.config import Settings, get_settings
from app.core.credentials import CredentialsUnavailableError
from app.core.db import get_session
from app.core.models import AdoCredential

PAT_REQUIRED_ON_URL_CHANGE = "Enter the Personal Access Token again: the project URL changed."


async def _get_owned(session: AsyncSession, user_id: int, credential_id: int) -> AdoCredential | None:
    result = await session.execute(
        select(AdoCredential).where(AdoCredential.id == credential_id, AdoCredential.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def get_credential(session: AsyncSession, user_id: int, credential_id: int) -> AdoCredential | None:
    """The user's credential, or None when the id is unknown or belongs to
    someone else (callers answer 404 for both)."""
    if not 1 <= credential_id <= 2**31 - 1:
        return None
    return await _get_owned(session, user_id, credential_id)


async def _update_credential(
    session: AsyncSession,
    settings: Settings,
    row: AdoCredential,
    project_name: str,
    project_url: str,
    pat: str | None,
) -> AdoCredential | None:
    """Change the name, URL and (when `pat` is given) the PAT of an owned row
    and commit. None when the new URL collides with another of the user's
    credentials.

    Raises:
        CredentialsUnavailableError: a new PAT is given and the key is unusable.
    """
    token = encrypt_pat(settings, pat.strip()) if pat else None
    if project_url.lower() != row.project_url.lower() and await _duplicate_exists(
        session, row.user_id, project_url, exclude_id=row.id
    ):
        return None
    row.project_name = project_name.strip()
    row.project_url = project_url
    if token is not None:
        row.pat_encrypted = token
    row.updated_at = func.now()
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return None
    await session.refresh(row)
    return row


async def update_credential(
    credential_id: int,
    request: Request,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    user_id: int | None = Depends(require_user),
):
    """JSON `{projectName, projectUrl, pat?}`. An omitted or blank `pat` keeps
    the stored one, except when the canonical project URL changes: then it is
    required, so a PAT is never silently moved to another project."""
    owner = _user(user_id)
    row = await get_credential(session, owner, credential_id)
    if row is None:
        return _not_found(credential_id)
    data = await _read_json_object(request)
    errors, canonical = credential_field_errors(data, settings.ado_allowed_hosts, pat_required=False)
    new_pat = data.get("pat").strip() if isinstance(data.get("pat"), str) and data["pat"].strip() else None
    if canonical is not None and canonical.lower() != row.project_url.lower() and new_pat is None:
        errors.append(PAT_REQUIRED_ON_URL_CHANGE)
    if errors or canonical is None:
        return _error(422, *errors)
    try:
        updated = await _update_credential(session, settings, row, data["projectName"], canonical, new_pat)
    except CredentialsUnavailableError as exc:
        return _unavailable(exc)
    if updated is None:
        return _error(422, DUPLICATE_URL)
    return to_response(updated, settings, AdoCredentialResponse)


def register(router: APIRouter) -> None:
    """Add `PUT /{credential_id}` to `router`."""
    router.put(
        "/{credential_id}",
        response_model=AdoCredentialResponse,
        response_model_by_alias=True,
        responses=ERROR_RESPONSES,
        openapi_extra=_request_body(AdoCredentialRequest),
    )(update_credential)
