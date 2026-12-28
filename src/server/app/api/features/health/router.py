"""The health module. Its router is public."""

from fastapi import APIRouter

from app.api.features.health import health

# Open without a session (the load balancer and the container healthcheck call it).
router = APIRouter()
health.register(router)
