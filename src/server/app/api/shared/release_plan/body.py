"""Reading the body of the Release Plan endpoints that store a plan."""

from typing import TypeVar

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError

from app.core.plans import plan_field_errors

M = TypeVar("M", bound=BaseModel)


def _parse_body(data: dict, model: type[M], *, with_project: bool) -> M | JSONResponse:
    """The contract's field messages first (422 `{errors}`); then the model,
    whose failures (e.g. `projectType`) go through the app's validation
    handler (`Invalid request: body.<field>: ...`)."""
    errors = plan_field_errors(data, with_project=with_project)
    if errors:
        return JSONResponse(status_code=422, content={"errors": errors})
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise RequestValidationError([{**err, "loc": ("body", *err["loc"])} for err in exc.errors()])
