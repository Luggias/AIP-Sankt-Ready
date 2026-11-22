from fastapi.testclient import TestClient


def test_health(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_unknown_api_route_needs_login_first(client: TestClient):
    """Visitors cannot probe which API routes exist: 401 before 404."""
    assert client.get("/api/does-not-exist").status_code == 401
    assert client.post("/api/does-not-exist").status_code == 401


def test_firm_suggestions_are_public(client: TestClient):
    response = client.get("/api/firms")
    assert response.status_code == 200
    assert "McKinsey" in response.json()
