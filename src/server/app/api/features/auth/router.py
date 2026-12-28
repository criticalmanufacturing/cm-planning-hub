"""The auth module. Its router is public."""

from fastapi import APIRouter

from app.api.features.auth import callback, login, logout, me

# Open without a session (they are how one is obtained and dropped).
router = APIRouter()
login.register(router)
callback.register(router)
me.register(router)
logout.register(router)
