from datetime import timedelta
from uuid import uuid4

import pytest

from app.models import Environment, ProvisioningJob
import worker


def create_environment_and_job(
    db_session_factory,
    job_status="pending",
    attempts=0,
    lease_owner=None,
    lease_expires_at=None
):
    environment_id = str(uuid4())
    job_id = str(uuid4())

    with db_session_factory() as db:
        environment = Environment(
            id=environment_id,
            name="test-environment",
            environment_type="development",
            owner="hossam",
            status="requested",
            created_at=worker.utc_now()
        )

        job = ProvisioningJob(
            id=job_id,
            environment_id=environment_id,
            status=job_status,
            attempts=attempts,
            created_at=worker.utc_now(),
            lease_owner=lease_owner,
            lease_expires_at=lease_expires_at
        )

        db.add(environment)
        db.add(job)
        db.commit()

    return environment_id, job_id


def test_claim_pending_job(db_session_factory):
    environment_id, job_id = create_environment_and_job(
        db_session_factory
    )

    result = worker.claim_next_job()

    assert result is not None
    assert result["job_id"] == job_id
    assert result["environment_id"] == environment_id
    assert result["attempts"] == 1
    assert result["lease_owner"] is not None

    with db_session_factory() as db:
        job = db.get(ProvisioningJob, job_id)
        environment = db.get(Environment, environment_id)

        assert job.status == "running"
        assert job.attempts == 1
        assert environment.status == "provisioning"


def test_claim_expired_running_job(db_session_factory):
    old_expiry = worker.utc_now() - timedelta(minutes=5)

    environment_id, job_id = create_environment_and_job(
        db_session_factory,
        job_status="running",
        attempts=1,
        lease_owner="old-worker",
        lease_expires_at=old_expiry
    )

    result = worker.claim_next_job()

    assert result is not None
    assert result["job_id"] == job_id
    assert result["attempts"] == 2
    assert result["lease_owner"] != "old-worker"

    with db_session_factory() as db:
        job = db.get(ProvisioningJob, job_id)

        assert job.status == "running"
        assert job.attempts == 2


def test_recover_exhausted_jobs(db_session_factory):
    old_expiry = worker.utc_now() - timedelta(minutes=5)

    environment_id, job_id = create_environment_and_job(
        db_session_factory,
        job_status="running",
        attempts=3,
        lease_owner="dead-worker",
        lease_expires_at=old_expiry
    )

    worker.recover_exhausted_jobs()

    with db_session_factory() as db:
        job = db.get(ProvisioningJob, job_id)
        environment = db.get(Environment, environment_id)

        assert job.status == "failed"
        assert job.lease_owner is None
        assert job.lease_expires_at is None
        assert job.finished_at is not None
        assert environment.status == "failed"


def test_old_worker_cannot_complete_job(db_session_factory):
    environment_id, job_id = create_environment_and_job(
        db_session_factory,
        job_status="running",
        attempts=1,
        lease_owner="current-worker",
        lease_expires_at=worker.utc_now() + timedelta(minutes=1)
    )

    with pytest.raises(RuntimeError):
        worker.mark_job_completed(
            job_id,
            environment_id,
            "old-worker"
        )

    with db_session_factory() as db:
        job = db.get(ProvisioningJob, job_id)

        assert job.status == "running"
        assert job.lease_owner == "current-worker"


def test_current_worker_can_complete_job(db_session_factory):
    environment_id, job_id = create_environment_and_job(
        db_session_factory,
        job_status="running",
        attempts=1,
        lease_owner="current-worker",
        lease_expires_at=worker.utc_now() + timedelta(minutes=1)
    )

    worker.mark_job_completed(
        job_id,
        environment_id,
        "current-worker"
    )

    with db_session_factory() as db:
        job = db.get(ProvisioningJob, job_id)
        environment = db.get(Environment, environment_id)

        assert job.status == "completed"
        assert job.lease_owner is None
        assert job.lease_expires_at is None
        assert job.finished_at is not None
        assert environment.status == "ready"


@pytest.mark.parametrize(
    "attempts, expected_status",
    [
        (1, "pending"),
        (2, "pending"),
        (3, "failed")
    ]
)
def test_job_failure_retry_limit(
    db_session_factory,
    attempts,
    expected_status
):
    environment_id, job_id = create_environment_and_job(
        db_session_factory,
        job_status="running",
        attempts=attempts,
        lease_owner="current-worker",
        lease_expires_at=worker.utc_now() + timedelta(minutes=1)
    )

    worker.mark_job_failed(
        job_id,
        environment_id,
        "current-worker",
        RuntimeError("Simulated provisioning failure")
    )

    with db_session_factory() as db:
        job = db.get(ProvisioningJob, job_id)
        environment = db.get(Environment, environment_id)

        assert job.status == expected_status
        assert job.error_message is not None
        assert job.lease_owner is None
        assert job.lease_expires_at is None
        assert environment.status == "failed"

        if expected_status == "failed":
            assert job.finished_at is not None
        else:
            assert job.finished_at is None


class StopAfterOneRenewal:
    def __init__(self):
        self.wait_count = 0
        self.stopped = False

    def wait(self, timeout=None):
        self.wait_count += 1
        return self.wait_count > 1 or self.stopped

    def set(self):
        self.stopped = True

    def is_set(self):
        return self.stopped


def test_renew_lease(db_session_factory):
    original_expiry = worker.utc_now() + timedelta(seconds=10)

    environment_id, job_id = create_environment_and_job(
        db_session_factory,
        job_status="running",
        attempts=1,
        lease_owner="current-worker",
        lease_expires_at=original_expiry
    )

    stop_event = StopAfterOneRenewal()

    worker.renew_lease(
        job_id,
        "current-worker",
        stop_event
    )

    with db_session_factory() as db:
        job = db.get(ProvisioningJob, job_id)

        assert job.status == "running"
        assert job.lease_owner == "current-worker"
        assert job.lease_expires_at is not None
        assert (
            job.lease_expires_at.replace(tzinfo=None)
            > original_expiry.replace(tzinfo=None)
        )


def test_renew_lease_detects_lost_ownership(db_session_factory):
    environment_id, job_id = create_environment_and_job(
        db_session_factory,
        job_status="running",
        attempts=1,
        lease_owner="new-worker",
        lease_expires_at=worker.utc_now() + timedelta(minutes=1)
    )

    lost_lease = StopAfterOneRenewal()

    worker.renew_lease(
        job_id,
        "old-worker",
        lost_lease
    )

    assert lost_lease.is_set()

    with db_session_factory() as db:
        job = db.get(ProvisioningJob, job_id)

        assert job.lease_owner == "new-worker"
