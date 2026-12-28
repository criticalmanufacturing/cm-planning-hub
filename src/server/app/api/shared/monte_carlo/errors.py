"""The 422 response of the Monte Carlo endpoints."""

from fastapi.responses import JSONResponse

from app.api.shared.errors import ErrorResponse


ERROR_RESPONSES = {422: {"model": ErrorResponse}}


def _errors(messages: list[str]) -> JSONResponse:
    return JSONResponse(status_code=422, content={"errors": messages})
