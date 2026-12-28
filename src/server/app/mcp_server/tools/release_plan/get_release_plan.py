"""The `get_release_plan` MCP tool."""

from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from app.core import plans
from app.mcp_server.shared import deps
from app.mcp_server.shared.errors import guarded
from app.mcp_server.shared.release_plan.results import PlanDetail, _board_url, _not_found

GET_DESCRIPTION = (
    "Read one stored Release Plan: its `id`, name, project and the full board in `state`, plus the "
    "`boardUrl` where a person opens it. Use it before update_release_plan to start from the "
    "current board. The `id` is an internal handle (the `planId` of this and update_release_plan): "
    "never show it to the user; refer to the plan by name and project and give the `boardUrl`."
)

_READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


@guarded()
async def get_release_plan(planId: int) -> dict[str, Any]:
    async with deps.db_session() as session:
        plan = await plans.get_plan(session, planId, deps.current_user_id())
    if plan is None:
        raise _not_found(planId)
    result = PlanDetail.model_validate(plan, from_attributes=True).model_dump(by_alias=True, mode="json")
    return {**result, "boardUrl": _board_url(plan.id)}


def register(server: MCPServer) -> None:
    """Register `get_release_plan` on `server`."""
    server.add_tool(get_release_plan, description=GET_DESCRIPTION, annotations=_READ_ONLY)
