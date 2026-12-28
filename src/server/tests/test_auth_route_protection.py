"""Every REST operation outside the open ones needs a session and, when it
changes state, the CSRF header. The operations are read from the app's OpenAPI
document, so a route added or moved to a router without the dependencies fails
here. Fake OIDC client and session (see `test_auth_routes`)."""

import re

from fastapi.testclient import TestClient

from test_auth_routes import CSRF, build, login

# The operations open without a session.
OPEN = {
    ("GET", "/api/health"),
    ("GET", "/api/auth/login"),
    ("GET", "/api/auth/callback"),
    ("POST", "/api/auth/logout"),
}
SAFE_METHODS = {"GET"}


def _protected(client: TestClient) -> list[tuple[str, str]]:
    paths = client.app.openapi()["paths"]
    return sorted((method.upper(), path) for path, item in paths.items() for method in item if (method.upper(), path) not in OPEN)


def _url(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000000", path)


def test_every_protected_operation_is_401_without_a_session():
    client, _, _ = build()
    operations = _protected(client)
    assert ("GET", "/api/auth/me") in operations and len(operations) > 10

    for method, path in operations:
        response = client.request(method, _url(path), headers=CSRF)
        assert (response.status_code, response.json()) == (401, {"errors": ["Authentication required."]}), (method, path)


def test_every_state_changing_operation_needs_the_csrf_header():
    client, _, _ = build()
    login(client)
    operations = [(method, path) for method, path in _protected(client) if method not in SAFE_METHODS]
    operations.append(("POST", "/api/auth/logout"))

    for method, path in operations:
        response = client.request(method, _url(path))
        assert (response.status_code, response.json()) == (403, {"errors": ["Missing X-Requested-With header."]}), (method, path)


def test_a_session_of_a_deleted_user_is_401_on_every_protected_operation_and_is_cleared():
    client, _, db = build()
    for method, path in _protected(client):
        login(client)
        db.users.clear()
        response = client.request(method, _url(path), headers=CSRF)
        assert response.status_code == 401, (method, path)
        assert client.cookies.get("session") is None, (method, path)
