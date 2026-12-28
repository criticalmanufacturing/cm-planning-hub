"""The Azure DevOps module."""

from fastapi import APIRouter

from app.api.features.ado import backlog, connect, sprint_history

router = APIRouter()
connect.register(router)

backlog.register(router)

sprint_history.register(router)
