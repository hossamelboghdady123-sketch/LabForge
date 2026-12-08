# LabForge — Enterprise DevOps & Platform Engineering Ecosystem

LabForge is a self-service internal developer platform designed to
automate application environment provisioning, deployment, monitoring,
and lifecycle management.

## Project Vision

Developers can request Development or Staging environments through
a central portal instead of depending on manual infrastructure tasks.

## Core Capabilities

- Self-service environment requests
- Automated infrastructure provisioning
- Automated application deployment
- Environment status and lifecycle management
- Monitoring and operational visibility
- Environment cleanup and resource management
- CI/CD and GitOps workflows

## Technology Areas

- Linux and Bash
- Git and GitHub
- Docker and Docker Compose
- Jenkins and Azure DevOps
- Python and FastAPI
- Java and Maven
- PostgreSQL and Redis
- AWS and Terraform
- Ansible
- Kubernetes, Helm and Argo CD
- Prometheus, Grafana and CloudWatch
- K6 load testing

## Project Scope

This is a DevOps and Platform Engineering project.
It does not include DevSecOps or OpenShift.

## Environments

- Development
- Staging

## Architecture

See [Architecture Documentation](docs/architecture/architecture.md).

## Kubernetes Deployment

LabForge has been deployed and validated on a local Kubernetes cluster
using K3s.

### Kubernetes Components

- **API:** FastAPI deployment with readiness and liveness probes.
- **Frontend:** React application served by Nginx.
- **Worker:** Background provisioning worker deployment.
- **Services:** ClusterIP for internal API access and NodePort for frontend access.
- **Namespace:** `labforge`

### Deployment Details

- Kubernetes manifests are maintained in the `k8s/` directory.
- Container images are built with Docker and imported into the K3s containerd runtime.
- Deployments use commit-based image tags.
- PostgreSQL remains in its existing Docker container and persistent volume.
- API and Worker connect to PostgreSQL through the local host network.
- Frontend is exposed through NodePort `30080`.

### Access

- Frontend: `http://<k3s-node-ip>:30080`
- API: `http://<k3s-node-ip>:8000`
- Health endpoint: `/health`

### End-to-End Validation

The local K3s deployment was tested by:

1. Creating a Development environment through the API.
2. Requesting a provisioning job.
3. Processing the job using the Kubernetes Worker.
4. Verifying that the job completed successfully.
5. Confirming that the environment reached the `ready` state.

The tested provisioning job completed successfully in one attempt.
---

## Documentation

Detailed project documentation:

### Architecture & CI/CD
- [System Architecture](docs/architecture/architecture.md)
- [CI/CD and GitOps Workflow](docs/architecture/cicd-gitops.md)

### Operations
- [Monitoring and Alerting](docs/operations/monitoring.md)
- [Infrastructure as Code](docs/operations/infrastructure-as-code.md)
- [Operations Runbook](docs/operations/runbook.md)
