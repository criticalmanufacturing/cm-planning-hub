"""The `get_release_plan_schema` MCP tool."""

from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from app.mcp_server.shared.errors import guarded
from app.mcp_server.shared.release_plan.decisions import decisions_json_schema

SCHEMA_DESCRIPTION = (
    "Return the JSON Schema of the decisions accepted by validate_release_plan, create_release_plan and "
    "update_release_plan: mode, milestones, flags, epicOrder and assignments (create and validate also take the "
    "flat arguments projectName, scopeType and scopePath, which are not part of this schema). Uniqueness and "
    "references between ids are checked by validate_release_plan, not by the schema."
)

_READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


@guarded()
async def get_release_plan_schema() -> dict[str, Any]:
    return decisions_json_schema()


def register(server: MCPServer) -> None:
    """Register `get_release_plan_schema` on `server`."""
    server.add_tool(get_release_plan_schema, description=SCHEMA_DESCRIPTION, annotations=_READ_ONLY)
