# CI/CD and GitOps Workflow

## Overview

LabForge uses Jenkins for Continuous Integration and Docker image builds.
Argo CD manages Kubernetes deployments using GitOps configuration stored in Git.

## Jenkins Pipeline

The Jenkins pipeline contains these stages:

1. Verify SCM Checkout
2. Python Setup
3. API Tests
4. Worker Tests
5. Integration Tests
6. Frontend CI
7. Ansible Infrastructure Validation
8. Docker Image Build
9. Worker Reliability Integration
10. GitOps Image Update

## Container Images

Jenkins builds versioned images for:

- Platform API
- Developer Portal
- Provisioning Worker

Commit-based image tags provide traceability between source code and container images.

## GitOps Configuration

The GitOps configuration is maintained in the gitops branch.

Argo CD application:

- Application: labforge
- Repository: https://github.com/hossamelboghdady123-sketch/LabForge.git
- Branch: gitops
- Path: helm/labforge
- Destination namespace: labforge

The Helm chart defines the API, frontend, and worker Kubernetes workloads.

## Deployment Workflow

1. A source code change is committed.
2. Jenkins checks out the repository.
3. Automated API, worker, integration, and frontend checks run.
4. Jenkins builds versioned Docker images.
5. The GitOps image references are updated.
6. The updated GitOps configuration is pushed to Git.
7. Argo CD detects the desired-state change.
8. Argo CD synchronizes the Helm resources into K3s.

## Responsibilities

- Jenkins: source validation, testing, and image builds.
- Docker: application container packaging.
- Git: versioned desired deployment configuration.
- Helm: Kubernetes resource templates.
- Argo CD: GitOps synchronization.
- K3s: local Kubernetes runtime.
