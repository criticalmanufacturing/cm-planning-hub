"""`POST /api/ado/backlog`."""

from typing import Literal

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.features.ado.schemas import AdoConnectRequest, AdoProjectInfo
from app.api.shared.ado.connection import get_ado_http_client, resolve_pat
from app.api.shared.ado.errors import ERROR_RESPONSES, _credential_error, _errors
from app.api.shared.auth.dependencies import require_user
from app.api.shared.request_body import _read_json_object, _request_body
from app.core.ado.backlog import fetch_backlog, scope_field_errors
from app.core.ado.client import UNEXPECTED_RESPONSE, AdoError
from app.core.ado.http import ado_client
from app.core.ado.url import AdoUrlError, connection_field_errors
from app.core.config import Settings, get_settings
from app.core.credentials import CredentialsUnavailableError, StoredPatUnreadableError
from app.core.db import get_session

AdoScopeType = Literal["area", "iteration"]


class AdoBacklogRequest(AdoConnectRequest):
    """The common part plus the chosen Area or Iteration path, in the
    normalized node path form (e.g. `Proj\\Team A`)."""

    scope_type: AdoScopeType = Field(alias="scopeType")
    scope_path: str = Field(alias="scopePath")


class AdoWorkItem(BaseModel):
    """An Epic or Feature, normalized as described in the API contract."""

    model_config = ConfigDict(populate_by_name=True)

    id: int
    type: str
    title: str
    state: str
    description: str
    size: str
    iteration_path: str = Field(alias="iterationPath")
    parent_id: int | None = Field(alias="parentId")


class AdoIteration(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    path: str
    finish_date: str = Field(alias="finishDate")


class AdoBacklogResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    project: AdoProjectInfo
    project_url: str = Field(alias="projectUrl")
    scope: str
    fetched_at: str = Field(alias="fetchedAt")
    work_items: list[AdoWorkItem] = Field(alias="workItems")
    iterations: list[AdoIteration]
    warnings: list[str]


async def backlog(
    request: Request,
    settings: Settings = Depends(get_settings),
    http: httpx.AsyncClient = Depends(get_ado_http_client),
    session: AsyncSession = Depends(get_session),
    user_id: int | None = Depends(require_user),
):
    """JSON `{source, projectUrl, pat?, scopeType, scopePath}`: the Epics and
    Features under the chosen Area or Iteration path, plus the iterations.

    Validated like `connect` (same messages, all failing fields together),
    plus "Choose an Area path or an Iteration path." for a missing/invalid
    `scopeType` or a blank `scopePath`.
    """
    data = await _read_json_object(request)
    errors = connection_field_errors(data, pat_required=False) + scope_field_errors(data)
    if errors:
        return _errors(errors)
    payload = AdoBacklogRequest.model_validate(data)

    try:
        pat = await resolve_pat(payload, settings, session, user_id)
        project, client = ado_client(payload, settings, http, pat)
        return await fetch_backlog(
            client, project, payload.scope_type, payload.scope_path, settings.ado_description_max_chars
        )
    except (AdoUrlError, AdoError) as exc:
        return _errors([str(exc)])
    except (CredentialsUnavailableError, StoredPatUnreadableError) as exc:
        return _credential_error(exc)
    except (UnicodeError, RecursionError):
        return _errors([UNEXPECTED_RESPONSE])


def register(router: APIRouter) -> None:
    """Add `POST /backlog` to `router`."""
    router.post(
        "/backlog",
        response_model=AdoBacklogResponse,
        responses=ERROR_RESPONSES,
        openapi_extra=_request_body(AdoBacklogRequest),
    )(backlog)
