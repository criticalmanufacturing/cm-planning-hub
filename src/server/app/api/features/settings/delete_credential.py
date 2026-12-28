"""`DELETE /api/settings/ado-credentials/{credential_id}`."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.shared.auth.dependencies import require_user
from app.api.shared.settings.errors import ERROR_RESPONSES, _not_found, _user
from app.core.db import get_session
from app.core.models import AdoCredential


async def _delete_credential(session: AsyncSession, user_id: int, credential_id: int) -> bool:
    """Delete an owned credential; False when the id is unknown or not the user's."""
    if not 1 <= credential_id <= 2**31 - 1:
        return False
    result = await session.execute(
        delete(AdoCredential).where(AdoCredential.id == credential_id, AdoCredential.user_id == user_id)
    )
    await session.commit()
    return result.rowcount > 0


async def delete_credential(
    credential_id: int,
    session: AsyncSession = Depends(get_session),
    user_id: int | None = Depends(require_user),
):
    if not await _delete_credential(session, _user(user_id), credential_id):
        return _not_found(credential_id)
    return Response(status_code=204)


def register(router: APIRouter) -> None:
    """Add `DELETE /{credential_id}` to `router`."""
    router.delete("/{credential_id}", status_code=204, responses=ERROR_RESPONSES)(delete_credential)
