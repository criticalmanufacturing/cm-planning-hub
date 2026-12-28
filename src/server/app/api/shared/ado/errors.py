"""The 422 and 503 answers of the `/api/ado/*` endpoints."""

from fastapi.responses import JSONResponse

from app.api.shared.errors import ErrorResponse
from app.core.credentials import CredentialsUnavailableError, StoredPatUnreadableError

ERROR_RESPONSES = {422: {"model": ErrorResponse}}


def _errors(messages: list[str]) -> JSONResponse:
    """The contract's 422 `{errors}`. Characters that cannot be UTF-8 encoded
    are replaced, so rendering the error itself can never fail."""
    safe = [m.encode("utf-8", "replace").decode("utf-8") for m in messages]
    return JSONResponse(status_code=422, content={"errors": safe})


def _credential_error(exc: CredentialsUnavailableError | StoredPatUnreadableError) -> JSONResponse:
    """The saved-PAT lookup failed: 503 when the server's encryption key is
    unusable, 422 when the saved PAT cannot be decrypted. Never the PAT."""
    if isinstance(exc, CredentialsUnavailableError):
        return JSONResponse(status_code=503, content={"errors": [str(exc)]})
    return _errors([str(exc)])
