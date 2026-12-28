"""Error models shared by the REST modules."""

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    errors: list[str]


class ApiError(Exception):
    """An error answered as `{errors: [message]}` with `status_code` (see the handler in `app.main`)."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
