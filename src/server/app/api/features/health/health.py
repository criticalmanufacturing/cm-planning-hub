"""`GET /api/health`."""

from fastapi import APIRouter
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str


def health():
    return {"status": "ok"}


def register(router: APIRouter) -> None:
    """Add `GET /health` to `router`."""
    router.get("/health", response_model=HealthResponse)(health)
