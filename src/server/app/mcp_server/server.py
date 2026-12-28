"""The Release Plan MCP server (specs/mcp_server.md, plans/release-plan-mcp-server.md).

Streamable HTTP, stateless and answering with plain JSON, so any replica can
serve any request. Served by `app.main` at exactly `/api/mcp`.
"""

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette

from app.core.config import Settings
from app.mcp_server.tools.ado import ado_fetch_backlog
from app.mcp_server.tools.release_plan import (
    create_release_plan,
    get_release_plan,
    get_release_plan_schema,
    list_release_plans,
    update_release_plan,
    validate_release_plan,
)

MCP_PATH = "/api/mcp"
# Request bodies are small now (the agent sends only its decisions), but the
# limit stays at 6 MiB: tests/test_mcp_server.py exercises it, and it is above
# the SDK default of 4 MiB and PLAN_STATE_MAX_BYTES (5 MiB).
MAX_REQUEST_BODY_BYTES = 6 * 1024 * 1024

INSTRUCTIONS = (
    "Build and store Release Plan boards from an Azure DevOps backlog. Read it with ado_fetch_backlog, "
    "then send only your decisions (milestones, flags, Epic order, Feature to milestone) to "
    "create_release_plan or update_release_plan, which fill in the rest from Azure DevOps. Check them "
    "with validate_release_plan; their schema is get_release_plan_schema."
)


def transport_security(settings: Settings) -> TransportSecuritySettings:
    """DNS-rebinding protection for the deployed host. Origins are the
    `http://` and `https://` forms of each allowed host."""
    origins = [f"{scheme}://{host}" for host in settings.mcp_allowed_hosts for scheme in ("http", "https")]
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=list(settings.mcp_allowed_hosts),
        allowed_origins=origins,
    )


def create_mcp_server() -> MCPServer:
    """A new server instance with the tools registered."""
    server = MCPServer("Planning Hub Release Plan", instructions=INSTRUCTIONS)
    list_release_plans.register(server)
    get_release_plan.register(server)
    get_release_plan_schema.register(server)
    validate_release_plan.register(server)
    create_release_plan.register(server)
    update_release_plan.register(server)
    ado_fetch_backlog.register(server)
    return server


def create_mcp_app(settings: Settings, server: MCPServer | None = None) -> Starlette:
    """The ASGI app for `server` (a new one by default). Its session manager
    can run only once, so build a new app for each application lifespan."""
    return (server or create_mcp_server()).streamable_http_app(
        streamable_http_path=MCP_PATH,
        json_response=True,
        stateless_http=True,
        max_request_body_size=MAX_REQUEST_BODY_BYTES,
        transport_security=transport_security(settings),
    )
