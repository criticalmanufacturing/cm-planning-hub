"""The signed-in user's saved Azure DevOps credentials
(`/api/settings/ado-credentials`, plans/oauth-authentication.md). The PAT is
accepted in request bodies only; no response, log line or error message
carries it. A credential that is not the user's answers 404, like an unknown
id, so ids of other users' credentials are never confirmed."""

from fastapi import APIRouter

from app.api.features.settings import create_credential, delete_credential, list_credentials, update_credential
from app.api.shared.plan_route import PlanRoute

router = APIRouter(route_class=PlanRoute)
list_credentials.register(router)

create_credential.register(router)

update_credential.register(router)

delete_credential.register(router)
