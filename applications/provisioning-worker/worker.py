import logging
import os
import time

from datetime import datetime, timezone

from sqlalchemy import text

from app.database import SessionLocal
from app.models import Environment, ProvisioningJob


POLL_INTERVAL_SECONDS = int(
    os.getenv("POLL_INTERVAL_SECONDS", "5")
)

SIMULATION_SECONDS = int(
    os.getenv("SIMULATION_SECONDS", "3")
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("labforge-worker")


def claim_next_job():
    """
    Atomically claim one pending job.
    SKIP LOCKED allows multiple workers to run safely.
    """

    with SessionLocal() as db:
        with db.begin():

            job = (
                db.query(ProvisioningJob)
                .filter(ProvisioningJob.status == "pending")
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
                job.finished_at = datetime.now(timezone.utc)
                job.error_message = "Environment not found"
                return None

            job.status = "running"
            job.attempts += 1
            job.started_at = datetime.now(timezone.utc)
            job.error_message = None

            environment.status = "provisioning"

            job_id = job.id
            environment_id = environment.id

            logger.info(
                "Claimed job %s for environment %s",
                job_id,
                environment_id
            )

        return {
            "job_id": job_id,
            "environment_id": environment_id
        }


def execute_provisioning(environment_id):
    """
    Local simulation only.
    No AWS or real infrastructure is created here.
    """

    logger.info(
        "Starting simulated provisioning for %s",
        environment_id
    )

    time.sleep(SIMULATION_SECONDS)

    logger.info(
        "Simulated provisioning completed for %s",
        environment_id
    )


def mark_job_completed(job_id, environment_id):
    with SessionLocal() as db:
        with db.begin():

            job = db.query(ProvisioningJob).filter(
                ProvisioningJob.id == job_id
            ).with_for_update().first()

            environment = db.query(Environment).filter(
                Environment.id == environment_id
            ).first()

            if job is None or environment is None:
                raise RuntimeError(
                    "Job or environment disappeared during execution"
                )

            if job.status != "running":
                raise RuntimeError(
                    f"Unexpected job status: {job.status}"
                )

            job.status = "completed"
            job.finished_at = datetime.now(timezone.utc)
            job.error_message = None

            environment.status = "ready"

    logger.info("Job %s completed successfully", job_id)


def mark_job_failed(job_id, environment_id, error):
    with SessionLocal() as db:
        with db.begin():

            job = db.query(ProvisioningJob).filter(
                ProvisioningJob.id == job_id
            ).with_for_update().first()

            environment = db.query(Environment).filter(
                Environment.id == environment_id
            ).first()

            if job is not None:
                job.status = "failed"
                job.finished_at = datetime.now(timezone.utc)
                job.error_message = str(error)[:5000]

            if environment is not None:
                environment.status = "failed"

    logger.error(
        "Job %s failed: %s",
        job_id,
        error
    )


def process_job(job_data):
    job_id = job_data["job_id"]
    environment_id = job_data["environment_id"]

    try:
        execute_provisioning(environment_id)

        mark_job_completed(
            job_id,
            environment_id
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
                error
            )
        except Exception:
            logger.exception(
                "Could not update failed job %s",
                job_id
            )


def run_worker():
    logger.info("LabForge Provisioning Worker started")
    logger.info(
        "Polling interval: %s seconds",
        POLL_INTERVAL_SECONDS
    )

    while True:
        try:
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
