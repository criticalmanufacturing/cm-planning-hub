"""Unit tests for sharing plans: the access check, the user search, sharing and
the `access` of the plan routes. Scripted session, no PostgreSQL."""
import asyncio
import json
from datetime import datetime, timezone

import pytest

from sqlalchemy.dialects import postgresql

from app.api.features.release_plan import create_plan, delete_plan, get_plan, list_plans, update_plan
from app.api.features.release_plan.search_share_users import _search_users, search_share_users
from app.api.features.release_plan.share_plan import (
    SharePlanRequest,
    _find_users,
    _share_errors,
    share_plan,
)
from app.api.shared.errors import ApiError
from app.api.shared.release_plan.access import plan_access, require_owner
from app.core.db import get_session
from app.core.models import ReleasePlanRow, ReleasePlanShare, ShareAccess
from app.main import app
from fake_session import FakeSession

STATE = {"schema": "release-planner-features", "milestones": []}
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
OWNER, OTHER = 1, 2
# What the access query returns for a plan of `OWNER`.
AS_OWNER = [(OWNER, None)]
AS_WRITER = [(OWNER, ShareAccess.WRITE)]
AS_READER = [(OWNER, ShareAccess.READ)]
AS_STRANGER = [(OWNER, None)]
NOT_FOUND = "Release plan not found: 4."
NOT_OWNER = "Only the owner can do this."


def run(coro):
    return asyncio.run(coro)


def plan_row() -> ReleasePlanRow:
    return ReleasePlanRow(
        id=4, name="Board", project_type="cloud", project_name="P", state=STATE,
        created_at=NOW, updated_at=NOW, owner_id=OWNER,
    )


class StubRequest:
    def __init__(self, data) -> None:
        self.data = data

    async def json(self):
        return self.data


def answer(response) -> tuple[int, object]:
    return response.status_code, json.loads(response.body) if response.body else None


def error_of(coro) -> tuple[int, str]:
    with pytest.raises(ApiError) as excinfo:
        run(coro)
    return excinfo.value.status_code, excinfo.value.message


# --- access ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("rows", "user", "expected"),
    [
        (AS_OWNER, OWNER, "owner"),
        (AS_WRITER, OTHER, "write"),
        (AS_READER, OTHER, "read"),
        (AS_STRANGER, OTHER, None),
        ([], OTHER, None),
    ],
)
def test_plan_access(rows, user, expected):
    session = FakeSession(rows)
    assert run(plan_access(session, 4, user)) == expected
    assert f"release_plan_shares.user_id = {user}" in session.sql()


@pytest.mark.parametrize("plan_id", [0, -1, 2**31])
def test_plan_access_of_an_impossible_id_never_queries(plan_id):
    session = FakeSession(AS_OWNER)
    assert run(plan_access(session, plan_id, OWNER)) is None
    assert session.statements == []


def test_require_owner():
    assert run(require_owner(FakeSession(AS_OWNER), 4, OWNER)) is None
    assert error_of(require_owner(FakeSession(AS_STRANGER), 4, OTHER)) == (404, NOT_FOUND)
    assert error_of(require_owner(FakeSession([]), 4, OTHER)) == (404, NOT_FOUND)
    for rows in (AS_READER, AS_WRITER):
        assert error_of(require_owner(FakeSession(rows), 4, OTHER)) == (403, NOT_OWNER)


# --- access of the plan routes ---------------------------------------------------------


@pytest.mark.parametrize(("rows", "user", "access"), [(AS_OWNER, OWNER, "owner"), (AS_READER, OTHER, "read")])
def test_get_answers_with_the_access(rows, user, access):
    detail = run(get_plan.get_plan(4, FakeSession(rows, [plan_row()]), user))
    assert detail.access == access and detail.state == STATE


@pytest.mark.parametrize("rows", [AS_STRANGER, []])
def test_get_without_access_is_404(rows):
    assert answer(run(get_plan.get_plan(4, FakeSession(rows), OTHER))) == (404, {"errors": [NOT_FOUND]})


def test_create_answers_as_owner():
    body = {"name": "n", "projectType": "cloud", "projectName": "P", "state": STATE}
    response = run(create_plan.create_plan(StubRequest(body), FakeSession(), OWNER))
    status, data = answer(response)
    assert status == 201 and data["access"] == "owner"


def test_list_items_carry_the_access():
    session = FakeSession([(plan_row(), ShareAccess.READ)], scalar_value=1)
    response = run(list_plans.list_plans(1, session, OTHER))
    assert response.model_dump(by_alias=True)["items"][0]["access"] == "read"


@pytest.mark.parametrize(("rows", "user"), [(AS_OWNER, OWNER), (AS_WRITER, OTHER)])
def test_update_saves_for_the_owner_and_writers_without_answering_the_access(rows, user):
    session = FakeSession(rows, [plan_row()])
    updated = run(update_plan.update_plan(4, StubRequest({"name": "New", "state": STATE}), session, user))
    assert updated.name == "New" and session.commits == 1
    assert "access" not in updated.model_dump(by_alias=True)


@pytest.mark.parametrize(
    ("rows", "status", "message"),
    [
        (AS_READER, 403, "You have read-only access to this release plan."),
        (AS_STRANGER, 404, NOT_FOUND),
        ([], 404, NOT_FOUND),
    ],
)
def test_update_is_refused_without_write_access(rows, status, message):
    session = FakeSession(rows, [plan_row()])
    response = run(update_plan.update_plan(4, StubRequest({"name": "n", "state": STATE}), session, OTHER))
    assert answer(response) == (status, {"errors": [message]})
    assert session.commits == 0 and len(session.statements) == 1


@pytest.mark.parametrize(
    ("rows", "expected"), [(AS_READER, (403, NOT_OWNER)), (AS_WRITER, (403, NOT_OWNER)), (AS_STRANGER, (404, NOT_FOUND))]
)
def test_delete_is_refused_to_everyone_but_the_owner(rows, expected):
    session = FakeSession(rows)
    assert error_of(delete_plan.delete_plan(4, session, OTHER)) == expected
    assert session.commits == 0 and len(session.statements) == 1


def test_delete_by_the_owner():
    session = FakeSession(AS_OWNER, rowcount=1)
    assert run(delete_plan.delete_plan(4, session, OWNER)).status_code == 204
    assert session.commits == 1


# --- user search -----------------------------------------------------------------------


class Row:
    def __init__(self, id: int, name: str, email: str) -> None:
        self.id, self.name, self.email = id, name, email


def test_search_query_excludes_the_owner_and_users_with_access_and_is_limited():
    session = FakeSession([Row(7, "Ana", "ana@example.com")])
    found = run(_search_users(session, 4, OWNER, "a%_"))
    assert [item.model_dump() for item in found] == [{"id": 7, "name": "Ana", "email": "ana@example.com"}]
    sql = session.sql()
    assert "users.id != 1" in sql and "NOT (EXISTS" in sql and "release_plan_shares.plan_id = 4" in sql
    assert "ORDER BY users.name, users.email" in sql and "LIMIT 10" in sql
    # The wildcards of the typed text are escaped.
    assert "a/%%/_" in sql and "ESCAPE '/'" in sql


def test_search_trims_the_text():
    session = FakeSession(AS_OWNER, [])
    response = run(search_share_users(4, "  an  ", session, OWNER))
    assert response.items == []
    assert "'an'" in session.sql()


@pytest.mark.parametrize("search", [None, "", "a", "  a  ", "    "])
def test_search_needs_two_characters(search):
    session = FakeSession(AS_OWNER)
    response = run(search_share_users(4, search, session, OWNER))
    assert answer(response) == (422, {"errors": ["Type at least 2 characters to search."]})
    assert len(session.statements) == 1


@pytest.mark.parametrize("search", ["\x00", "an\x00a"])
def test_search_rejects_the_nul_character(search):
    response = run(search_share_users(4, search, FakeSession(AS_OWNER), OWNER))
    assert answer(response) == (422, {"errors": ["Search contains invalid characters."]})


@pytest.mark.parametrize(("rows", "expected"), [(AS_READER, (403, NOT_OWNER)), ([], (404, NOT_FOUND))])
def test_search_checks_access_before_the_text(rows, expected):
    assert error_of(search_share_users(4, None, FakeSession(rows), OTHER)) == expected


# --- sharing ------------------------------------------------------------------------------


def test_every_share_problem_is_reported_together():
    assert _share_errors([OWNER, 12, 13], set(), OWNER) == [
        "You can't share a plan with yourself.",
        "Unknown user: 12.",
        "Unknown user: 13.",
    ]
    assert _share_errors([7], {7}, OWNER) == []


def test_ids_outside_the_column_range_are_not_queried():
    session = FakeSession()
    assert run(_find_users(session, [0, -1, 2**31, 10**30])) == []
    assert session.statements == []


def share(body, *results, user: int = OWNER):
    session = FakeSession(AS_OWNER, *results)
    return session, run(share_plan(4, SharePlanRequest.model_validate(body), session, user))


def test_share_upserts_in_id_order_and_answers_in_name_order():
    users = [(9, "Ana", "ana@example.com"), (7, "Ben", "ben@example.com")]
    session, response = share({"userIds": [7, 9, 7], "access": "read"}, users)
    assert response.model_dump(by_alias=True, mode="json") == {
        "items": [
            {"userId": 9, "name": "Ana", "email": "ana@example.com", "access": "read"},
            {"userId": 7, "name": "Ben", "email": "ben@example.com", "access": "read"},
        ]
    }
    sql = str(session.statements[-1].compile(dialect=postgresql.dialect()))
    assert "INSERT INTO release_plan_shares" in sql
    assert "ON CONFLICT (plan_id, user_id) DO UPDATE SET access = excluded.access" in sql
    params = session.statements[-1].compile(dialect=postgresql.dialect()).params
    assert [params["user_id_m0"], params["user_id_m1"]] == [7, 9]
    assert session.commits == 1
    assert not any("UPDATE release_plans" in str(statement) for statement in session.statements)


def test_share_with_one_unknown_user_shares_with_nobody():
    session, response = share({"userIds": [7, 12], "access": "read"}, [(7, "Ben", "ben@example.com")])
    assert answer(response) == (422, {"errors": ["Unknown user: 12."]})
    assert session.commits == 0 and len(session.statements) == 2


@pytest.mark.parametrize(
    ("rows", "expected"),
    [(AS_READER, (403, NOT_OWNER)), (AS_WRITER, (403, NOT_OWNER)), (AS_STRANGER, (404, NOT_FOUND))],
)
def test_share_checks_access_before_the_users(rows, expected):
    session = FakeSession(rows)
    payload = SharePlanRequest(userIds=[OTHER, 12], access="read")
    assert error_of(share_plan(4, payload, session, OTHER)) == expected
    assert len(session.statements) == 1


# --- the body of a share request, validated by FastAPI ------------------------------------


def post_share(client, session: FakeSession, **request):
    """`POST /api/plan/4/share` as the owner, over HTTP, against `session`."""

    async def scripted():
        yield session

    app.dependency_overrides[get_session] = scripted
    return client.post("/api/plan/4/share", **request)


def invalid(field: str, message: str) -> str:
    return f"Invalid request: body.{field}: {message}"


NOT_AN_INTEGER = "Input should be a valid integer"
BAD_ACCESS = invalid("access", "Input should be 'read'")


@pytest.mark.parametrize(
    ("ids", "field", "message"),
    [
        ({}, "userIds", "Field required"),
        ({"user_ids": [7]}, "userIds", "Field required"),
        ({"userIds": None}, "userIds", "Input should be a valid list"),
        ({"userIds": 7}, "userIds", "Input should be a valid list"),
        ({"userIds": "7"}, "userIds", "Input should be a valid list"),
        ({"userIds": {}}, "userIds", "Input should be a valid list"),
        ({"userIds": []}, "userIds", "List should have at least 1 item after validation, not 0"),
        ({"userIds": [7, "8"]}, "userIds.1", NOT_AN_INTEGER),
        ({"userIds": [7.0]}, "userIds.0", NOT_AN_INTEGER),
        ({"userIds": [True]}, "userIds.0", NOT_AN_INTEGER),
        ({"userIds": [None]}, "userIds.0", NOT_AN_INTEGER),
        ({"userIds": [[7]]}, "userIds.0", NOT_AN_INTEGER),
    ],
)
def test_share_rejects_invalid_user_ids(client, ids, field, message):
    session = FakeSession(AS_OWNER)
    response = post_share(client, session, json={**ids, "access": "read"})
    assert (response.status_code, response.json()) == (422, {"errors": [invalid(field, message)]})
    assert session.statements == [] and session.commits == 0


@pytest.mark.parametrize("access", ["READ", "owner", "write", "", 1, None, ["read"]])
def test_only_read_access_is_accepted(client, access):
    session = FakeSession(AS_OWNER)
    response = post_share(client, session, json={"userIds": [7], "access": access})
    assert (response.status_code, response.json()) == (422, {"errors": [BAD_ACCESS]})
    assert session.commits == 0


@pytest.mark.parametrize("body", [{}, {"userIds": [], "access": "write"}])
def test_share_reports_every_invalid_field_together(client, body):
    session = FakeSession(AS_OWNER)
    response = post_share(client, session, json=body)
    assert response.status_code == 422
    fields = [error.split(": ")[1] for error in response.json()["errors"]]
    assert fields == ["body.userIds", "body.access"]
    assert session.commits == 0


@pytest.mark.parametrize(
    "request_kwargs",
    [
        {"content": b"nope", "headers": {"Content-Type": "application/json"}},
        {"content": b"nope"},
        {"json": [7]},
        {"json": "x"},
        {},
    ],
)
def test_share_rejects_a_body_that_is_not_a_json_object(client, request_kwargs):
    session = FakeSession(AS_OWNER)
    response = post_share(client, session, **request_kwargs)
    assert response.status_code == 422
    [error] = response.json()["errors"]
    assert error.startswith("Invalid request: body")
    assert session.commits == 0


def test_stored_levels_are_the_enum_values():
    column = ReleasePlanShare.__table__.c.access
    assert column.type.enums == ["read", "write"]
    assert column.type.native_enum is False and column.type.length is None
    assert column.type.name == "ck_release_plan_shares_access"
