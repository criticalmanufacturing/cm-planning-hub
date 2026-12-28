"""The signed-in user and the `{errors}` answers of the saved credential endpoints."""

from fastapi.responses import JSONResponse

from app.api.shared.errors import ApiError, ErrorResponse
from app.core.credentials import CredentialsUnavailableError

ERROR_RESPONSES = {
    404: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}

NO_USER = "Saved credentials need a signed-in user (authentication is disabled on this server)."


def _error(status_code: int, *messages: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"errors": list(messages)})


def _not_found(credential_id: int) -> JSONResponse:
    return _error(404, f"Credential not found: {credential_id}.")


def _user(user_id: int | None) -> int:
    """The signed-in user; credentials cannot be saved without one."""
    if user_id is None:
        raise ApiError(409, NO_USER)
    return user_id


def _unavailable(exc: CredentialsUnavailableError) -> JSONResponse:
    return _error(503, str(exc))
