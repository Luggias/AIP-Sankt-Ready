"""www.sanktready.ch forwards to the one address the app runs on (APP_BASE_URL)."""

from fastapi.testclient import TestClient

from app.config import get_settings

BASE = "https://sanktready.ch"


def test_www_forwards_to_app_base_url(monkeypatch, make_app):
    monkeypatch.setattr(get_settings(), "app_base_url", BASE)
    www = TestClient(make_app(), base_url="https://www.sanktready.ch", follow_redirects=False)

    response = www.get("/confirm?token=abc")
    assert response.status_code == 308
    assert response.headers["location"] == f"{BASE}/confirm?token=abc"
    assert www.head("/").headers["location"] == f"{BASE}/"
    # Forwarded before the origin check, which would answer 403 for this origin. 308 keeps
    # the method: a browser follows it with a POST, not a GET.
    login = www.post("/api/auth/login", headers={"Origin": "https://www.sanktready.ch"})
    assert login.status_code == 308


def test_www_with_final_dot_forwards_too(monkeypatch, make_app):
    """Review of PR #21 by CS 2: "www.sanktready.ch." is the same name."""
    monkeypatch.setattr(get_settings(), "app_base_url", BASE)
    www = TestClient(make_app(), base_url="https://www.sanktready.ch.", follow_redirects=False)
    response = www.get("/overview")
    assert response.status_code == 308
    assert response.headers["location"] == f"{BASE}/overview"


def test_other_hosts_are_not_forwarded(monkeypatch, make_app):
    """The tick job and the deploy smoke test call the app by its azurecontainerapps.io name."""
    monkeypatch.setattr(get_settings(), "app_base_url", BASE)
    app = make_app()
    for base_url in [BASE, "https://ca-sanktready.example.azurecontainerapps.io"]:
        client = TestClient(app, base_url=base_url, follow_redirects=False)
        assert client.get("/api/health").status_code == 200, base_url
