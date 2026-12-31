"""The `update_release_plan` MCP tool. The agent sends only its decisions; the
backlog comes from Azure DevOps through the stored plan's connection. It takes
no PAT: the one the user saved for the plan's project is a `SecretStr`, never
logged, stored or returned."""

from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ado.url import SOURCES
from app.core.config import get_settings
from app.core.credentials import (
    CredentialsUnavailableError,
    StoredPatUnreadableError,
    find_pat,
    list_credentials,
)
from app.core.models import ReleasePlanRow
from app.core.plans import PlanDetailRecord, _detail, _valid_id
from app.mcp_server.shared import deps
from app.mcp_server.shared import saved_projects as projects
from app.mcp_server.shared.errors import error_text, guarded
from app.mcp_server.shared.release_plan.decisions import parse_decisions
from app.mcp_server.shared.release_plan.hydration import (
    DECISION_ARGUMENTS,
    _DECISIONS,
    _advertise_decision_schema,
    _hydrated_board,
    _raw_decisions,
)
from app.mcp_server.shared.release_plan.names import _argument_errors, _name_errors
from app.mcp_server.shared.release_plan.results import PlanDetail, _not_found, _summary_result

UPDATE_DESCRIPTION = (
    "Replace the board of a stored Release Plan (last write wins) and return its summary with the "
    "`boardUrl`. `planId` is the internal `id` from list_release_plans or get_release_plan, never "
    "shown to the user. " + _DECISIONS + " The connection is the stored one, so it is not sent; the plan's "
    "project cannot change. There is no PAT argument: the PAT is the one the user saved for the plan's project, "
    "and the error lists their saved projects when it is missing. The update is a full replace of your decisions and a sync with Azure DevOps: "
    "titles, states, sizes, descriptions and iterations are refreshed and items no longer in scope "
    "disappear. Call get_release_plan first and resend the assignments, milestones and flags you keep, "
    "because Features absent from `assignments` become Unplanned; drop the assignments of Features that left "
    "the backlog (get_release_plan still returns them), and the error listing unknown "
    "Feature ids tells you which. `mode` defaults to `releases` and `flags` to none. A null `name` keeps the stored name. An open board in the browser does not refresh and "
    "its autosave can overwrite this update, so ask the user to close the board in the browser before "
    "updating."
)

_REPLACE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False)

UPDATE_NAME_SCHEMA = {
    "anyOf": [{"type": "string"}, {"type": "null"}],
    "default": None,
    "description": "New plan name; null keeps the stored name.",
}
PLAN_ID_SCHEMA = {"type": "integer", "description": "The internal `id` of the plan (never shown to the user)."}

STORED_CONNECTION_INVALID = (
    "The stored plan has no usable Azure DevOps connection (source, projectUrl, scopeType, scopePath), "
    "so it cannot be updated by an agent."
)


def integer_error(argument: str, value: Any) -> str | None:
    """The error for a missing or non-integer argument."""
    if value is None:
        return f"{argument}: is required"
    if isinstance(value, bool) or not isinstance(value, int):
        return f"{argument}: must be an integer"
    return None


def _stored_connection(stored: PlanDetail) -> dict[str, str]:
    """The `connection` of a stored plan, from its `state.source`.

    Raises:
        ToolError: STORED_CONNECTION_INVALID when it is missing or incomplete.
    """
    source = stored.state.get("source") if isinstance(stored.state, dict) else None
    if not isinstance(source, dict):
        raise ToolError(STORED_CONNECTION_INVALID)
    connection = {
        "source": source.get("kind"),
        "projectUrl": source.get("projectUrl"),
        "scopeType": source.get("scopeType"),
        "scopePath": source.get("scopePath"),
    }
    valid = (
        connection["source"] in SOURCES
        and connection["scopeType"] in ("area", "iteration")
        and all(isinstance(connection[k], str) and connection[k].strip() for k in ("projectUrl", "scopePath"))
    )
    if not valid:
        raise ToolError(STORED_CONNECTION_INVALID)
    return connection


async def pat_for_stored_connection(connection: dict[str, str], stored_project_name: str) -> SecretStr:
    """The PAT the user saved for the stored plan's project URL.

    Raises:
        ToolError: no saved credential for that URL (the
            message names the plan's project and lists the saved ones) or the
            stored PAT unusable.
    """
    user_id = deps.current_user_id()
    settings = get_settings()
    try:
        async with deps.db_session() as session:
            pat = await find_pat(session, settings, user_id, connection["projectUrl"])
            names = [] if pat is not None else [r.project_name for r in await list_credentials(session, user_id)]
    except (CredentialsUnavailableError, StoredPatUnreadableError) as exc:
        raise ToolError(str(exc)) from None
    if pat is None:
        raise ToolError(
            projects.not_saved_message(names, f"The plan's Azure DevOps project '{stored_project_name}' is not saved for you.")
        )
    return SecretStr(pat)


async def _owned_row(session: AsyncSession, plan_id: int, owner_id: int) -> ReleasePlanRow | None:
    """The plan row, or None when the id is unknown or `owner_id` doesn't own it."""
    if not _valid_id(plan_id):
        return None
    result = await session.execute(
        select(ReleasePlanRow).where(ReleasePlanRow.id == plan_id, ReleasePlanRow.owner_id == owner_id)
    )
    return result.scalar_one_or_none()


async def _get_owned_plan(session: AsyncSession, plan_id: int, owner_id: int) -> PlanDetailRecord | None:
    row = await _owned_row(session, plan_id, owner_id)
    return _detail(row) if row else None


async def _update_owned_plan(
    session: AsyncSession, plan_id: int, name: str, state: dict[str, Any], owner_id: int
) -> PlanDetailRecord | None:
    """Replace name and board and set `updated_at = now()`; the project type,
    name and owner never change. Last write wins. None when the id is unknown
    or `owner_id` doesn't own the plan."""
    row = await _owned_row(session, plan_id, owner_id)
    if row is None:
        return None
    row.name = name.strip()
    row.state = state
    row.updated_at = func.now()
    await session.commit()
    await session.refresh(row)
    return _detail(row)


@guarded(log_messages=False)
async def update_release_plan(
    planId: Any = None,
    milestones: Any = None,
    epicOrder: Any = None,
    assignments: Any = None,
    name: Any = None,
    mode: Any = None,
    flags: Any = None,
) -> dict[str, Any]:
    raw = _raw_decisions(None, None, None, mode, milestones, flags, epicOrder, assignments)
    parsed = parse_decisions(raw, with_connection=False)
    errors = (
        _argument_errors(integer_error("planId", planId))
        + _name_errors(name, required=False)
        + parsed.errors
    )
    if errors or parsed.decisions is None:
        raise ToolError(error_text(errors))
    decisions = parsed.decisions
    async with deps.db_session() as session:
        stored = await _get_owned_plan(session, planId, deps.current_user_id())
    if stored is None:
        raise _not_found(planId)
    # An invalid stored row fails here, before the saved PAT is used.
    stored = PlanDetail.model_validate(stored, from_attributes=True)
    connection = _stored_connection(stored)
    pat = await pat_for_stored_connection(connection, stored.project_name)
    final_name = stored.name if name is None else name.strip()
    board = await _hydrated_board(final_name, pat, connection, decisions)
    source = board["source"]
    # `AdoConnectModal` creates a plan with projectName = the backlog's
    # project name, which is also stored as `source.project`.
    if source["kind"] != stored.project_type or source["project"].strip() != stored.project_name:
        raise ToolError(
            f"The plan's project cannot be changed (stored: {stored.project_type} · {stored.project_name})."
        )
    async with deps.db_session() as session:
        updated = await _update_owned_plan(session, planId, final_name, board, deps.current_user_id())
    if updated is None:
        raise _not_found(planId)
    return _summary_result(updated)


def register(server: MCPServer) -> None:
    """Register `update_release_plan` on `server`."""
    server.add_tool(update_release_plan, description=UPDATE_DESCRIPTION, annotations=_REPLACE)
    _advertise_decision_schema(
        server,
        "update_release_plan",
        DECISION_ARGUMENTS,
        {"planId": PLAN_ID_SCHEMA, "name": UPDATE_NAME_SCHEMA},
        ["planId"],
    )
