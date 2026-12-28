"""Azure DevOps tool (specs/mcp_server.md, plans/release-plan-mcp-server.md
"Tool contract"). It returns what `POST /api/ado/backlog` returns. It takes no
PAT: the project URL and the PAT come from the user's saved project
(`mcp_server/shared/saved_projects`), and the PAT is never logged, stored or returned."""

from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

from app.core.ado.backlog import fetch_backlog, scope_field_errors
from app.core.ado.client import UNEXPECTED_RESPONSE, AdoError
from app.core.ado.http import ado_client
from app.core.ado.url import AdoUrlError
from app.core.config import get_settings
from app.mcp_server.shared import deps
from app.mcp_server.shared import saved_projects as projects
from app.mcp_server.shared.ado.connection import AdoConnection
from app.mcp_server.shared.arguments import CONNECTION_PROPERTIES, advertise_schema, text_error
from app.mcp_server.shared.errors import _text, guarded

FETCH_DESCRIPTION = (
    "Read the Epics and Features under an Azure DevOps Area or Iteration path, with the project's "
    "iterations. Use it first to get the backlog a Release Plan board is built from. Ask the user "
    "for the name of one of their saved Azure DevOps projects (`projectName`, case-insensitive) and the "
    "scope: never guess them. There is no PAT argument: the server reads the project URL and the PAT "
    "from the user's saved projects, and the error lists the saved names when the project is not found. "
    "The result is the same as POST /api/ado/backlog: {project, projectUrl, scope, fetchedAt, workItems, "
    "iterations, warnings}; descriptions are truncated to a configured length."
)

_READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=True)


class AdoProjectInfo(BaseModel):
    id: str
    name: str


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


# Every argument is an optional `Any` (see `arguments`): the SDK would echo the
# argument values in the error for a missing or malformed one. The real schema
# is advertised by `register`.
@guarded(log_messages=False)
async def ado_fetch_backlog(projectName: Any = None, scopeType: Any = None, scopePath: Any = None) -> dict[str, Any]:
    errors = [
        error
        for argument, value in (("projectName", projectName), ("scopeType", scopeType), ("scopePath", scopePath))
        if (error := text_error(argument, value, required=True))
    ]
    if not errors:
        errors = scope_field_errors({"scopeType": scopeType, "scopePath": scopePath})
        if not projectName.strip():
            errors.append("projectName: is required")
    if errors:
        raise ToolError("\n".join(errors))
    data, pat = await projects.resolve_connection(projectName, scopeType, scopePath)
    payload = AdoConnection.model_validate(data)
    settings = get_settings()
    try:
        async with deps.ado_http() as http:
            project, client = ado_client(payload, settings, http, pat.get_secret_value())
            backlog = await fetch_backlog(
                client, project, payload.scope_type, payload.scope_path, settings.ado_description_max_chars
            )
    except (AdoUrlError, AdoError) as exc:
        raise ToolError(_text(exc)) from None
    except (UnicodeError, RecursionError):
        raise ToolError(UNEXPECTED_RESPONSE) from None
    return AdoBacklogResponse.model_validate(backlog).model_dump(by_alias=True, mode="json")


def register(server: MCPServer) -> None:
    """Register the Azure DevOps tool on `server`."""
    server.add_tool(ado_fetch_backlog, description=FETCH_DESCRIPTION, annotations=_READ_ONLY)
    advertise_schema(server, "ado_fetch_backlog", CONNECTION_PROPERTIES, list(CONNECTION_PROPERTIES))
