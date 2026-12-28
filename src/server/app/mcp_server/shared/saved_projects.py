"""Saved Azure DevOps projects for the MCP tools (specs/mcp_server.md). The
tools take a project *name*; the connection (project URL, source) and the PAT
come from the signed-in user's saved credentials (`AdoCredential`). The PAT is
a `SecretStr` until the Azure DevOps client is built and is never logged,
stored or returned."""

from collections.abc import Iterable
from dataclasses import dataclass

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ado.url import AdoUrlError, parse_project_url
from app.core.config import Settings, get_settings
from app.core.credentials import (
    CredentialsUnavailableError,
    StoredPatUnreadableError,
    decrypt_pat,
    list_credentials,
)
from app.mcp_server.shared import deps

AUTH_REQUIRED = (
    "Saved Azure DevOps projects need a signed-in user, but authentication is disabled on this server. "
    "Enable authentication and add the project in Settings."
)

NO_SAVED_PROJECTS = (
    "No Azure DevOps projects are saved for your account. Add the project and its Personal Access Token "
    "in Settings, then try again."
)


class ProjectNotSavedError(Exception):
    """The user has no saved credential for the requested project. The message
    lists the project names the user did save (or says there are none)."""


@dataclass(frozen=True)
class ResolvedProject:
    """A saved project ready to call Azure DevOps with: the canonical URL, the
    source derived from it and the PAT (a `SecretStr`, never printed)."""

    project_url: str
    source: str
    pat: SecretStr


def source_for_url(project_url: str, allowed_hosts: Iterable[str]) -> str:
    """`cloud` when `parse_project_url("cloud", ...)` accepts the saved URL,
    else `onprem` (the source is not stored with a credential; this mirrors
    `canonical_project_url`)."""
    try:
        parse_project_url("cloud", project_url, allowed_hosts)
    except AdoUrlError:
        return "onprem"
    return "cloud"


def not_saved_message(saved_names: Iterable[str], subject: str) -> str:
    """The error for a project the user has not saved: `subject` says which
    project, followed by the saved names (or NO_SAVED_PROJECTS)."""
    names = list(saved_names)
    if not names:
        return f"{subject} {NO_SAVED_PROJECTS}"
    listed = ", ".join(f"'{name}'" for name in names)
    return f"{subject} Your saved projects: {listed}."


async def resolve_project(
    session: AsyncSession, settings: Settings, user_id: int, project_name: str
) -> ResolvedProject:
    """The user's saved credential for `project_name` (case-insensitive,
    trimmed). When several saved credentials share the name, the first in
    `list_credentials` order (name, then id) is used.

    Raises:
        ProjectNotSavedError: no match; lists the user's saved project names.
        CredentialsUnavailableError / StoredPatUnreadableError: see `decrypt_pat`.
    """
    rows = await list_credentials(session, user_id)
    wanted = project_name.strip().lower()
    row = next((r for r in rows if r.project_name.strip().lower() == wanted), None)
    if row is None:
        raise ProjectNotSavedError(
            not_saved_message((r.project_name for r in rows), f"Azure DevOps project '{project_name.strip()}' is not saved.")
        )
    pat = decrypt_pat(settings, row.pat_encrypted)
    return ResolvedProject(row.project_url, source_for_url(row.project_url, settings.ado_allowed_hosts), SecretStr(pat))


def _user_id() -> int:
    user_id = deps.current_user_id()
    if user_id is None:
        raise ToolError(AUTH_REQUIRED)
    return user_id


async def resolve_connection(project_name: str, scope_type: str, scope_path: str) -> tuple[dict[str, str], SecretStr]:
    """The `{source, projectUrl, scopeType, scopePath}` connection of the saved
    project called `project_name` (case-insensitive) and its PAT.

    Raises:
        ToolError: no signed-in user, project not saved (listing the saved
            names) or the stored PAT unusable.
    """
    user_id = _user_id()
    try:
        async with deps.db_session() as session:
            resolved = await resolve_project(session, get_settings(), user_id, project_name)
    except (ProjectNotSavedError, CredentialsUnavailableError, StoredPatUnreadableError) as exc:
        raise ToolError(str(exc)) from None
    connection = {
        "source": resolved.source,
        "projectUrl": resolved.project_url,
        "scopeType": scope_type,
        "scopePath": scope_path,
    }
    return connection, resolved.pat
