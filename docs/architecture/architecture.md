# LabForge Architecture

## 1. Overview

LabForge simulates an internal developer platform (IDP).
It allows developers to request and manage application environments
through a self-service portal.

## 2. Main Components

### Developer Portal
A React web interface where developers can:
- Request an environment
- View environment status
- View deployment information
- Request environment deletion

### Platform API
A Python FastAPI service responsible for:
- Receiving environment requests
- Validating request data
- Managing environment records
- Triggering automation jobs
- Returning environment status

### Automation Engine
Responsible for:
- Infrastructure provisioning
- Application deployment
- Environment updates
- Environment cleanup

### Infrastructure and Runtime
The platform will use:
- AWS
- Terraform
- Ansible
- Docker
- Kubernetes
- Helm
- Argo CD

### Data Layer
- PostgreSQL for persistent platform data
- Redis for background job queue and caching

### CI/CD and GitOps
- Jenkins for pipeline automation
- Azure DevOps for YAML-based CI/CD
- Argo CD for GitOps deployment workflows

### Observability
- Prometheus for metrics collection
- Grafana for dashboards
- CloudWatch for AWS monitoring
- K6 for load testing

## 3. Environment Lifecycle

1. Developer submits an environment request.
2. Platform API stores the request.
3. Automation Engine starts a provisioning job.
4. Terraform provisions required infrastructure.
5. Ansible performs required configuration.
6. Application is deployed.
7. Platform API updates the environment status.
8. Developer accesses the environment URL.
9. Environment can be deleted when no longer needed.

## 4. Environments

- Development
- Staging

## 5. Design Principles

- Automation over manual operations
- Infrastructure as Code
- Repeatable deployments
- Observable systems
- Clear environment lifecycle
- Cost-aware resource management
