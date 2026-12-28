"""The results of `create_release_plan` and `update_release_plan`: the summary
fields, the stored board in `state` and `boardUrl`, in this order, both in the
text content and in the structured content; and an invalid stored row, which
fails the update before the saved PAT is used. Real tools and plan storage; fake
session, Azure DevOps and saved project."""

import asyncio
import json
from contextlib import asynccontextmanager

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from ado_fakes import FAKE_PAT, PROJECT_NAME, FakeAdo, mock_http_client
from app.core.config import Settings
from app.mcp_server.server import create_mcp_server
from app.mcp_server.shared import deps
from app.mcp_server.shared.errors import UNEXPECTED_ERROR
from fake_session import FakeSession
from mcp_credentials import saved_projects

SETTINGS = Settings(ado_allowed_hosts=("dev.azure.com",), ado_timeout_seconds=5.0, auth_enabled=False)
PROJECT_URL = f"https://dev.azure.com/contoso/{PROJECT_NAME.replace(' ', '%20')}"
KEYS = ["id", "name", "projectType", "projectName", "createdAt", "updatedAt", "state", "boardUrl"]
DECISIONS = {"milestones": [{"id": "m1", "name": "M1"}], "epicOrder": [], "assignments": {}}


def call(session: FakeSession, tool: str, arguments: dict, ado: FakeAdo | None = None):
    @asynccontextmanager
    async def db_session():
        yield session

    @asynccontextmanager
    async def ado_http():
        async with mock_http_client(ado or FakeAdo()) as http:
            yield http

    with saved_projects(SETTINGS, [("Alpha", PROJECT_URL, FAKE_PAT)]):
        with deps.override_providers(session=db_session, ado_client=ado_http):
            return asyncio.run(create_mcp_server().call_tool(tool, arguments))


@pytest.mark.parametrize("tool", ["create_release_plan", "update_release_plan"])
def test_a_stored_board_is_returned_with_its_summary(tool):
    created_in = FakeSession()
    scope = {"projectName": "alpha", "scopeType": "area", "scopePath": PROJECT_NAME}
    result = call(created_in, "create_release_plan", {"name": "Plan", **scope, **DECISIONS})
    session = created_in
    if tool == "update_release_plan":
        row = created_in.added[0]
        session = FakeSession([row], [row])
        result = call(session, tool, {"planId": row.id, **DECISIONS})
    row = created_in.added[0]

    for payload in (json.loads(result.content[0].text), result.structured_content):
        assert list(payload) == KEYS
        assert payload["state"] == row.state


@pytest.mark.parametrize("field,value", [("project_type", "weird"), ("state", [1])])
def test_an_invalid_stored_row_fails_before_the_saved_pat_is_used(field, value):
    created_in = FakeSession()
    scope = {"projectName": "alpha", "scopeType": "area", "scopePath": PROJECT_NAME}
    call(created_in, "create_release_plan", {"name": "Plan", **scope, **DECISIONS})
    row = created_in.added[0]
    setattr(row, field, value)
    session, ado = FakeSession([row]), FakeAdo()

    with pytest.raises(ToolError, match=UNEXPECTED_ERROR):
        call(session, "update_release_plan", {"planId": row.id, **DECISIONS}, ado)

    assert ado.requests == [] and len(session.statements) == 1 and session.commits == 0
