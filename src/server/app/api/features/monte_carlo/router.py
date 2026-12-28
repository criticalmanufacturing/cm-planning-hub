"""The Monte Carlo module."""

from fastapi import APIRouter

from app.api.features.monte_carlo import simulate, validate

router = APIRouter()
validate.register(router)
simulate.register(router)
