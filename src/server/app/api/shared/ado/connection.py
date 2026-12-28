"""The Azure DevOps HTTP client and saved PAT of the `/api/ado/*` endpoints."""

from collections.abc import AsyncIterator

import httpx
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ado.http import AdoRequest, ado_http_client, request_pat
from app.core.ado.url import parse_project_url
from app.core.config import Settings, get_settings
from app.core.credentials import find_pat


async def get_ado_http_client(settings: Settings = Depends(get_settings)) -> AsyncIterator[httpx.AsyncClient]:
    """One httpx client per request, closed when the response is done. Tests
    override this dependency with a client on an `httpx.MockTransport`."""
    async with ado_http_client(settings) as client:
        yield client


async def resolve_pat(
    payload: AdoRequest, settings: Settings, session: AsyncSession, user_id: int | None
) -> str | None:
    """The saved PAT to use when the request carries none: the session user's
    credential for the project's canonical URL. None when the request has its
    own PAT (it always wins), there is no signed-in user (`AUTH_ENABLED` false)
    or nothing is saved.

    Raises:
        AdoUrlError: the project URL breaks the rules.
        CredentialsUnavailableError / StoredPatUnreadableError: see `find_pat`.
    """
    if request_pat(payload) or user_id is None:
        return None
    project = parse_project_url(payload.source, payload.project_url, settings.ado_allowed_hosts)
    return await find_pat(session, settings, user_id, project.project_url)
