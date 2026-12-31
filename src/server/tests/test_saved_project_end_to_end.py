"""A project saved through `POST /api/settings/ado-credentials` is what both
`POST /api/ado/backlog` (without a PAT) and the `ado_fetch_backlog` MCP tool
use: same PAT sent to Azure DevOps, same result, PAT never returned or logged.
Fake session and Azure DevOps, real routes, tool and encryption."""

import asyncio
import base64
import json
import logging
from contextlib import asynccontextmanager

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from ado_fakes import FAKE_PAT, PROJECT_NAME, FakeAdo, mock_http_client
from app.api.shared.ado.connection import get_ado_http_client
from app.api.shared.auth.dependencies import require_user
from app.core.ado import backlog as core_backlog
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.main import create_app
from app.mcp_server.server import create_mcp_server
from app.mcp_server.shared import deps, saved_projects
from fake_session import FakeSession

SETTINGS = Settings(
    ado_allowed_hosts=("dev.azure.com",),
    ado_timeout_seconds=5.0,
    pat_encryption_key=Fernet.generate_key().decode(),
)
PROJECT_URL = f"https://dev.azure.com/contoso/{PROJECT_NAME.replace(' ', '%20')}"
SCOPE = {"scopeType": "area", "scopePath": PROJECT_NAME}
AUTHORIZATION = "Basic " + base64.b64encode(f":{FAKE_PAT}".encode()).decode()


def test_a_saved_project_serves_the_rest_backlog_and_the_mcp_tool_alike(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(core_backlog, "_utc_now", lambda: core_backlog.datetime(2026, 1, 2, tzinfo=core_backlog.timezone.utc))
    monkeypatch.setattr(saved_projects, "get_settings", lambda: SETTINGS)
    monkeypatch.setattr("app.mcp_server.tools.ado.ado_fetch_backlog.get_settings", lambda: SETTINGS)
    rest_ado, mcp_ado = FakeAdo(), FakeAdo()
    session = FakeSession()

    app = create_app(SETTINGS)

    async def session_override():
        yield session

    async def rest_http():
        async with mock_http_client(rest_ado) as http:
            yield http

    app.dependency_overrides[get_settings] = lambda: SETTINGS
    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[require_user] = lambda: 1
    app.dependency_overrides[get_ado_http_client] = rest_http
    client = TestClient(app, headers={"X-Requested-With": "planning-hub"})

    created = client.post(
        "/api/settings/ado-credentials",
        json={"projectName": "Plant", "projectUrl": PROJECT_URL + "/", "pat": FAKE_PAT},
    )
    assert created.status_code == 201, created.text
    row = session.added[0]
    assert FAKE_PAT not in row.pat_encrypted

    session.results = [[row.pat_encrypted]]
    rest = client.post("/api/ado/backlog", json={"source": "cloud", "projectUrl": PROJECT_URL, **SCOPE})
    assert rest.status_code == 200, rest.text

    @asynccontextmanager
    async def mcp_session():
        yield FakeSession([row])

    @asynccontextmanager
    async def mcp_http():
        async with mock_http_client(mcp_ado) as http:
            yield http

    with deps.override_providers(session=mcp_session, ado_client=mcp_http), deps.bind_user(1):
        result = asyncio.run(create_mcp_server().call_tool("ado_fetch_backlog", {"projectName": "plant", **SCOPE}))

    assert json.loads(result.content[0].text) == rest.json()
    for ado in (rest_ado, mcp_ado):
        assert ado.requests and {r.headers["authorization"] for r in ado.requests} == {AUTHORIZATION}
    for text in (created.text, rest.text, result.content[0].text, caplog.text):
        assert FAKE_PAT not in text and row.pat_encrypted not in text
