"""`GET /api/settings/ado-credentials`."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.features.settings.schemas import AdoCredentialResponse
from app.api.shared.auth.dependencies import require_user
from app.api.shared.settings.credentials import to_response
from app.api.shared.settings.errors import ERROR_RESPONSES, _user
from app.core import credentials
from app.core.config import Settings, get_settings
from app.core.db import get_session


class AdoCredentialListResponse(BaseModel):
    items: list[AdoCredentialResponse]


async def list_credentials(
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    user_id: int | None = Depends(require_user),
):
    """The user's saved credentials; `hasPat` is always true, the PAT is never
    returned (only `patLast4`, null for short or unreadable PATs)."""
    rows = await credentials.list_credentials(session, _user(user_id))
    return AdoCredentialListResponse(items=[to_response(row, settings, AdoCredentialResponse) for row in rows])


def register(router: APIRouter) -> None:
    """Add `GET ""` to `router`."""
    router.get("", response_model=AdoCredentialListResponse, response_model_by_alias=True, responses=ERROR_RESPONSES)(
        list_credentials
    )
