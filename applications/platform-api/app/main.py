from datetime import datetime, timezone
from uuid import uuid4
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field


app = FastAPI(
    title="LabForge Platform API",
    description="Self-service Developer Platform",
    version="1.0.0"
)

# Temporary in-memory storage.
# PostgreSQL integration will be added in the next phase.
environments = {}


class EnvironmentRequest(BaseModel):
    name: str = Field(min_length=3, max_length=50)
    environment_type: Literal["development", "staging"]
    owner: str = Field(min_length=2, max_length=100)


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
def create_environment(request: EnvironmentRequest):
    environment_id = str(uuid4())

    environment = {
        "id": environment_id,
        "name": request.name,
        "environment_type": request.environment_type,
        "owner": request.owner,
        "status": "requested",
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    environments[environment_id] = environment

    return environment


@app.get("/api/v1/environments")
def list_environments():
    return {
        "total": len(environments),
        "environments": list(environments.values())
    }


@app.get("/api/v1/environments/{environment_id}")
def get_environment(environment_id: str):
    environment = environments.get(environment_id)

    if environment is None:
        raise HTTPException(
            status_code=404,
            detail="Environment not found"
        )

    return environment
