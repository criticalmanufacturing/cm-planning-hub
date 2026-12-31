"""End-to-end (marker `db`): sharing through the real app, built from the
environment, against PostgreSQL. The owner, a recipient and a stranger sign in
through the (faked) OIDC callback, and every REST call goes through the session
cookie, the CSRF check and `require_user`. `/api/mcp` is called over HTTP with
only its token check replaced."""
import pytest
from fastapi.testclient import TestClient

from db_helpers import run_sql
from mcp_helpers import signed_in_mcp
from test_db_migrations import query
from test_multiuser_integration import BOARD, CSRF, MCP_HEADERS, create_plan, sign_in, stack  # noqa: F401

pytestmark = pytest.mark.db

NOT_OWNER = {"errors": ["Only the owner can do this."]}
SHARES_SQL = "SELECT plan_id, user_id, access FROM release_plan_shares ORDER BY plan_id, user_id"


@pytest.fixture()
def trio(stack):  # noqa: F811
    application, _, holder = stack
    with TestClient(application):
        owner = sign_in(application, holder, "g-ana", "Ana")
        recipient = sign_in(application, holder, "g-ben", "Ben")
        stranger = sign_in(application, holder, "g-eve", "Eve")
        yield owner, recipient, stranger, application


def user_id(client) -> int:
    return client.get("/api/auth/me").json()["id"]


def share_by_search(owner, plan_id: int, text: str):
    """Find one user and post the found id back, as the share dialog does."""
    found = owner.get(f"/api/plan/{plan_id}/share/users", params={"search": text})
    assert found.status_code == 200, found.text
    [user] = found.json()["items"]
    return owner.post(f"/api/plan/{plan_id}/share", json={"userIds": [user["id"]], "access": "read"})


def test_search_share_list_and_open_with_real_sessions(trio, clean_db):
    owner, recipient, stranger, _ = trio
    plan = create_plan(owner, "Roadmap")
    url = f"/api/plan/{plan['id']}"
    assert plan["access"] == "owner"

    shared = share_by_search(owner, plan["id"], "ben@")
    assert shared.status_code == 200, shared.text
    assert shared.json() == {
        "items": [{"userId": user_id(recipient), "name": "Ben", "email": "ben@example.com", "access": "read"}]
    }

    listed = recipient.get("/api/plan").json()
    assert listed["total"] == 1
    assert [(item["id"], item["access"], item["updatedAt"]) for item in listed["items"]] == [
        (plan["id"], "read", plan["updatedAt"])
    ]
    assert recipient.get(url).json() == {**plan, "access": "read"}
    put = recipient.put(url, json={"name": "Mine", "state": BOARD})
    assert (put.status_code, put.json()) == (403, {"errors": ["You have read-only access to this release plan."]})
    assert recipient.delete(url).json() == NOT_OWNER
    # Refused before the search text and the users of a valid body are looked at.
    unknown = {"userIds": [999], "access": "read"}
    for response in (recipient.get(f"{url}/share/users"), recipient.post(f"{url}/share", json=unknown)):
        assert (response.status_code, response.json()) == (403, NOT_OWNER)

    missing = {"errors": [f"Release plan not found: {plan['id']}."]}
    for response in (
        stranger.get(url),
        stranger.put(url, json={"name": "Mine", "state": BOARD}),
        stranger.delete(url),
        stranger.get(f"{url}/share/users"),
        stranger.post(f"{url}/share", json=unknown),
    ):
        assert (response.status_code, response.json()) == (404, missing)
    assert stranger.get("/api/plan").json()["total"] == 0
    assert owner.get(url).json() == plan


def test_the_sharing_routes_need_a_session_and_the_csrf_header(trio, clean_db):
    owner, recipient, _, application = trio
    plan_id = create_plan(owner)["id"]
    url = f"/api/plan/{plan_id}/share"
    body = {"userIds": [user_id(recipient)], "access": "read"}

    anonymous = TestClient(application, base_url="http://localhost:8080", headers=CSRF)
    assert anonymous.get(f"{url}/users?search=ben").status_code == 401
    assert anonymous.post(url, json=body).status_code == 401

    del owner.headers["X-Requested-With"]
    assert owner.post(url, json=body).status_code == 403
    assert query(clean_db, SHARES_SQL) == []


def test_mcp_over_http_as_the_recipient_never_reaches_the_shared_plan(trio, clean_db):
    owner, recipient, _, application = trio
    plan_id = create_plan(owner, "Secret roadmap")["id"]
    assert share_by_search(owner, plan_id, "ben").status_code == 200

    def call(client, name: str, arguments: dict):
        message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
        response = client.post("/api/mcp", json=message, headers=MCP_HEADERS)
        assert response.status_code == 200, response.text
        return response.json()["result"]

    mcp = TestClient(application, base_url="http://localhost")
    decisions = {"milestones": [{"id": "ms_a", "name": "MVP"}], "epicOrder": [], "assignments": {}}
    with signed_in_mcp(user_id(recipient)):
        listed = call(mcp, "list_release_plans", {})
        assert listed["structuredContent"]["total"] == 0 and listed["structuredContent"]["items"] == []
        for name, arguments in [("get_release_plan", {}), ("update_release_plan", decisions)]:
            result = call(mcp, name, {"planId": plan_id, **arguments})
            assert result["isError"] is True
            assert f"Release plan not found: {plan_id}." in result["content"][0]["text"]
            assert "Secret roadmap" not in str(result)
    with signed_in_mcp(user_id(owner)):
        assert call(mcp, "list_release_plans", {})["structuredContent"]["total"] == 1
        assert call(mcp, "get_release_plan", {"planId": plan_id})["isError"] is False


def test_deleting_a_user_removes_their_shares_and_their_plans_shares(trio, clean_db):
    owner, recipient, stranger, _ = trio
    first, second = create_plan(owner)["id"], create_plan(recipient)["id"]
    ids = [user_id(client) for client in (owner, recipient, stranger)]
    for client, plan_id, users in [(owner, first, ids[1:]), (recipient, second, [ids[0], ids[2]])]:
        response = client.post(f"/api/plan/{plan_id}/share", json={"userIds": users, "access": "read"})
        assert response.status_code == 200, response.text

    run_sql(clean_db, "DELETE FROM users WHERE sub='g-eve'")
    assert query(clean_db, SHARES_SQL) == [(first, ids[1], "read"), (second, ids[0], "read")]
    run_sql(clean_db, "DELETE FROM users WHERE sub='g-ana'")
    assert query(clean_db, SHARES_SQL) == []
    assert [item["id"] for item in recipient.get("/api/plan").json()["items"]] == [second]


def test_a_refused_body_reveals_nothing_about_the_plan_and_saves_nothing(trio, clean_db):
    owner, recipient, stranger, application = trio
    shared, private = create_plan(owner, "Shared")["id"], create_plan(owner, "Private")["id"]
    assert share_by_search(owner, shared, "ben@").status_code == 200
    before = query(clean_db, SHARES_SQL)

    invalid_body = {"userIds": [], "access": "write"}
    answers = [
        client.post(f"/api/plan/{plan_id}/share", json=invalid_body)
        for client in (owner, recipient, stranger)
        for plan_id in (shared, private, 999_999)
    ]
    assert {response.status_code for response in answers} == {422}
    assert len({response.text for response in answers}) == 1

    anonymous = TestClient(application, base_url="http://localhost:8080", headers=CSRF)
    assert anonymous.post(f"/api/plan/{shared}/share", json=invalid_body).status_code == 401

    everything_wrong = {"userIds": [user_id(owner), user_id(stranger), 999], "access": "read"}
    response = owner.post(f"/api/plan/{shared}/share", json=everything_wrong)
    assert (response.status_code, response.json()) == (
        422,
        {"errors": ["You can't share a plan with yourself.", "Unknown user: 999."]},
    )

    del owner.headers["X-Requested-With"]
    assert owner.post(f"/api/plan/{shared}/share", json=invalid_body).status_code == 403
    assert query(clean_db, SHARES_SQL) == before
