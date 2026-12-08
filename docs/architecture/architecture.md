# LabForge Platform Architecture

## Overview

LabForge is a self-service Internal Developer Platform (IDP) running on a local RHEL 9 virtual machine.

It provides a developer portal for requesting and tracking application environments.

## Main Components

### Developer Portal
- React-based web interface.
- Allows developers to request environments.
- Displays environment and provisioning job status.

### Platform API
- Python FastAPI application.
- Exposes REST API endpoints.
- Manages environments, provisioning jobs, and activity records.
- Uses PostgreSQL for persistent data.

### Provisioning Worker
- Processes background provisioning jobs.
- Supports retries, job leases, and failure handling.
- Updates environment and job lifecycle states.

### Data Layer
- PostgreSQL stores platform data.
- API and worker connect to PostgreSQL through the internal container network.

### Container Runtime and Kubernetes
- RHEL 9 virtual machine.
- Docker builds and runs container images.
- K3s provides the local Kubernetes cluster.
- Helm packages Kubernetes resources.
- Kubernetes manages API, frontend, and worker workloads.

### CI/CD and GitOps
- Jenkins executes the CI/CD pipeline.
- Docker images are built with commit-based tags.
- Git stores the GitOps configuration.
- Argo CD synchronizes Helm resources into the labforge namespace.

### Monitoring
- Prometheus collects metrics.
- Grafana provides dashboards.
- Alertmanager handles Prometheus alerts.
- kube-prometheus-stack provides the monitoring stack.

### Infrastructure Automation
- Terraform local provider generates the Ansible inventory.
- Ansible validates the local VM and frontend health endpoint.
- Terraform and Ansible currently perform local validation, not cloud provisioning.

## Environment Lifecycle

1. Developer submits an environment request.
2. Platform API validates and stores the request.
3. A provisioning job is created.
4. The worker claims and processes the job.
5. The worker updates the job and environment status.
6. The portal displays the latest status.
7. Failed jobs can be retried.

Implemented lifecycle states include requested, provisioning, ready, and failed.

## Kubernetes Workloads

The Helm chart is maintained in helm/labforge and defines:
- API Deployment and Service.
- Frontend Deployment and Service.
- Worker Deployment.

The frontend is exposed through a Kubernetes NodePort service.

## Design Principles

- Self-service developer experience.
- Automation over repetitive manual operations.
- Repeatable container image builds.
- GitOps-based deployments.
- Observable platform operations.
- Reliable background job processing.
- Separation of CI and CD responsibilities.
