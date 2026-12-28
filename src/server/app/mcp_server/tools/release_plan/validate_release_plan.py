"""The `validate_release_plan` MCP tool: the offline check of the agent's
decisions."""

from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from app.mcp_server.shared.arguments import CONNECTION_PROPERTIES
from app.mcp_server.shared.errors import guarded
from app.mcp_server.shared.release_plan.decisions import CONNECTION_FIELDS, parse_decisions
from app.mcp_server.shared.release_plan.hydration import (
    DECISION_ARGUMENTS,
    _advertise_decision_schema,
    _raw_decisions,
)

ARGUMENTS = (*CONNECTION_FIELDS, *DECISION_ARGUMENTS)

VALIDATE_DESCRIPTION = (
    "Check your decisions for a Release Plan offline, without calling Azure DevOps and without storing "
    "anything. Takes the same decisions as create_release_plan (projectName, scopeType, scopePath, mode, "
    "milestones, flags, epicOrder, assignments). Returns {valid: true} or {valid: false, errors} listing every "
    "problem at once: structure, duplicate milestone or flag ids, flag and assignment references to "
    "milestones, flags outside `sprints` mode, repeated epicOrder entries. There is no PAT "
    "argument, and the saved project name is not looked up here. Epic and "
    "Feature ids can only be checked against the backlog, so unknown ids are reported by "
    "create_release_plan and update_release_plan, not here. The format is the input schema, also "
    "returned by get_release_plan_schema."
)

_READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

# The decision arguments are declared `Any` and advertised with the schema of
# `PlanDecisions`, so the SDK never rejects a malformed one itself:
# `parse_decisions` reports every error at once.
_MODE = Field(description='"releases" (default) or "sprints"; flags need "sprints".')
_MILESTONES = Field(description="Board rows in order: [{id, name, date?, color?}].")
_FLAGS = Field(description='Milestone flags [{id?, name?, date?, afterMsId}], "sprints" mode only; default none.')
_EPIC_ORDER = Field(description='Epic ids in board-column order, left to right; "no-epic" is the Features without an Epic.')
_ASSIGNMENTS = Field(description="{featureId: milestoneId | null}; Features not listed are Unplanned.")


@guarded()
async def validate_release_plan(
    projectName: Annotated[Any, Field(description=CONNECTION_PROPERTIES["projectName"]["description"])],
    scopeType: Annotated[Any, Field(description=CONNECTION_PROPERTIES["scopeType"]["description"])],
    scopePath: Annotated[Any, Field(description=CONNECTION_PROPERTIES["scopePath"]["description"])],
    milestones: Annotated[Any, _MILESTONES],
    epicOrder: Annotated[Any, _EPIC_ORDER],
    assignments: Annotated[Any, _ASSIGNMENTS],
    mode: Annotated[Any, _MODE] = "releases",
    flags: Annotated[Any, _FLAGS] = None,
) -> dict[str, Any]:
    raw = _raw_decisions(projectName, scopeType, scopePath, mode, milestones, flags, epicOrder, assignments)
    result = parse_decisions(raw, with_connection=True)
    if result.errors:
        return {"valid": False, "errors": result.errors}
    return {"valid": True}


def register(server: MCPServer) -> None:
    """Register `validate_release_plan` on `server`."""
    server.add_tool(validate_release_plan, description=VALIDATE_DESCRIPTION, annotations=_READ_ONLY)
    _advertise_decision_schema(server, "validate_release_plan", ARGUMENTS)
