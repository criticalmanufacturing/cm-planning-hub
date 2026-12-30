"""`POST /api/ado/sprint-history`.

Azure DevOps read for the Monte Carlo tool: the resolved User Stories and
Bugs under one or more Iteration paths, normalized into the rows /api/validate
turns into a sprint summary. Reuses the Release Plan ADO helpers (`app.core.ado.backlog`)
for the connection, path matching, field checks, WIQL and batch fetching."""

import math
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import httpx
import pandas as pd
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.features.ado.schemas import AdoConnectRequest, AdoProjectInfo
from app.api.shared.ado.connection import get_ado_http_client, resolve_pat
from app.api.shared.ado.errors import ERROR_RESPONSES, _credential_error, _errors
from app.api.shared.auth.dependencies import require_user
from app.api.shared.request_body import _read_json_object, _request_body
from app.api.shared.work_item_states import COMPLETED_STATES
from app.core.ado.backlog import (
    CAP_REACHED,
    WIQL_TOP,
    connect,
    fetch_items,
    field_exists,
    find_path,
    is_id,
    query_ids,
    utf8_text,
)
from app.core.ado.client import UNEXPECTED_RESPONSE, AdoClient, AdoError, is_utf8_text
from app.core.ado.http import ado_client
from app.core.ado.url import AdoProject, AdoUrlError, connection_field_errors
from app.core.config import Settings, get_settings
from app.core.credentials import CredentialsUnavailableError, StoredPatUnreadableError
from app.core.db import get_session


class AdoSprintHistoryRequest(AdoConnectRequest):
    """The common part plus the chosen Iteration paths, in the normalized node
    path form (e.g. `Proj\\Phase 1`)."""

    iteration_paths: list[str] = Field(alias="iterationPaths")


class AdoSprintHistoryItem(BaseModel):
    """A resolved User Story or Bug, normalized as described in the API
    contract. `resolvedDate` is UTC `YYYY-MM-DDTHH:MM:SSZ`; `storyPoints` is
    kept as ADO returns it (int or float), 0 when missing."""

    model_config = ConfigDict(populate_by_name=True)

    id: int
    type: str
    title: str
    state: str
    iteration_path: str = Field(alias="iterationPath")
    resolved_date: str = Field(alias="resolvedDate")
    story_points: int | float = Field(alias="storyPoints")


class AdoSprintHistoryResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    project: AdoProjectInfo
    project_url: str = Field(alias="projectUrl")
    iteration_paths: list[str] = Field(alias="iterationPaths")
    fetched_at: str = Field(alias="fetchedAt")
    work_items: list[AdoSprintHistoryItem] = Field(alias="workItems")
    warnings: list[str]


STORY_POINTS_FIELD = "Microsoft.VSTS.Scheduling.StoryPoints"
RESOLVED_DATE_FIELD = "Microsoft.VSTS.Common.ResolvedDate"
CLOSED_DATE_FIELD = "Microsoft.VSTS.Common.ClosedDate"
CHANGED_DATE_FIELD = "System.ChangedDate"
SPRINT_HISTORY_FIELDS = (
    "System.Id",
    "System.WorkItemType",
    "System.Title",
    "System.State",
    "System.IterationPath",
    CHANGED_DATE_FIELD,
)
# Date fields in fallback order for `resolvedDate`.
DATE_FIELDS = (RESOLVED_DATE_FIELD, CLOSED_DATE_FIELD, CHANGED_DATE_FIELD)
SPRINT_HISTORY_TYPES = ("User Story", "Bug")

MAX_ITERATION_PATHS = 20
ITERATION_PATH_REQUIRED = "Choose an Iteration path."
TOO_MANY_ITERATION_PATHS = f"Choose at most {MAX_ITERATION_PATHS} Iteration paths."
STORY_POINTS_FIELD_MISSING = f"The field {STORY_POINTS_FIELD} does not exist in this project; story points are 0."


def iteration_path_errors(data: Mapping[str, Any]) -> list[str]:
    """The sprint history request's own check: `iterationPaths` must be a list
    of 1 to MAX_ITERATION_PATHS non-blank strings."""
    paths = data.get("iterationPaths")
    if not isinstance(paths, list) or not paths or not all(isinstance(p, str) and p.strip() for p in paths):
        return [ITERATION_PATH_REQUIRED]
    if len(paths) > MAX_ITERATION_PATHS:
        return [TOO_MANY_ITERATION_PATHS]
    return []


def no_items_message(path: str) -> str:
    return f"No resolved User Stories or Bugs were found under Iteration path: {path}."


def resolve_paths(tree: dict, wanted: list[str]) -> list[str]:
    """The tree's spelling of each path in `wanted` (trimmed, case-insensitive),
    in request order and without repeats.

    Raises:
        AdoError: "Unknown Iteration path: …" naming every path outside the tree.
    """
    found: dict[str, str] = {}
    unknown: dict[str, str] = {}
    for raw in wanted:
        name = raw.strip()
        path = find_path(tree, name)
        if path is None:
            unknown.setdefault(name.casefold(), name)
        else:
            found.setdefault(path.casefold(), path)
    if unknown:
        raise AdoError(f"Unknown Iteration path: {', '.join(unknown.values())}.")
    return list(found.values())


def empty_paths(paths: list[str], items: list[dict]) -> list[str]:
    """The `paths` without any item on them or below them (case-insensitive)."""
    iterations = {item["iterationPath"].casefold() for item in items}
    return [
        path
        for path in paths
        if not any(i == path.casefold() or i.startswith(path.casefold() + "\\") for i in iterations)
    ]


def wiql_query(paths: list[str]) -> str:
    """The sprint history WIQL: items under any of
    `paths`, with single quotes doubled."""
    under = " OR ".join("[System.IterationPath] UNDER '{}'".format(p.replace("'", "''")) for p in paths)
    types = ",".join(f"'{t}'" for t in SPRINT_HISTORY_TYPES)
    states = ",".join(f"'{s}'" for s in COMPLETED_STATES)
    return (
        "SELECT [System.Id] FROM WorkItems\n"
        "WHERE [System.TeamProject] = @project\n"
        f"  AND [System.WorkItemType] IN ({types})\n"
        f"  AND [System.State] IN ({states})\n"
        f"  AND ({under})\n"
        "ORDER BY [System.Id]"
    )


async def fetch_sprint_history(client: AdoClient, ado_project: AdoProject, iteration_paths: list[str]) -> dict:
    """Fetch the resolved User Stories and Bugs under any of the Iteration paths.

    Same flow as `fetch_backlog`: `connect` (validates the PAT and gives the
    Iteration tree), the optional field checks, the WIQL query, then
    `workitemsbatch` in chunks. `iteration_paths` are matched case-insensitively
    against the tree (the root included), repeats are dropped and the tree's
    spelling is used from then on. Items are re-filtered on type and COMPLETED_STATES in case ADO
    returns more than the query asked for.

    Returns:
        The `/api/ado/sprint-history` payload (see the API contract): work
        items in ascending id order and any warnings, including one for each
        path without items unless the WIQL cap was reached.

    Raises:
        AdoError: "Unknown Iteration path: …" for paths outside the tree,
            the no-items message when nothing matches any path, UNEXPECTED_RESPONSE
            for a malformed ADO payload, or any error from `connect` / the
            client.
    """
    connection = await connect(client, ado_project)
    project_segment = quote(connection["project"]["name"], safe="")
    paths = resolve_paths(connection["iterations"], iteration_paths)

    warnings: list[str] = []
    fields = list(SPRINT_HISTORY_FIELDS)
    if await field_exists(client, STORY_POINTS_FIELD):
        fields.append(STORY_POINTS_FIELD)
    else:
        warnings.append(STORY_POINTS_FIELD_MISSING)
    for date_field in (RESOLVED_DATE_FIELD, CLOSED_DATE_FIELD):
        if await field_exists(client, date_field):
            fields.append(date_field)

    ids = await query_ids(client, project_segment, wiql_query(paths))
    capped = len(ids) >= WIQL_TOP
    if capped:
        warnings.append(CAP_REACHED)

    items: dict[int, dict] = {}
    fetched = await fetch_items(client, project_segment, list(dict.fromkeys(ids)), fields, normalize_sprint_item)
    for item in fetched:
        if item["type"] in SPRINT_HISTORY_TYPES and item["state"] in COMPLETED_STATES:
            items.setdefault(item["id"], item)
    if not items:
        raise AdoError(no_items_message(", ".join(paths)))
    # A path may be empty only because of the cap, so no warning then.
    if not capped:
        warnings.extend(no_items_message(path) for path in empty_paths(paths, list(items.values())))

    return {
        "project": connection["project"],
        "projectUrl": connection["projectUrl"],
        "iterationPaths": paths,
        "fetchedAt": _utc_now().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "workItems": [items[item_id] for item_id in sorted(items)],
        "warnings": warnings,
    }


def normalize_sprint_item(raw: Any) -> dict | None:
    """One `workitemsbatch` entry → an AdoSprintHistoryItem dict.

    Text fields are handled like `normalize_work_item`. `resolvedDate` is the
    first parseable date of DATE_FIELDS as UTC `YYYY-MM-DDTHH:MM:SSZ`;
    `storyPoints` is the field's number as ADO returns it, 0 when missing or
    not a finite number.

    Returns:
        The item dict, or None for an omitted (null) entry or one without any
        parseable date.

    Raises:
        AdoError: UNEXPECTED_RESPONSE for an entry that is not an object, has
            no `fields` object or no positive integer `id`.
    """
    if raw is None:
        return None
    fields = raw.get("fields") if isinstance(raw, dict) else None
    item_id = raw.get("id") if isinstance(raw, dict) else None
    if not isinstance(fields, dict) or not is_id(item_id):
        raise AdoError(UNEXPECTED_RESPONSE)
    resolved = next((d for d in (utc_iso(fields.get(name)) for name in DATE_FIELDS) if d is not None), None)
    if resolved is None:
        return None
    return {
        "id": item_id,
        "type": utf8_text(fields.get("System.WorkItemType")),
        "title": utf8_text(fields.get("System.Title")),
        "state": utf8_text(fields.get("System.State")),
        "iterationPath": utf8_text(fields.get("System.IterationPath")),
        "resolvedDate": resolved,
        "storyPoints": _story_points(fields.get(STORY_POINTS_FIELD)),
    }


def utc_iso(value: Any) -> str | None:
    """An ISO 8601 date/time string as UTC `YYYY-MM-DDTHH:MM:SSZ` (no offset
    = UTC), or None when it is not one."""
    if not is_utf8_text(value) or not value.strip():
        return None
    try:
        # Nanosecond resolution, as in parse_sprint_history_items: rejects 0001-01-01.
        parsed = pd.to_datetime(value.strip(), utc=True, format="ISO8601").as_unit("ns")
    except (ValueError, TypeError, OverflowError):
        return None
    if pd.isna(parsed):
        return None
    return parsed.strftime("%Y-%m-%dT%H:%M:%SZ")


def _story_points(value: Any) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    if isinstance(value, float) and not math.isfinite(value):
        return 0
    return value


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


async def sprint_history(
    request: Request,
    settings: Settings = Depends(get_settings),
    http: httpx.AsyncClient = Depends(get_ado_http_client),
    session: AsyncSession = Depends(get_session),
    user_id: int | None = Depends(require_user),
):
    """JSON `{source, projectUrl, pat?, iterationPaths}`: the resolved User
    Stories and Bugs under the chosen Iteration paths, the Monte Carlo sprint
    history (its `workItems` are posted to /api/validate as
    `sprint_history_items`).

    Validated like `connect` (same messages, all failing fields together),
    plus the `iteration_path_errors` messages for `iterationPaths`.
    """
    data = await _read_json_object(request)
    errors = connection_field_errors(data, pat_required=False) + iteration_path_errors(data)
    if errors:
        return _errors(errors)
    payload = AdoSprintHistoryRequest.model_validate(data)

    try:
        pat = await resolve_pat(payload, settings, session, user_id)
        project, client = ado_client(payload, settings, http, pat)
        return await fetch_sprint_history(client, project, payload.iteration_paths)
    except (AdoUrlError, AdoError) as exc:
        return _errors([str(exc)])
    except (CredentialsUnavailableError, StoredPatUnreadableError) as exc:
        return _credential_error(exc)
    except (UnicodeError, RecursionError):
        return _errors([UNEXPECTED_RESPONSE])


def register(router: APIRouter) -> None:
    """Add `POST /sprint-history` to `router`."""
    router.post(
        "/sprint-history",
        response_model=AdoSprintHistoryResponse,
        responses=ERROR_RESPONSES,
        openapi_extra=_request_body(AdoSprintHistoryRequest),
    )(sprint_history)
