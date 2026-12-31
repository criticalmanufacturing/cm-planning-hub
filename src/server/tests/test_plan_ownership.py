"""Unit tests for plan owner scoping (core/plans.py, features/release_plan) and
the user-row check of `require_user`. Scripted session, no PostgreSQL."""
import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.api.features.release_plan import create_plan, delete_plan, get_plan, list_plans, update_plan
from app.api.features.release_plan.delete_plan import _delete_plan
from app.api.shared.auth.dependencies import require_user
from app.api.shared.errors import ApiError
from app.core.models import ReleasePlanRow, User
from app.core import plans
from app.core.plans import PlanDetailRecord
from fake_session import FakeSession

STATE = {"schema": "release-planner-features", "milestones": []}
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def run(coro):
    return asyncio.run(coro)


def plan_row(id: int = 4, owner_id: int = 1) -> ReleasePlanRow:
    return ReleasePlanRow(
        id=id, name="Board", project_type="cloud", project_name="P", state=STATE,
        created_at=NOW, updated_at=NOW, owner_id=owner_id,
    )


OWNED = "release_plans.owner_id = 5"


# --- core/plans.py ----------------------------------------------------------------


def assert_owner_only(sql: str) -> None:
    assert OWNED in sql and "IS NULL" not in sql


def test_list_filters_count_and_page_on_the_owner_only():
    session = FakeSession([plan_row(owner_id=5)], scalar_value=1)
    items, total = run(plans.list_plans(session, 1, 5))
    assert total == 1 and len(items) == 1
    for index in (0, 1):
        assert_owner_only(session.sql(index))


def test_get_filters_on_the_owner_only():
    session = FakeSession([plan_row(4, owner_id=5)])
    assert run(plans.get_plan(session, 4, 5)).id == 4
    assert "release_plans.id = 4 AND " + OWNED in session.sql()
    assert_owner_only(session.sql())


def test_get_of_a_plan_owned_by_someone_else_is_none():
    assert run(plans.get_plan(FakeSession([]), 4, 5)) is None


@pytest.mark.parametrize("plan_id", [0, -1, 2**31])
def test_impossible_ids_never_query(plan_id):
    session = FakeSession([plan_row()])
    assert run(plans.get_plan(session, plan_id, 5)) is None
    assert run(plans.update_plan(session, plan_id, "n", STATE, 5)) is None
    assert run(_delete_plan(session, plan_id, 5)) is False
    assert session.statements == []


def test_create_sets_the_owner():
    session = FakeSession()
    run(plans.create_plan(session, " N ", "cloud", " P ", STATE, owner_id=5))
    assert session.added[0].owner_id == 5 and session.added[0].name == "N"


def test_update_of_an_invisible_plan_is_none_and_writes_nothing():
    session = FakeSession([])
    assert run(plans.update_plan(session, 4, "n", STATE, 5)) is None
    assert session.commits == 0
    assert_owner_only(session.sql())


def test_update_filters_on_the_owner_and_keeps_it():
    existing = plan_row(owner_id=5)
    session = FakeSession([existing])
    updated = run(plans.update_plan(session, 4, " New ", STATE, 5))
    assert updated.name == "New" and existing.owner_id == 5
    assert_owner_only(session.sql(0))


def test_delete_filters_on_the_owner_and_is_false_when_not_visible():
    session = FakeSession(rowcount=0)
    assert run(_delete_plan(session, 4, 5)) is False
    assert_owner_only(session.sql())
    assert run(_delete_plan(FakeSession(rowcount=1), 4, 5)) is True


# --- the endpoints pass the session user ---------------------------------------------


@pytest.fixture()
def recorded(monkeypatch):
    calls: list[tuple] = []

    async def fake_list(session, page, owner_id):
        calls.append(("list", owner_id))
        return [], 0

    async def fake_get(session, plan_id, owner_id):
        calls.append(("get", owner_id))
        return None

    async def fake_update(session, plan_id, name, state, owner_id):
        calls.append(("update", owner_id))
        return None

    async def fake_delete(session, plan_id, owner_id):
        calls.append(("delete", owner_id))
        return False

    async def fake_create(session, name, project_type, project_name, state, owner_id):
        calls.append(("create", owner_id))
        return PlanDetailRecord(
            id=1, name=name, project_type=project_type, project_name=project_name,
            created_at=NOW, updated_at=NOW, state=state,
        )

    for name, fn in [("list_plans", fake_list), ("get_plan", fake_get), ("update_plan", fake_update),
                     ("create_plan", fake_create)]:
        monkeypatch.setattr(plans, name, fn)
    monkeypatch.setattr(delete_plan, "_delete_plan", fake_delete)
    return calls


class StubRequest:
    def __init__(self, data) -> None:
        self.data = data

    async def json(self):
        return self.data


def test_every_plan_route_scopes_by_the_session_user(recorded):
    session = FakeSession()
    run(list_plans.list_plans(1, session, 5))
    get = run(get_plan.get_plan(4, session, 5))
    update = run(update_plan.update_plan(4, StubRequest({"name": "n", "state": STATE}), session, 5))
    delete = run(delete_plan.delete_plan(4, session, 5))
    run(create_plan.create_plan(
        StubRequest({"name": "n", "projectType": "cloud", "projectName": "P", "state": STATE}), session, 5
    ))
    assert recorded == [("list", 5), ("get", 5), ("update", 5), ("delete", 5), ("create", 5)]
    assert get.status_code == update.status_code == delete.status_code == 404


# --- require_user ---------------------------------------------------------------------


def request_with(session: dict) -> SimpleNamespace:
    return SimpleNamespace(session=session)


def test_require_user_returns_the_id_of_an_existing_user():
    db = FakeSession(users={7: User(id=7, sub="s", email="a@b.c", name="A")})
    assert run(require_user(request_with({"user_id": 7}), db)) == 7


def test_require_user_with_a_deleted_user_is_401_and_clears_the_session():
    request = request_with({"user_id": 7})
    with pytest.raises(ApiError) as excinfo:
        run(require_user(request, FakeSession(users={})))
    assert excinfo.value.status_code == 401 and request.session == {}


def test_require_user_without_a_session_is_401_without_a_query():
    db = FakeSession()
    with pytest.raises(ApiError) as excinfo:
        run(require_user(request_with({}), db))
    assert excinfo.value.status_code == 401
