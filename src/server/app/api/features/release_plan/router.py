"""The stored Release Plans (`/api/plan`)."""

from fastapi import APIRouter

from app.api.features.release_plan import (
    create_plan,
    delete_plan,
    get_plan,
    list_plans,
    search_share_users,
    share_plan,
    update_plan,
)
from app.api.shared.plan_route import PlanRoute

router = APIRouter(route_class=PlanRoute)

list_plans.register(router)
get_plan.register(router)
create_plan.register(router)
update_plan.register(router)
delete_plan.register(router)
search_share_users.register(router)
share_plan.register(router)
