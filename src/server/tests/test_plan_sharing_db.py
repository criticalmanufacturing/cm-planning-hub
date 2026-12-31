"""Sharing against PostgreSQL (marker `db`): the stored level, and what the
owner, a recipient and a stranger each get from the plan routes and the MCP
tools."""
import pytest
from sqlalchemy.exc import IntegrityError

from app.api.shared.auth.dependencies import require_user
from app.main import app
from app.mcp_server.shared import deps
from db_helpers import run_sql
from mcp_helpers import db_provider, failure, ok
from test_db_migrations import query

pytestmark = pytest.mark.db

OWNER, RECIPIENT, STRANGER = 1, 2, 3
STATE = {"schema": "release-planner-features", "milestones": []}
NOT_OWNER = {"errors": ["Only the owner can do this."]}


@pytest.fixture()
def people(clean_db):
    run_sql(
        clean_db,
        "INSERT INTO users (sub, email, name) VALUES ('r', 'rita@example.com', 'Rita_R'), "
        "('s', 'sam@example.com', 'Sam 100%')",
    )
    return clean_db


def as_user(user_id: int) -> None:
    app.dependency_overrides[require_user] = lambda: user_id


def create(client, name: str = "Board") -> dict:
    body = {"name": name, "projectType": "cloud", "projectName": "P", "state": STATE}
    response = client.post("/api/plan", json=body)
    assert response.status_code == 201
    return response.json()


def share(client, plan_id: int, *user_ids: int):
    return client.post(f"/api/plan/{plan_id}/share", json={"userIds": list(user_ids), "access": "read"})


def listed(client, page: int = 1) -> tuple[list[tuple[int, str]], int]:
    data = client.get(f"/api/plan?page={page}").json()
    return [(item["id"], item["access"]) for item in data["items"]], data["total"]


def test_the_stored_level_is_the_value_and_others_are_rejected(db_client, people):
    plan_id = create(db_client)["id"]
    assert share(db_client, plan_id, RECIPIENT).status_code == 200
    assert query(people, "SELECT access FROM release_plan_shares") == [("read",)]
    for value in ("owner", "READ", ""):
        with pytest.raises(IntegrityError, match="ck_release_plan_shares_access"):
            run_sql(people, f"UPDATE release_plan_shares SET access = '{value}'")


def test_what_each_user_can_do_with_a_shared_plan(db_client, people):
    plan = create(db_client)
    url = f"/api/plan/{plan['id']}"
    before = query(people, "SELECT updated_at, state FROM release_plans")
    shared = share(db_client, plan["id"], RECIPIENT, RECIPIENT)
    assert shared.json() == {
        "items": [{"userId": RECIPIENT, "name": "Rita_R", "email": "rita@example.com", "access": "read"}]
    }
    assert share(db_client, plan["id"], RECIPIENT).status_code == 200  # again: same single share
    assert query(people, "SELECT count(*) FROM release_plan_shares") == [(1,)]
    assert query(people, "SELECT updated_at, state FROM release_plans") == before
    assert listed(db_client) == ([(plan["id"], "owner")], 1)

    as_user(RECIPIENT)
    assert listed(db_client) == ([(plan["id"], "read")], 1)
    assert db_client.get(url).json() == {**plan, "access": "read"}
    put = db_client.put(url, json={"name": "Mine", "state": STATE})
    assert (put.status_code, put.json()) == (403, {"errors": ["You have read-only access to this release plan."]})
    for response in (
        db_client.delete(url),
        db_client.get(f"{url}/share/users?search=sam"),
        share(db_client, plan["id"], STRANGER),
    ):
        assert (response.status_code, response.json()) == (403, NOT_OWNER)

    as_user(STRANGER)
    assert listed(db_client) == ([], 0)
    for response in (
        db_client.get(url),
        db_client.put(url, json={"name": "Mine", "state": STATE}),
        db_client.delete(url),
        db_client.get(f"{url}/share/users?search=sam"),
        share(db_client, plan["id"], RECIPIENT),
    ):
        assert (response.status_code, response.json()) == (404, {"errors": [f"Release plan not found: {plan['id']}."]})
    assert query(people, "SELECT name FROM release_plans") == [("Board",)]
    assert query(people, "SELECT user_id FROM release_plan_shares") == [(RECIPIENT,)]

    as_user(OWNER)
    saved = db_client.put(url, json={"name": "New", "state": STATE})
    assert saved.status_code == 200 and "access" not in saved.json()
    assert db_client.delete(url).status_code == 204
    assert query(people, "SELECT count(*) FROM release_plan_shares") == [(0,)]


def test_a_stored_write_level_can_save_but_not_delete(db_client, people):
    url = f"/api/plan/{create(db_client)['id']}"
    run_sql(people, f"INSERT INTO release_plan_shares (plan_id, user_id, access) VALUES (1, {RECIPIENT}, 'write')")
    as_user(RECIPIENT)
    assert db_client.get(url).json()["access"] == "write"
    assert db_client.put(url, json={"name": "Theirs", "state": STATE}).status_code == 200
    assert db_client.delete(url).status_code == 403
    assert query(people, "SELECT name, owner_id FROM release_plans") == [("Theirs", OWNER)]
    # Sharing again replaces the level.
    as_user(OWNER)
    assert share(db_client, 1, RECIPIENT).status_code == 200
    assert query(people, "SELECT access FROM release_plan_shares") == [("read",)]


def test_search_matches_name_or_email_literally_and_leaves_out_those_with_access(db_client, people):
    plan_id = create(db_client)["id"]
    url = f"/api/plan/{plan_id}/share/users"

    def found(text: str) -> list[str]:
        response = db_client.get(url, params={"search": text})
        assert response.status_code == 200
        return [item["name"] for item in response.json()["items"]]

    assert found("EXAMPLE") == ["Rita_R", "Sam 100%"]
    assert found("  sam@ ") == ["Sam 100%"]
    assert found("a_") == ["Rita_R"]
    assert found("a_R") == ["Rita_R"]
    assert found("0%") == ["Sam 100%"]
    assert found("%%") == []
    assert found("local") == []  # the owner
    share(db_client, plan_id, RECIPIENT)
    assert found("example") == ["Sam 100%"]


def test_search_returns_at_most_ten_ordered_by_name_then_email(db_client, people):
    values = ", ".join(f"('m{i}', 'm{i:02}@example.com', 'Member')" for i in range(12, 0, -1))
    run_sql(people, f"INSERT INTO users (sub, email, name) VALUES {values}")
    plan_id = create(db_client)["id"]
    items = db_client.get(f"/api/plan/{plan_id}/share/users?search=member").json()["items"]
    assert [item["email"] for item in items] == [f"m{i:02}@example.com" for i in range(1, 11)]


def test_nobody_is_added_when_a_user_is_unknown(db_client, people):
    plan_id = create(db_client)["id"]
    response = share(db_client, plan_id, RECIPIENT, 12, 2**40)
    assert response.json() == {"errors": ["Unknown user: 12.", f"Unknown user: {2**40}."]}
    assert response.status_code == 422
    assert query(people, "SELECT count(*) FROM release_plan_shares") == [(0,)]


def test_list_pages_and_totals_include_shared_plans(db_client, people):
    mine = [create(db_client, f"n{i}")["id"] for i in range(11)]
    for plan_id in mine[:6]:
        share(db_client, plan_id, RECIPIENT, STRANGER)
    as_user(RECIPIENT)
    own = [create(db_client, f"r{i}")["id"] for i in range(5)]
    first, total = listed(db_client)
    second, _ = listed(db_client, 2)
    assert total == 11 and len(first) == 10 and len(second) == 1
    assert first + second == [(i, "owner") for i in own[::-1]] + [(i, "read") for i in mine[:6][::-1]]


def test_mcp_tools_only_see_owned_plans(db_client, people):
    plan_id = create(db_client)["id"]
    share(db_client, plan_id, RECIPIENT)
    decisions = {"milestones": [{"id": "ms_a", "name": "MVP"}], "epicOrder": [1], "assignments": {"2": "ms_a"}}
    with deps.override_providers(session=db_provider(people)):
        with deps.bind_user(OWNER):
            assert [item["id"] for item in ok("list_release_plans", {})["items"]] == [plan_id]
            assert ok("get_release_plan", {"planId": plan_id})["state"] == STATE
        for user in (RECIPIENT, STRANGER):
            with deps.bind_user(user):
                assert ok("list_release_plans", {}) == {"items": [], "total": 0, "page": 1, "pageSize": 10}
                for name, args in [("get_release_plan", {}), ("update_release_plan", decisions)]:
                    assert f"Release plan not found: {plan_id}." in failure(name, {"planId": plan_id, **args})
