import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parents[2]
API_DIR = ROOT / "applications" / "platform-api"
WORKER_DIR = ROOT / "applications" / "provisioning-worker"

sys.path.insert(0, str(API_DIR))
sys.path.insert(0, str(WORKER_DIR))

from app.database import Base
from app import main as api
import worker


@pytest.fixture
def platform():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )

    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    api.app.dependency_overrides[api.get_db] = override_get_db

    original_session_local = worker.SessionLocal
    worker.SessionLocal = TestSessionLocal

    worker.MAX_ATTEMPTS = 3
    worker.SIMULATION_SECONDS = 0
    worker.LEASE_DURATION_SECONDS = 60
    worker.LEASE_RENEW_INTERVAL_SECONDS = 20

    with TestClient(api.app) as client:
        yield client, TestSessionLocal

    api.app.dependency_overrides.clear()
    worker.SessionLocal = original_session_local

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def create_environment(client):
    response = client.post(
        "/api/v1/environments",
        json={
            "name": "integration-test-env",
            "environment_type": "development",
            "owner": "labforge-test",
        },
    )

    assert response.status_code == 201, response.text
    return response.json()


def request_provisioning(client, environment_id):
    response = client.post(
        f"/api/v1/environments/{environment_id}/provision"
    )

    assert response.status_code == 202, response.text
    return response.json()


def get_job(client, job_id):
    response = client.get(f"/api/v1/jobs/{job_id}")
    assert response.status_code == 200, response.text
    return response.json()


def get_environment(client, environment_id):
    response = client.get(
        f"/api/v1/environments/{environment_id}"
    )
    assert response.status_code == 200, response.text
    return response.json()


def claim_and_process():
    job_data = worker.claim_next_job()
    assert job_data is not None
    worker.process_job(job_data)
    return job_data


def test_end_to_end_successful_provisioning(platform):
    client, _ = platform

    environment = create_environment(client)
    environment_id = environment["id"]

    job = request_provisioning(client, environment_id)
    job_id = job["job_id"]

    assert job["status"] == "pending"

    claimed = claim_and_process()

    assert claimed["job_id"] == job_id

    final_job = get_job(client, job_id)
    final_environment = get_environment(client, environment_id)

    assert final_job["status"] == "completed"
    assert final_job["attempts"] == 1
    assert final_job["error_message"] is None
    assert final_job["finished_at"] is not None

    assert final_environment["status"] == "ready"


def test_provisioning_retries_then_succeeds(platform, monkeypatch):
    client, _ = platform

    environment = create_environment(client)
    environment_id = environment["id"]

    job = request_provisioning(client, environment_id)
    job_id = job["job_id"]

    original_execute = worker.execute_provisioning
    execution_count = {"value": 0}

    def fail_first_attempt(environment_id, attempt_number):
        execution_count["value"] += 1

        if execution_count["value"] == 1:
            raise RuntimeError("Simulated first-attempt failure")

        return original_execute(environment_id, attempt_number)

    monkeypatch.setattr(
        worker,
        "execute_provisioning",
        fail_first_attempt,
    )

    claim_and_process()

    after_first_attempt = get_job(client, job_id)

    assert after_first_attempt["status"] == "pending"
    assert after_first_attempt["attempts"] == 1
    assert after_first_attempt["error_message"] is not None

    claim_and_process()

    final_job = get_job(client, job_id)
    final_environment = get_environment(client, environment_id)

    assert final_job["status"] == "completed"
    assert final_job["attempts"] == 2
    assert final_job["error_message"] is None
    assert final_environment["status"] == "ready"


def test_provisioning_permanent_failure(platform, monkeypatch):
    client, _ = platform

    environment = create_environment(client)
    environment_id = environment["id"]

    job = request_provisioning(client, environment_id)
    job_id = job["job_id"]

    def always_fail(environment_id, attempt_number):
        raise RuntimeError("Permanent provisioning failure")

    monkeypatch.setattr(
        worker,
        "execute_provisioning",
        always_fail,
    )

    for _ in range(3):
        claim_and_process()

    final_job = get_job(client, job_id)
    final_environment = get_environment(client, environment_id)

    assert final_job["status"] == "failed"
    assert final_job["attempts"] == 3
    assert final_job["error_message"] is not None
    assert final_job["finished_at"] is not None

    assert final_environment["status"] == "failed"


def test_duplicate_active_provisioning_request_rejected(platform):
    client, _ = platform

    environment = create_environment(client)
    environment_id = environment["id"]

    first_job = request_provisioning(client, environment_id)

    second_response = client.post(
        f"/api/v1/environments/{environment_id}/provision"
    )

    assert first_job["status"] == "pending"
    assert second_response.status_code == 409
