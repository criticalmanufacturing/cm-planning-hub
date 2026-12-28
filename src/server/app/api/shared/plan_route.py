"""The route class of the routers whose endpoints use the database."""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from app.core.db import DB_ERRORS, DB_UNAVAILABLE


class PlanRoute(APIRoute):
    """Maps database connection failures (during session acquisition or a
    query) to 503 `{errors}`; any other exception keeps its usual handling."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def guarded(request: Request) -> Response:
            try:
                return await handler(request)
            except DB_ERRORS:
                return JSONResponse(status_code=503, content={"errors": [DB_UNAVAILABLE]})

        return guarded
