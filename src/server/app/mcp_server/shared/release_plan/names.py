"""The checks of the plan name argument of the tools that store a plan."""

from typing import Any

from app.core.plans import PLAN_STATE_SCHEMA, plan_field_errors
from app.mcp_server.shared.arguments import text_error


def _name_error(name: Any) -> str | None:
    """The existing plan-name message for an invalid name, else None."""
    errors = plan_field_errors({"name": name, "state": {"schema": PLAN_STATE_SCHEMA}}, with_project=False)
    return errors[0] if errors else None


def _argument_errors(*errors: str | None) -> list[str]:
    return [error for error in errors if error]


def _name_errors(name: Any, *, required: bool) -> list[str]:
    """The errors of a plan name argument: missing, not text, or the existing
    name rules."""
    error = text_error("name", name, required=required)
    if error is None and isinstance(name, str):
        error = _name_error(name)
    return _argument_errors(error)
