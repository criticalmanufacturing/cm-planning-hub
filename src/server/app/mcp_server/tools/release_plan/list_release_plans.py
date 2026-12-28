"""The `list_release_plans` MCP tool."""

from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from app.core import plans
from app.core.plans import PLAN_PAGE_SIZE
from app.mcp_server.shared import deps
from app.mcp_server.shared.errors import guarded
from app.mcp_server.shared.release_plan.results import _summary_result

PAGE_INVALID = "Page must be 1 or greater."

LIST_DESCRIPTION = (
    "List the stored Release Plans, most recently updated first, "
    f"{PLAN_PAGE_SIZE} per page. Returns {{items, total, page, pageSize}}; each item carries the plan's "
    "`id`, name, project and `boardUrl`, but no board. The `id` is an internal handle used only as "
    "`planId` for get_release_plan / update_release_plan: never show it to the user. Refer to plans "
    "by name and project, and give the `boardUrl` when pointing the user to a plan."
)

_READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


@guarded()
async def list_release_plans(page: int = 1) -> dict[str, Any]:
    if page < 1:
        raise ToolError(PAGE_INVALID)
    async with deps.db_session() as session:
        items, total = await plans.list_plans(session, page, deps.current_user_id())
    return {
        "items": [_summary_result(item) for item in items],
        "total": total,
        "page": page,
        "pageSize": PLAN_PAGE_SIZE,
    }


def register(server: MCPServer) -> None:
    """Register `list_release_plans` on `server`."""
    server.add_tool(list_release_plans, description=LIST_DESCRIPTION, annotations=_READ_ONLY)
