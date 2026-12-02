from datetime import datetime, timezone
from uuid import uuid4
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Depends, Response, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db, Base, engine
from app.models import Environment, ProvisioningJob, EnvironmentActivityLog


app = FastAPI(
    title="LabForge Platform API",
    description="Self-service Developer Platform",
    version="1.0.0"
)


@app.on_event("startup")
def initialize_database_tables():
    Base.metadata.create_all(bind=engine)


class EnvironmentRequest(BaseModel):
    name: str = Field(min_length=3, max_length=50)
    environment_type: Literal["development", "staging"]
    owner: str = Field(min_length=2, max_length=100)


class EnvironmentStatusUpdate(BaseModel):
    status: Literal[
        "provisioning",
        "ready",
        "failed"
    ]


def record_environment_activity(
    db: Session,
    environment_id: str,
    action: str,
    message: str,
    status: str = "accepted"
):
    activity = EnvironmentActivityLog(
        id=str(uuid4()),
        environment_id=environment_id,
        action=action,
        status=status,
        message=message
    )
    db.add(activity)
    return activity


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "labforge-platform-api"
    }


@app.get("/api/v1/platform/info")
def platform_info():
    return {
        "platform": "LabForge",
        "description": "Enterprise DevOps Platform",
        "version": "1.0.0",
        "supported_environments": [
            "development",
            "staging"
        ]
    }


@app.post("/api/v1/environments", status_code=201)
def create_environment(
    request: EnvironmentRequest,
    db: Session = Depends(get_db)
):
    environment = Environment(
        id=str(uuid4()),
        name=request.name,
        environment_type=request.environment_type,
        owner=request.owner,
        status="requested",
        created_at=datetime.now(timezone.utc)
    )

    db.add(environment)
    db.commit()
    db.refresh(environment)

    return {
        "id": environment.id,
        "name": environment.name,
        "environment_type": environment.environment_type,
        "owner": environment.owner,
        "status": environment.status,
        "created_at": environment.created_at.isoformat()
    }


@app.get("/api/v1/environments")
def list_environments(db: Session = Depends(get_db)):
    environments = db.query(Environment).order_by(
        Environment.created_at.desc()
    ).all()

    return {
        "total": len(environments),
        "environments": [
            {
                "id": env.id,
                "name": env.name,
                "environment_type": env.environment_type,
                "owner": env.owner,
                "status": env.status,
                "created_at": env.created_at.isoformat()
            }
            for env in environments
        ]
    }


@app.get("/api/v1/environments/{environment_id}")
def get_environment(
    environment_id: str,
    db: Session = Depends(get_db)
):
    environment = db.query(Environment).filter(
        Environment.id == environment_id
    ).first()

    if environment is None:
        raise HTTPException(
            status_code=404,
            detail="Environment not found"
        )

    return {
        "id": environment.id,
        "name": environment.name,
        "environment_type": environment.environment_type,
        "owner": environment.owner,
        "status": environment.status,
        "created_at": environment.created_at.isoformat()
    }


@app.put("/api/v1/environments/{environment_id}")
def update_environment(
    environment_id: str,
    request: EnvironmentRequest,
    db: Session = Depends(get_db)
):
    environment = db.query(Environment).filter(
        Environment.id == environment_id
    ).first()

    if environment is None:
        raise HTTPException(
            status_code=404,
            detail="Environment not found"
        )

    environment.name = request.name
    environment.environment_type = request.environment_type
    environment.owner = request.owner

    db.commit()
    db.refresh(environment)

    return {
        "id": environment.id,
        "name": environment.name,
        "environment_type": environment.environment_type,
        "owner": environment.owner,
        "status": environment.status,
        "created_at": environment.created_at.isoformat()
    }


@app.delete(
    "/api/v1/environments/{environment_id}",
    status_code=204
)
def delete_environment(
    environment_id: str,
    db: Session = Depends(get_db)
):
    environment = db.query(Environment).filter(
        Environment.id == environment_id
    ).first()

    if environment is None:
        raise HTTPException(
            status_code=404,
            detail="Environment not found"
        )

    db.delete(environment)
    db.commit()

    return Response(status_code=204)


ALLOWED_TRANSITIONS = {
    "requested": ["provisioning"],
    "provisioning": ["ready", "failed"],
    "failed": ["provisioning"],
    "ready": []
}


@app.patch("/api/v1/environments/{environment_id}/status")
def update_environment_status(
    environment_id: str,
    request: EnvironmentStatusUpdate,
    db: Session = Depends(get_db)
):
    environment = db.query(Environment).filter(
        Environment.id == environment_id
    ).first()

    if environment is None:
        raise HTTPException(
            status_code=404,
            detail="Environment not found"
        )

    allowed_statuses = ALLOWED_TRANSITIONS.get(
        environment.status, []
    )

    if request.status not in allowed_statuses:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Cannot transition from "
                f"{environment.status} to {request.status}"
            )
        )

    environment.status = request.status

    db.commit()
    db.refresh(environment)

    return {
        "id": environment.id,
        "name": environment.name,
        "status": environment.status,
        "message": "Environment status updated successfully"
    }


@app.post(
    "/api/v1/environments/{environment_id}/provision",
    status_code=202
)
def request_environment_provisioning(
    environment_id: str,
    db: Session = Depends(get_db)
):
    environment = db.query(Environment).filter(
        Environment.id == environment_id
    ).first()

    if environment is None:
        raise HTTPException(
            status_code=404,
            detail="Environment not found"
        )

    if environment.status not in ["requested", "failed"]:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Cannot request provisioning "
                f"for environment with status {environment.status}"
            )
        )

    active_job = db.query(ProvisioningJob).filter(
        ProvisioningJob.environment_id == environment_id,
        ProvisioningJob.status.in_(["pending", "running"])
    ).first()

    if active_job is not None:
        raise HTTPException(
            status_code=409,
            detail="An active provisioning job already exists"
        )

    job = ProvisioningJob(
        id=str(uuid4()),
        environment_id=environment_id,
        status="pending",
        attempts=0
    )

    db.add(job)
    record_environment_activity(
        db,
        environment_id,
        "provision",
        f"Provisioning job {job.id} was queued."
    )
    db.commit()
    db.refresh(job)

    return {
        "job_id": job.id,
        "environment_id": job.environment_id,
        "status": job.status,
        "message": "Provisioning job queued successfully"
    }




@app.post(
    "/api/v1/environments/{environment_id}/restart",
    status_code=202
)
def restart_environment(
    environment_id: str,
    db: Session = Depends(get_db)
):
    environment = db.query(Environment).filter(
        Environment.id == environment_id
    ).first()

    if environment is None:
        raise HTTPException(status_code=404, detail="Environment not found")

    if environment.status != "ready":
        raise HTTPException(
            status_code=409,
            detail="Only ready environments can be restarted"
        )

    active_job = db.query(ProvisioningJob).filter(
        ProvisioningJob.environment_id == environment_id,
        ProvisioningJob.status.in_(["pending", "running"])
    ).first()

    if active_job is not None:
        raise HTTPException(
            status_code=409,
            detail="An active provisioning job already exists"
        )

    job = ProvisioningJob(
        id=str(uuid4()),
        environment_id=environment_id,
        status="pending",
        attempts=0
    )

    environment.status = "provisioning"
    db.add(job)

    record_environment_activity(
        db,
        environment_id,
        "restart",
        f"Environment restart requested. New provisioning job: {job.id}."
    )

    db.commit()
    db.refresh(job)

    return {
        "job_id": job.id,
        "environment_id": environment_id,
        "status": job.status,
        "message": "Environment restart queued successfully"
    }


@app.post(
    "/api/v1/jobs/{job_id}/retry",
    status_code=202
)
def retry_failed_job(
    job_id: str,
    db: Session = Depends(get_db)
):
    failed_job = db.query(ProvisioningJob).filter(
        ProvisioningJob.id == job_id
    ).first()

    if failed_job is None:
        raise HTTPException(
            status_code=404,
            detail="Provisioning job not found"
        )

    if failed_job.status != "failed":
        raise HTTPException(
            status_code=409,
            detail="Only failed jobs can be retried"
        )

    environment = db.query(Environment).filter(
        Environment.id == failed_job.environment_id
    ).first()

    if environment is None:
        raise HTTPException(
            status_code=404,
            detail="Environment not found"
        )

    if environment.status != "failed":
        raise HTTPException(
            status_code=409,
            detail="Environment must be in failed state before retry"
        )

    active_job = db.query(ProvisioningJob).filter(
        ProvisioningJob.environment_id == environment.id,
        ProvisioningJob.status.in_(["pending", "running"])
    ).first()

    if active_job is not None:
        raise HTTPException(
            status_code=409,
            detail="An active provisioning job already exists"
        )

    # Preserve the failed job as historical evidence.
    new_job = ProvisioningJob(
        id=str(uuid4()),
        environment_id=environment.id,
        status="pending",
        attempts=0
    )

    environment.status = "provisioning"
    db.add(new_job)

    record_environment_activity(
        db,
        environment.id,
        "retry",
        f"Retry requested for failed job {failed_job.id}. "
        f"New provisioning job: {new_job.id}."
    )

    db.commit()
    db.refresh(new_job)

    return {
        "job_id": new_job.id,
        "previous_job_id": failed_job.id,
        "environment_id": environment.id,
        "status": new_job.status,
        "message": "Failed job retry queued successfully"
    }


@app.get("/api/v1/environments/{environment_id}/activity")
def list_environment_activity(
    environment_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db)
):
    environment = db.query(Environment).filter(
        Environment.id == environment_id
    ).first()

    if environment is None:
        raise HTTPException(status_code=404, detail="Environment not found")

    query = db.query(EnvironmentActivityLog).filter(
        EnvironmentActivityLog.environment_id == environment_id
    )

    total = query.count()

    activities = query.order_by(
        EnvironmentActivityLog.created_at.desc()
    ).offset(offset).limit(limit).all()

    return {
        "environment_id": environment_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "activities": [
            {
                "id": item.id,
                "action": item.action,
                "status": item.status,
                "message": item.message,
                "created_at": (
                    item.created_at.isoformat()
                    if item.created_at else None
                )
            }
            for item in activities
        ]
    }


@app.get("/api/v1/jobs")
def list_provisioning_jobs(
    status: Optional[str] = Query(default=None),
    environment_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db)
):
    query = (
        db.query(ProvisioningJob, Environment.name)
        .join(
            Environment,
            ProvisioningJob.environment_id == Environment.id
        )
    )

    if status is not None:
        query = query.filter(ProvisioningJob.status == status)

    if environment_id is not None:
        query = query.filter(
            ProvisioningJob.environment_id == environment_id
        )

    total = query.count()

    results = (
        query
        .order_by(
            ProvisioningJob.created_at.desc(),
            ProvisioningJob.id.desc()
        )
        .offset(offset)
        .limit(limit)
        .all()
    )

    jobs = []

    for job, environment_name in results:
        jobs.append({
            "job_id": job.id,
            "environment_id": job.environment_id,
            "environment_name": environment_name,
            "status": job.status,
            "attempts": job.attempts,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None,
            "error_message": job.error_message
        })

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "jobs": jobs
    }


@app.get("/api/v1/jobs/{job_id}")
def get_provisioning_job(
    job_id: str,
    db: Session = Depends(get_db)
):
    job = db.query(ProvisioningJob).filter(
        ProvisioningJob.id == job_id
    ).first()

    if job is None:
        raise HTTPException(
            status_code=404,
            detail="Provisioning job not found"
        )

    return {
        "job_id": job.id,
        "environment_id": job.environment_id,
        "status": job.status,
        "attempts": job.attempts,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "error_message": job.error_message
    }
