"""The stored plans as the MCP tools return them, with the REST API's camelCase
names, and the answers the tools share about one plan."""

from datetime import datetime
from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings
from app.core.plans import PlanDetailRecord, PlanRecord


class PlanSummary(BaseModel):
    """A stored Release Plan without its board (list item)."""

    model_config = ConfigDict(populate_by_name=True)

    id: int
    name: str
    project_type: Literal["onprem", "cloud"] = Field(alias="projectType")
    project_name: str = Field(alias="projectName")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")


class PlanDetail(PlanSummary):
    state: dict[str, Any]


def _board_url(plan_id: int) -> str:
    """The link to the board in the UI: absolute when `PUBLIC_BASE_URL` is set."""
    return f"{get_settings().public_base_url}/release-plan/{plan_id}"


def _summary_result(plan: PlanRecord) -> dict[str, Any]:
    """The result of `plan`, with its `state` when the record holds the board."""
    model = PlanDetail if isinstance(plan, PlanDetailRecord) else PlanSummary
    result = model.model_validate(plan, from_attributes=True).model_dump(by_alias=True, mode="json")
    result["boardUrl"] = _board_url(plan.id)
    return result


def _not_found(plan_id: int) -> ToolError:
    return ToolError(f"Release plan not found: {plan_id}.")
