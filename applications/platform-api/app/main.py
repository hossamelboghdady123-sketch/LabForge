from datetime import datetime, timezone
from uuid import uuid4
from typing import Literal

from fastapi import FastAPI, HTTPException, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Environment


app = FastAPI(
    title="LabForge Platform API",
    description="Self-service Developer Platform",
    version="1.0.0"
)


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
