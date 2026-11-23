"""NFR-1: without a confirmed login, no route returns content except the public allowlist.

The test walks through all routers itself, so a route added later is checked automatically.
"""

import re

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.auth import is_public
from app.config import get_settings
from app.main import ROUTERS, app
from tests.api.conftest import Outbox, sign_up

EXPECTED_PUBLIC = {
    ("GET", "/api/health"),
    ("GET", "/api/health/db"),
    ("GET", "/api/firms"),
    ("GET", "/api/programmes"),
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/confirm"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("POST", "/api/auth/password-reset"),
    ("POST", "/api/auth/password-reset/confirm"),
    ("POST", "/api/cv/suggestions"),  # FR-19: before the account exists
    ("POST", "/internal/tick"),
    ("GET", "/{path:path}"),
    ("HEAD", "/{path:path}"),
}


def _routes() -> list[tuple[str, str, bool]]:
    """(method, full path, public?) of every route: the routers with their prefix, plus the
    routes defined on the app itself (404 fallback, frontend)."""
    found = [
        (prefix + route.path, route)
        for prefix, router in ROUTERS
        for route in router.routes
        if isinstance(route, APIRoute)
    ]
    found += [(route.path, route) for route in app.routes if isinstance(route, APIRoute)]
    return sorted(
        (method, path, is_public(route.endpoint))
        for path, route in found
        for method in route.methods
    )


PUBLIC_ROUTES = {(method, path) for method, path, public in _routes() if public}
PROTECTED_ROUTES = [(method, path) for method, path, public in _routes() if not public]


def test_the_public_allowlist_is_exactly_what_we_expect():
    """Making a route public must be a deliberate change in two places (@public and here)."""
    expected = set(EXPECTED_PUBLIC)
    if ("GET", "/{path:path}") not in PUBLIC_ROUTES:  # frontend only exists after a build
        expected -= {("GET", "/{path:path}"), ("HEAD", "/{path:path}")}
    assert expected == PUBLIC_ROUTES


@pytest.mark.parametrize(("method", "path"), PROTECTED_ROUTES, ids=lambda v: str(v))
def test_nfr1_every_protected_route_answers_401_without_login(
    client: TestClient, method: str, path: str
):
    url = re.sub(r"\{[^}]+\}", "1", path)  # fill path parameters
    response = client.request(method, url)
    assert response.status_code == 401, response.text


def test_route_walk_finds_the_routers():
    """Guard against the walk silently finding nothing (e.g. after a FastAPI update)."""
    assert ("POST", "/api/auth/login") in PUBLIC_ROUTES
    assert ("GET", "/api/me") in PROTECTED_ROUTES


def test_unknown_api_route_is_404_for_logged_in_users(client: TestClient, outbox: Outbox):
    sign_up(client, outbox)
    for method in ["GET", "POST", "DELETE"]:
        assert client.request(method, "/api/does-not-exist").status_code == 404


def test_cross_site_post_is_blocked(client: TestClient):
    response = client.post(
        "/api/auth/login",
        json={"email": "a@student.unisg.ch", "password": "x"},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403


def test_tick_needs_the_secret(client: TestClient):
    assert client.post("/internal/tick").status_code == 403
    assert client.post("/internal/tick", headers={"X-Tick-Secret": "wrong"}).status_code == 403
    # The secret from the settings, not a literal: CI sets its own TICK_SECRET.
    secret = get_settings().tick_secret
    ok = client.post("/internal/tick", headers={"X-Tick-Secret": secret})
    assert ok.status_code == 200


def test_frontend_is_served_but_never_for_api_paths(tmp_path, monkeypatch):
    """Review of PR #2, findings R6 and R7: with a built frontend (and without an assets
    folder), unknown pages get index.html, /api paths never do."""
    from app.main import create_app

    (tmp_path / "index.html").write_text("<html>Sankt Ready</html>")
    monkeypatch.setattr(get_settings(), "static_dir", tmp_path)
    built = TestClient(create_app())
    assert "Sankt Ready" in built.get("/overview").text
    assert built.head("/confirm?token=abc").status_code == 200  # Outlook's link scanner
    for method in ["GET", "POST"]:
        response = built.request(method, "/api/does-not-exist")
        assert response.status_code == 401
        assert response.headers["content-type"] == "application/json"


def test_api_docs_are_off_unless_development(monkeypatch):
    """Review of package B: the safe default hides /api/docs (NFR-1)."""
    from app.main import create_app

    monkeypatch.setattr(get_settings(), "environment", "production")
    assert create_app().openapi_url is None
    monkeypatch.setattr(get_settings(), "environment", "development")
    assert create_app().openapi_url == "/api/openapi.json"


def test_development_accepts_localhost_and_127_0_0_1(monkeypatch, engine):
    """The new app gets the SQLite database of the fixtures as well; without the override it
    connected to DATABASE_URL and failed whenever no local Postgres ran (review of PR #3)."""
    from app.db import get_db
    from app.main import create_app

    monkeypatch.setattr(get_settings(), "environment", "development")
    monkeypatch.setattr(get_settings(), "app_base_url", "http://localhost:5173")
    dev_app = create_app()

    def sqlite_db():
        with Session(engine) as session:
            yield session

    dev_app.dependency_overrides[get_db] = sqlite_db
    dev = TestClient(dev_app)
    body = {"email": "a@student.unisg.ch", "password": "x"}
    for origin in ["http://localhost:5173", "http://127.0.0.1:5173"]:
        response = dev.post("/api/auth/login", json=body, headers={"Origin": origin})
        assert response.status_code == 401, origin  # wrong password, but not blocked (403)
