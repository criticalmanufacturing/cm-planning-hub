"""JSON bodies that a route reads manually, to answer with its own messages."""

from typing import Any

from fastapi import Request
from pydantic import BaseModel


def _request_body(model: type[BaseModel]) -> dict:
    """Document the JSON body in OpenAPI while the route reads it manually."""
    return {
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": model.model_json_schema(by_alias=True)}},
        }
    }


async def _read_json_object(request: Request) -> dict[str, Any]:
    """The JSON body as a dict; anything unreadable (incl. nesting deeper than
    the decoder allows) or not an object is {} so the field checks report it
    with the app's own messages."""
    try:
        data = await request.json()
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}
