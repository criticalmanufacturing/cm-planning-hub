"""`POST /api/settings/ado-credentials`."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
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
from app.api.shared.settings.errors import ERROR_RESPONSES, _error, _unavailable, _user
from app.core.config import Settings, get_settings
from app.core.credentials import CredentialsUnavailableError
from app.core.db import get_session
from app.core.models import AdoCredential


async def _create_credential(
    session: AsyncSession, settings: Settings, user_id: int, project_name: str, project_url: str, pat: str
) -> AdoCredential | None:
    """Store a credential (`project_url` already canonical, PAT encrypted) and
    commit. None when the user already has one for that project.

    Raises:
        CredentialsUnavailableError: the encryption key is missing or invalid.
    """
    token = encrypt_pat(settings, pat.strip())
    if await _duplicate_exists(session, user_id, project_url):
        return None
    row = AdoCredential(
        user_id=user_id, project_name=project_name.strip(), project_url=project_url, pat_encrypted=token
    )
    session.add(row)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return None
    await session.refresh(row)
    return row


async def create_credential(
    request: Request,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    user_id: int | None = Depends(require_user),
):
    """JSON `{projectName, projectUrl, pat}`. 422 for empty fields, an invalid
    URL or host, or a project URL (compared canonically) already saved."""
    owner = _user(user_id)
    data = await _read_json_object(request)
    errors, canonical = credential_field_errors(data, settings.ado_allowed_hosts, pat_required=True)
    if errors or canonical is None:
        return _error(422, *errors)
    try:
        row = await _create_credential(
            session, settings, owner, data["projectName"], canonical, data["pat"]
        )
    except CredentialsUnavailableError as exc:
        return _unavailable(exc)
    if row is None:
        return _error(422, DUPLICATE_URL)
    return JSONResponse(
        status_code=201, content=to_response(row, settings, AdoCredentialResponse).model_dump(mode="json", by_alias=True)
    )


def register(router: APIRouter) -> None:
    """Add `POST ""` to `router`."""
    router.post(
        "",
        status_code=201,
        response_model=AdoCredentialResponse,
        response_model_by_alias=True,
        responses=ERROR_RESPONSES,
        openapi_extra=_request_body(AdoCredentialRequest),
    )(create_credential)
