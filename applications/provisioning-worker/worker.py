import logging
import os
import time
import threading

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import or_, and_

from app.database import SessionLocal
from app.models import Environment, ProvisioningJob


POLL_INTERVAL_SECONDS = int(os.getenv("POLL_INTERVAL_SECONDS", "5"))
SIMULATION_SECONDS = int(os.getenv("SIMULATION_SECONDS", "3"))
LEASE_DURATION_SECONDS = int(os.getenv("LEASE_DURATION_SECONDS", "60"))
LEASE_RENEW_INTERVAL_SECONDS = int(
    os.getenv("LEASE_RENEW_INTERVAL_SECONDS", "20")
)
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "3"))
FAIL_UNTIL_ATTEMPT = int(os.getenv("FAIL_UNTIL_ATTEMPT", "0"))


if LEASE_DURATION_SECONDS <= LEASE_RENEW_INTERVAL_SECONDS:
    raise ValueError(
        "LEASE_DURATION_SECONDS must be greater than "
        "LEASE_RENEW_INTERVAL_SECONDS"
    )

if MAX_ATTEMPTS < 1:
    raise ValueError("MAX_ATTEMPTS must be at least 1")


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("labforge-worker")


def utc_now():
    return datetime.now(timezone.utc)


def claim_next_job():
    """
    Atomically claim a pending job or an expired running job.
    Each claim receives a unique ownership token.
    """

    with SessionLocal() as db:
        with db.begin():

            now = utc_now()

            job = (
                db.query(ProvisioningJob)
                .filter(
                    or_(
                        ProvisioningJob.status == "pending",
                        and_(
                            ProvisioningJob.status == "running",
                            ProvisioningJob.lease_expires_at <= now
                        )
                    ),
                    ProvisioningJob.attempts < MAX_ATTEMPTS
                )
                .order_by(ProvisioningJob.created_at.asc())
                .with_for_update(skip_locked=True)
                .first()
            )

            if job is None:
                return None

            environment = db.query(Environment).filter(
                Environment.id == job.environment_id
            ).first()

            if environment is None:
                job.status = "failed"
                job.finished_at = now
                job.error_message = "Environment not found"
                job.lease_owner = None
                job.lease_expires_at = None
                return None

            owner = str(uuid4())

            job.status = "running"
            job.attempts += 1
            job.started_at = now
            job.finished_at = None
            job.error_message = None
            job.lease_owner = owner
            job.lease_expires_at = now + timedelta(
                seconds=LEASE_DURATION_SECONDS
            )

            environment.status = "provisioning"

            result = {
                "job_id": job.id,
                "environment_id": job.environment_id,
                "lease_owner": owner,
                "attempts": job.attempts
            }

            logger.info(
                "Claimed job %s, attempt %s/%s",
                job.id,
                job.attempts,
                MAX_ATTEMPTS
            )

            return result


def recover_exhausted_jobs():
    """
    Permanently fail jobs whose lease expired after the final attempt.
    """

    with SessionLocal() as db:
        with db.begin():

            now = utc_now()

            jobs = (
                db.query(ProvisioningJob)
                .filter(
                    ProvisioningJob.status == "running",
                    ProvisioningJob.lease_expires_at <= now,
                    ProvisioningJob.attempts >= MAX_ATTEMPTS
                )
                .with_for_update(skip_locked=True)
                .all()
            )

            for job in jobs:
                job.status = "failed"
                job.finished_at = now
                job.error_message = (
                    "Lease expired after maximum attempts"
                )
                job.lease_owner = None
                job.lease_expires_at = None

                environment = db.query(Environment).filter(
                    Environment.id == job.environment_id
                ).first()

                if environment is not None:
                    environment.status = "failed"

                logger.error(
                    "Job %s permanently failed: maximum attempts reached",
                    job.id
                )

            return len(jobs)


def renew_lease(job_id, owner, lost_lease):
    """
    Renew the lease while this worker still owns the job.
    """

    while not lost_lease.wait(LEASE_RENEW_INTERVAL_SECONDS):
        try:
            with SessionLocal() as db:
                with db.begin():

                    now = utc_now()

                    updated = (
                        db.query(ProvisioningJob)
                        .filter(
                            ProvisioningJob.id == job_id,
                            ProvisioningJob.status == "running",
                            ProvisioningJob.lease_owner == owner
                        )
                        .update(
                            {
                                ProvisioningJob.lease_expires_at:
                                    now + timedelta(
                                        seconds=LEASE_DURATION_SECONDS
                                    )
                            },
                            synchronize_session=False
                        )
                    )

                    if updated != 1:
                        lost_lease.set()
                        logger.warning(
                            "Lease ownership lost for job %s",
                            job_id
                        )
                        return

            logger.info("Lease renewed for job %s", job_id)

        except Exception:
            logger.exception("Lease renewal failed for job %s", job_id)
            lost_lease.set()
            return


def execute_provisioning(environment_id, attempt_number):
    """
    Local simulation only.
    No AWS or real infrastructure is created here.
    """

    logger.info(
        "Starting simulated provisioning for %s",
        environment_id
    )

    time.sleep(SIMULATION_SECONDS)

    if attempt_number <= FAIL_UNTIL_ATTEMPT:
        raise RuntimeError(
            f"Intentional test failure on attempt {attempt_number}"
        )

    logger.info(
        "Simulated provisioning completed for %s",
        environment_id
    )


def mark_job_completed(job_id, environment_id, owner):
    with SessionLocal() as db:
        with db.begin():

            now = utc_now()

            updated = (
                db.query(ProvisioningJob)
                .filter(
                    ProvisioningJob.id == job_id,
                    ProvisioningJob.status == "running",
                    ProvisioningJob.lease_owner == owner
                )
                .update(
                    {
                        ProvisioningJob.status: "completed",
                        ProvisioningJob.finished_at: now,
                        ProvisioningJob.error_message: None,
                        ProvisioningJob.lease_owner: None,
                        ProvisioningJob.lease_expires_at: None
                    },
                    synchronize_session=False
                )
            )

            if updated != 1:
                raise RuntimeError(
                    "Worker no longer owns this provisioning job"
                )

            environment = db.query(Environment).filter(
                Environment.id == environment_id
            ).first()

            if environment is None:
                raise RuntimeError("Environment not found")

            environment.status = "ready"

    logger.info("Job %s completed successfully", job_id)


def mark_job_failed(job_id, environment_id, owner, error):
    with SessionLocal() as db:
        with db.begin():

            job = (
                db.query(ProvisioningJob)
                .filter(
                    ProvisioningJob.id == job_id,
                    ProvisioningJob.status == "running",
                    ProvisioningJob.lease_owner == owner
                )
                .with_for_update()
                .first()
            )

            if job is None:
                logger.warning(
                    "Cannot update job %s: ownership was lost",
                    job_id
                )
                return

            now = utc_now()

            job.error_message = str(error)[:5000]
            job.lease_owner = None
            job.lease_expires_at = None

            environment = db.query(Environment).filter(
                Environment.id == environment_id
            ).first()

            if job.attempts < MAX_ATTEMPTS:
                job.status = "pending"
                job.finished_at = None

                logger.warning(
                    "Job %s scheduled for retry (%s/%s)",
                    job_id,
                    job.attempts,
                    MAX_ATTEMPTS
                )

            else:
                job.status = "failed"
                job.finished_at = now

                logger.error(
                    "Job %s permanently failed after %s attempts",
                    job_id,
                    job.attempts
                )

            if environment is not None:
                environment.status = "failed"


def process_job(job_data):
    job_id = job_data["job_id"]
    environment_id = job_data["environment_id"]
    owner = job_data["lease_owner"]

    lost_lease = threading.Event()

    heartbeat = threading.Thread(
        target=renew_lease,
        args=(job_id, owner, lost_lease),
        daemon=True
    )

    heartbeat.start()

    try:
        execute_provisioning(environment_id, job_data['attempts'])

        if lost_lease.is_set():
            raise RuntimeError("Lease ownership lost during execution")

        mark_job_completed(
            job_id,
            environment_id,
            owner
        )

    except Exception as error:
        logger.exception(
            "Provisioning execution failed for job %s",
            job_id
        )

        try:
            mark_job_failed(
                job_id,
                environment_id,
                owner,
                error
            )
        except Exception:
            logger.exception(
                "Could not update failed job %s",
                job_id
            )

    finally:
        lost_lease.set()
        heartbeat.join(timeout=LEASE_RENEW_INTERVAL_SECONDS + 2)


def run_worker():
    logger.info("LabForge Provisioning Worker started")
    logger.info("Polling interval: %s seconds", POLL_INTERVAL_SECONDS)
    logger.info("Lease duration: %s seconds", LEASE_DURATION_SECONDS)
    logger.info("Maximum attempts: %s", MAX_ATTEMPTS)

    while True:
        try:
            recovered = recover_exhausted_jobs()

            if recovered:
                logger.info("Recovered %s exhausted jobs", recovered)

            job_data = claim_next_job()

            if job_data is None:
                time.sleep(POLL_INTERVAL_SECONDS)
                continue

            process_job(job_data)

        except Exception:
            logger.exception("Worker loop error")
            time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    try:
        run_worker()
    except KeyboardInterrupt:
        logger.info("Worker stopped")
