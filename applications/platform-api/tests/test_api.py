import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import Base, get_db
from app import models


# Isolated in-memory test database
SQLALCHEMY_DATABASE_URL = "sqlite://"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)

TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client():
    Base.metadata.create_all(bind=engine)

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=engine)


def test_health_check(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_platform_info(client):
    response = client.get("/api/v1/platform/info")

    assert response.status_code == 200
    assert response.json()["platform"] == "LabForge"


def test_create_environment(client):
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


def test_list_environments(client):
    response = client.get("/api/v1/environments")

    assert response.status_code == 200
    assert "environments" in response.json()


def test_environment_not_found(client):
    response = client.get(
        "/api/v1/environments/invalid-id"
    )

    assert response.status_code == 404


def test_update_environment(client):
    create_response = client.post(
        "/api/v1/environments",
        json={
            "name": "dev-environment",
            "environment_type": "development",
            "owner": "hossam"
        }
    )

    environment_id = create_response.json()["id"]

    update_response = client.put(
        f"/api/v1/environments/{environment_id}",
        json={
            "name": "updated-environment",
            "environment_type": "staging",
            "owner": "hossam"
        }
    )

    assert update_response.status_code == 200
    assert update_response.json()["name"] == "updated-environment"
    assert update_response.json()["environment_type"] == "staging"


def test_update_environment_not_found(client):
    response = client.put(
        "/api/v1/environments/invalid-id",
        json={
            "name": "updated-environment",
            "environment_type": "staging",
            "owner": "hossam"
        }
    )

    assert response.status_code == 404


def test_delete_environment(client):
    create_response = client.post(
        "/api/v1/environments",
        json={
            "name": "delete-environment",
            "environment_type": "development",
            "owner": "hossam"
        }
    )

    environment_id = create_response.json()["id"]

    delete_response = client.delete(
        f"/api/v1/environments/{environment_id}"
    )

    assert delete_response.status_code == 204

    get_response = client.get(
        f"/api/v1/environments/{environment_id}"
    )

    assert get_response.status_code == 404


def test_delete_environment_not_found(client):
    response = client.delete(
        "/api/v1/environments/invalid-id"
    )

    assert response.status_code == 404


def create_lifecycle_environment(client):
    response = client.post(
        "/api/v1/environments",
        json={
            "name": "lifecycle-test",
            "environment_type": "development",
            "owner": "hossam"
        }
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_requested_to_provisioning(client):
    environment_id = create_lifecycle_environment(client)

    response = client.patch(
        f"/api/v1/environments/{environment_id}/status",
        json={"status": "provisioning"}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "provisioning"


def test_requested_to_ready_rejected(client):
    environment_id = create_lifecycle_environment(client)

    response = client.patch(
        f"/api/v1/environments/{environment_id}/status",
        json={"status": "ready"}
    )

    assert response.status_code == 409


def test_provisioning_to_ready(client):
    environment_id = create_lifecycle_environment(client)

    client.patch(
        f"/api/v1/environments/{environment_id}/status",
        json={"status": "provisioning"}
    )

    response = client.patch(
        f"/api/v1/environments/{environment_id}/status",
        json={"status": "ready"}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_provisioning_to_failed_and_retry(client):
    environment_id = create_lifecycle_environment(client)

    client.patch(
        f"/api/v1/environments/{environment_id}/status",
        json={"status": "provisioning"}
    )

    failed_response = client.patch(
        f"/api/v1/environments/{environment_id}/status",
        json={"status": "failed"}
    )

    assert failed_response.status_code == 200
    assert failed_response.json()["status"] == "failed"

    retry_response = client.patch(
        f"/api/v1/environments/{environment_id}/status",
        json={"status": "provisioning"}
    )

    assert retry_response.status_code == 200
    assert retry_response.json()["status"] == "provisioning"


def test_lifecycle_environment_not_found(client):
    response = client.patch(
        "/api/v1/environments/non-existent-id/status",
        json={"status": "provisioning"}
    )

    assert response.status_code == 404


def test_invalid_lifecycle_status(client):
    environment_id = create_lifecycle_environment(client)

    response = client.patch(
        f"/api/v1/environments/{environment_id}/status",
        json={"status": "deleted"}
    )

    assert response.status_code == 422
