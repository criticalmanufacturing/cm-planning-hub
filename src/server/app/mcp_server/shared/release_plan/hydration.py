"""What the tools that take the agent's decisions share: the decision
arguments and their advertised schema, and building the board from Azure DevOps
(`decisions.build_board`)."""

from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import SecretStr

from app.core.ado.backlog import fetch_backlog, scope_field_errors
from app.core.ado.client import UNEXPECTED_RESPONSE, AdoError
from app.core.ado.http import ado_client
from app.core.ado.url import AdoUrlError, connection_field_errors
from app.core.config import get_settings
from app.mcp_server.shared import deps
from app.mcp_server.shared.ado.connection import AdoConnection
from app.mcp_server.shared.arguments import CONNECTION_PROPERTIES, advertise_schema
from app.mcp_server.shared.errors import _text, error_text
from app.mcp_server.shared.release_plan.board_validation import validate_board
from app.mcp_server.shared.release_plan.decisions import PlanDecisions, build_board, decisions_json_schema

# The decision arguments every tool taking decisions has.
DECISION_ARGUMENTS = ("mode", "milestones", "flags", "epicOrder", "assignments")

_DECISIONS = (
    "You decide only the milestones, the flags (sprints mode), the order of the Epics (`epicOrder`, the "
    "board columns left to right) and which milestone each Feature goes in (`assignments`, Feature id -> "
    "milestone id; Features left out are Unplanned). The server reads the Epics and Features from Azure "
    "DevOps in the same call and fills in titles, states, sizes, iteration paths and descriptions: never "
    "retype them. Read the backlog, descriptions included, with ado_fetch_backlog to decide, and use the "
    "ids it returns. Epics missing from `epicOrder` are appended in ascending id order; `no-epic` is the "
    "column of the Features without an Epic."
)


def _valid_board(state: Any) -> dict[str, Any]:
    """The normalized board.

    Raises:
        ToolError: listing every error of an invalid board.
    """
    result = validate_board(state, get_settings().ado_allowed_hosts)
    if result.errors or result.board is None:
        raise ToolError(error_text(result.errors))
    return result.board


def _raw_decisions(
    project_name: Any, scope_type: Any, scope_path: Any, mode: Any, milestones: Any, flags: Any, epic_order: Any, assignments: Any
) -> dict[str, Any]:
    """The tool arguments as the dict `parse_decisions` takes; an argument
    that is missing (None) is left out, so the model reports it as required or
    applies its default."""
    raw = {
        "projectName": project_name, "scopeType": scope_type, "scopePath": scope_path,
        "mode": mode, "milestones": milestones,
        "flags": flags, "epicOrder": epic_order, "assignments": assignments,
    }
    return {key: value for key, value in raw.items() if value is not None}


async def _hydrated_board(
    name: str, pat: SecretStr, connection: dict[str, str], decisions: PlanDecisions
) -> dict[str, Any]:
    """Fetch the backlog from Azure DevOps and build the normalized board.

    Raises:
        ToolError: for a bad connection field, an Azure DevOps failure, ids
            not in the backlog or a board that fails validation.
    """
    errors = connection_field_errors(connection, pat_required=False) + scope_field_errors(connection)
    if errors:
        raise ToolError("\n".join(errors))
    payload = AdoConnection.model_validate(connection)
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
    board, build_errors = build_board(backlog, name, decisions, connection)
    if build_errors or board is None:
        raise ToolError(error_text(build_errors))
    return _valid_board(board)


def _advertise_decision_schema(
    server: MCPServer,
    tool_name: str,
    arguments: tuple[str, ...],
    extras: dict[str, dict[str, Any]] | None = None,
    first: list[str] | None = None,
) -> None:
    """Publish the schema of `PlanDecisions` for each decision argument of
    `tool_name`, after its `extras`; `first` are the required ones among those.
    The shared `$defs` move to the root of the tool schema, where the
    `#/$defs/...` references resolve."""
    schema = decisions_json_schema()
    defs = schema.get("$defs", {})
    properties = schema["properties"]
    properties.update(CONNECTION_PROPERTIES)
    shared = {argument: dict(properties[argument]) for argument in arguments}
    required = (first or []) + [a for a in arguments if a not in ("mode", "flags")]
    advertise_schema(server, tool_name, {**(extras or {}), **shared}, required, defs)
