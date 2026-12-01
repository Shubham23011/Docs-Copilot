
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.main import app
from app.db.base import get_db


client = TestClient(app)


def test_root_endpoint():
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "message": "Welcome to Docs Copilot API",
        "status": "running",
    }


def test_health_endpoint_healthy():
    mock_db = MagicMock()

    def override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_get_db

    try:
        response = client.get("/health")

        assert response.status_code == 200
        assert response.json() == {
            "status": "healthy",
            "database": "connected",
        }
        mock_db.execute.assert_called_once()
    finally:
        app.dependency_overrides.clear()


def test_health_endpoint_unhealthy():
    mock_db = MagicMock()
    mock_db.execute.side_effect = Exception("Database unavailable")

    def override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_get_db

    try:
        response = client.get("/health")

        assert response.status_code == 200
        assert response.json() == {
            "status": "unhealthy",
            "database": "disconnected",
        }
    finally:
        app.dependency_overrides.clear()


def test_auth_me_without_token():
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_auth_me_with_invalid_token():
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401
