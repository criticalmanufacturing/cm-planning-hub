"""The MCP side declares its own Azure DevOps models; they must stay equal to
the REST ones they replaced."""

import pytest
from pydantic import BaseModel, ValidationError

from app.api.features.ado import backlog as rest
from app.api.features.ado.schemas import AdoProjectInfo
from app.mcp_server.shared.ado.connection import AdoConnection
from app.mcp_server.tools.ado import ado_fetch_backlog as tool

VALID = {
    "source": "cloud",
    "projectUrl": "https://dev.azure.com/contoso/Alpha",
    "scopeType": "area",
    "scopePath": "Alpha",
}


def outcome(model: type[BaseModel], data: object) -> object:
    """What `model` makes of `data`: its fields, or the errors it reports."""
    try:
        parsed = model.model_validate(data)
    except ValidationError as exc:
        return [(error["type"], error["loc"], error["msg"]) for error in exc.errors()]
    return parsed.model_dump()


@pytest.mark.parametrize(
    "data",
    [
        VALID,
        {**VALID, "source": "onprem", "scopeType": "iteration", "pat": "secret", "extra": 1},
        {"source": "cloud", "project_url": "u", "scope_type": "area", "scope_path": "p"},
        {**VALID, "pat": None},
        {**VALID, "pat": 5},
        {**VALID, "source": "other"},
        {**VALID, "scopeType": "team"},
        {**VALID, "projectUrl": None},
        {**VALID, "scopePath": 3},
        {},
        None,
    ],
)
def test_connection_accepts_and_rejects_what_the_rest_request_does(data):
    expected = outcome(rest.AdoBacklogRequest, data)
    actual = outcome(AdoConnection, data)
    if data is None:
        # The only difference in the report is the model's own name.
        assert [error[:2] for error in actual] == [error[:2] for error in expected]
    else:
        assert actual == expected


@pytest.mark.parametrize("name", ["AdoProjectInfo", "AdoWorkItem", "AdoIteration", "AdoBacklogResponse"])
def test_tool_result_models_match_the_rest_ones(name):
    rest_model = AdoProjectInfo if name == "AdoProjectInfo" else getattr(rest, name)
    assert getattr(tool, name).model_json_schema() == rest_model.model_json_schema()
    assert list(getattr(tool, name).model_fields) == list(rest_model.model_fields)
