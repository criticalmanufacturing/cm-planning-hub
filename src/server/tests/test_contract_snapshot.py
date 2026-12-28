"""The public contracts of the server, compared with committed snapshots as
serialised JSON text, so that a change of order is also a failure: the OpenAPI
document (`fixtures/openapi.json`) and the MCP server instructions and tool
list (`fixtures/mcp_contract.json`)."""

import asyncio
import json
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.main import create_app
from app.mcp_server.server import create_mcp_server

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _serialise(document: Any) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def openapi_snapshot() -> str:
    # Explicit settings from an empty environment: nothing is read from the shell.
    return _serialise(create_app(Settings.from_env({})).openapi())


def mcp_snapshot() -> str:
    server = create_mcp_server()
    tools = asyncio.run(server.list_tools())
    return _serialise(
        {
            "instructions": server.instructions,
            "tools": [tool.model_dump(mode="json", by_alias=True, exclude_none=True) for tool in tools],
        }
    )


def test_openapi_document_is_unchanged() -> None:
    assert openapi_snapshot() == (FIXTURES / "openapi.json").read_text(encoding="utf-8")


def test_mcp_contract_is_unchanged() -> None:
    assert mcp_snapshot() == (FIXTURES / "mcp_contract.json").read_text(encoding="utf-8")
