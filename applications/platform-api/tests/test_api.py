from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_check():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_platform_info():
    response = client.get("/api/v1/platform/info")

    assert response.status_code == 200
    assert response.json()["platform"] == "LabForge"


def test_create_environment():
    response = client.post(
        "/api/v1/environments",
        json={
            "name": "test-environment",
            "environment_type": "development",
            "owner": "hossam"
        }
    )

    assert response.status_code == 201
    assert response.json()["name"] == "test-environment"
    assert response.json()["status"] == "requested"


def test_list_environments():
    response = client.get("/api/v1/environments")

    assert response.status_code == 200
    assert "environments" in response.json()


def test_environment_not_found():
    response = client.get(
        "/api/v1/environments/invalid-id"
    )

    assert response.status_code == 404
