"""`POST /api/ado/connect`."""

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.features.ado.schemas import AdoConnectRequest, AdoProjectInfo
from app.api.shared.ado.connection import get_ado_http_client, resolve_pat
from app.api.shared.ado.errors import ERROR_RESPONSES, _credential_error, _errors
from app.api.shared.auth.dependencies import require_user
from app.api.shared.request_body import _read_json_object, _request_body
from app.core.ado.backlog import connect as ado_connect
from app.core.ado.client import UNEXPECTED_RESPONSE, AdoError
from app.core.ado.http import ado_client
from app.core.ado.url import AdoUrlError, connection_field_errors
from app.core.config import Settings, get_settings
from app.core.credentials import CredentialsUnavailableError, StoredPatUnreadableError
from app.core.db import get_session


class AdoTreeNode(BaseModel):
    """An Area or Iteration classification node with its normalized path.
    `finishDate` (`YYYY-MM-DD` or "") is only set on Iteration nodes."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    path: str
    finish_date: str | None = Field(default=None, alias="finishDate")
    children: list["AdoTreeNode"] = []


class AdoConnectResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    project: AdoProjectInfo
    project_url: str = Field(alias="projectUrl")
    areas: AdoTreeNode
    iterations: AdoTreeNode


async def connect(
    request: Request,
    settings: Settings = Depends(get_settings),
    http: httpx.AsyncClient = Depends(get_ado_http_client),
    session: AsyncSession = Depends(get_session),
    user_id: int | None = Depends(require_user),
):
    """JSON `{source, projectUrl, pat?}`: validates the URL and the PAT and
    returns the project with its Area and Iteration trees.

    `pat` is optional: when absent or blank the signed-in user's saved PAT for
    the project's canonical URL is used (see `resolve_pat`); a PAT in the
    request always wins. With neither, the answer is a 422.

    The body is read manually rather than as a Pydantic body param so
    missing/blank fields produce the API contract's messages (all failing
    fields together) instead of FastAPI's own 422. A URL whose host is not
    on the allowlist is rejected before any request to Azure DevOps, as is
    input that can never be valid: a URL that is not UTF-8 encodable gets the
    shape message for the source, a PAT that is not UTF-8 encodable or has
    control characters gets the PAT-rejected message (see `AdoClient`). Any
    UnicodeError / RecursionError that still escapes the services is a 422
    "unexpected response", never a 500.
    """
    data = await _read_json_object(request)
    errors = connection_field_errors(data, pat_required=False)
    if errors:
        return _errors(errors)
    payload = AdoConnectRequest.model_validate(data)

    try:
        pat = await resolve_pat(payload, settings, session, user_id)
        project, client = ado_client(payload, settings, http, pat)
        return await ado_connect(client, project)
    except (AdoUrlError, AdoError) as exc:
        return _errors([str(exc)])
    except (CredentialsUnavailableError, StoredPatUnreadableError) as exc:
        return _credential_error(exc)
    except (UnicodeError, RecursionError):
        return _errors([UNEXPECTED_RESPONSE])


def register(router: APIRouter) -> None:
    """Add `POST /connect` to `router`."""
    router.post(
        "/connect",
        response_model=AdoConnectResponse,
        response_model_exclude_none=True,
        responses=ERROR_RESPONSES,
        openapi_extra=_request_body(AdoConnectRequest),
    )(connect)
