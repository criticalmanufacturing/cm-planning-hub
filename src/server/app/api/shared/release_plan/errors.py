"""Error answers of the Release Plan endpoints."""

from fastapi.responses import JSONResponse

from app.api.shared.errors import ErrorResponse

ERROR_RESPONSES = {
    404: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}
# For the endpoints that also refuse a user who can see the plan.
FORBIDDEN_RESPONSES = {403: {"model": ErrorResponse}, **ERROR_RESPONSES}


def _error(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"errors": [message]})


def _not_found_message(plan_id: int) -> str:
    return f"Release plan not found: {plan_id}."


def _not_found(plan_id: int) -> JSONResponse:
    return _error(404, _not_found_message(plan_id))
