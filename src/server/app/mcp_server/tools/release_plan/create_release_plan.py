"""The `create_release_plan` MCP tool. The agent sends only its decisions; the
backlog comes from Azure DevOps and the connection and PAT from the user's saved
project. It takes no PAT, and the saved one is a `SecretStr`, never logged,
stored or returned."""

from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from app.core import plans
from app.mcp_server.shared import deps
from app.mcp_server.shared import saved_projects as projects
from app.mcp_server.shared.errors import error_text, guarded
from app.mcp_server.shared.release_plan.decisions import CONNECTION_FIELDS, parse_decisions
from app.mcp_server.shared.release_plan.hydration import (
    DECISION_ARGUMENTS,
    _DECISIONS,
    _advertise_decision_schema,
    _hydrated_board,
    _raw_decisions,
)
from app.mcp_server.shared.release_plan.names import _name_errors
from app.mcp_server.shared.release_plan.results import _summary_result

ARGUMENTS = (*CONNECTION_FIELDS, *DECISION_ARGUMENTS)

CREATE_DESCRIPTION = (
    "Store a new Release Plan built from an Azure DevOps backlog and return its summary with the "
    "`boardUrl` to give to the user. " + _DECISIONS + " There is no PAT argument: ask the user for the "
    "name of one of their saved Azure DevOps projects (`projectName`, case-insensitive) and the scope (`scopeType`, `scopePath`); the "
    "server reads the project URL and the PAT from the user's saved projects, and the error lists the saved "
    "names when it is not found. The plan's project type and name come from that project and what Azure "
    "DevOps returns, and the board is named `name`. "
    "Nothing is stored when Azure DevOps or the decisions fail; every decision error is listed at once."
)

_WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)

NAME_SCHEMA = {"type": "string", "description": "The plan name shown to users (1-200 characters)."}


@guarded(log_messages=False)
async def create_release_plan(
    name: Any = None,
    projectName: Any = None,
    scopeType: Any = None,
    scopePath: Any = None,
    milestones: Any = None,
    epicOrder: Any = None,
    assignments: Any = None,
    mode: Any = None,
    flags: Any = None,
) -> dict[str, Any]:
    raw = _raw_decisions(projectName, scopeType, scopePath, mode, milestones, flags, epicOrder, assignments)
    parsed = parse_decisions(raw, with_connection=True)
    errors = _name_errors(name, required=True) + parsed.errors
    decisions = parsed.decisions
    if errors or decisions is None or decisions.projectName is None:
        raise ToolError(error_text(errors))
    resolved, pat = await projects.resolve_connection(decisions.projectName, decisions.scopeType, decisions.scopePath)
    board = await _hydrated_board(name.strip(), pat, resolved, decisions)
    source = board["source"]
    async with deps.db_session() as session:
        plan = await plans.create_plan(session, name, source["kind"], source["project"], board, deps.current_user_id())
    return _summary_result(plan)


def register(server: MCPServer) -> None:
    """Register `create_release_plan` on `server`."""
    server.add_tool(create_release_plan, description=CREATE_DESCRIPTION, annotations=_WRITE)
    _advertise_decision_schema(server, "create_release_plan", ARGUMENTS, {"name": NAME_SCHEMA}, ["name"])
