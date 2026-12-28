"""Error answers of the Release Plan endpoints."""

from fastapi.responses import JSONResponse

from app.api.shared.errors import ErrorResponse

ERROR_RESPONSES = {
    404: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


def _error(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"errors": [message]})


def _not_found(plan_id: int) -> JSONResponse:
    return _error(404, f"Release plan not found: {plan_id}.")
