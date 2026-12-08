# Infrastructure as Code

## Terraform

LabForge uses Terraform with the `hashicorp/local` provider.

Terraform manages a local file resource that generates:

`ansible/inventory/hosts.yml`

The generated inventory contains the local VM connection, project path,
Kubernetes API endpoint, namespaces, kubeconfig path, and environment.

Terraform does not provision cloud infrastructure or create the K3s cluster.

Configuration files:
- `infrastructure/terraform/main.tf`
- `infrastructure/terraform/variables.tf`
- `infrastructure/terraform/outputs.tf`
- `infrastructure/terraform/versions.tf`

## Terraform Commands

Run from the Terraform directory:

    cd ~/labforge-platform/infrastructure/terraform
    terraform init
    terraform validate
    terraform plan

Review the plan before applying:

    terraform apply

Terraform state is local and must not be committed to Git.

## Ansible

The playbook `ansible/site.yml` validates the local RHEL VM.

It checks:
- Operating system information.
- Docker, Terraform, Ansible, and curl commands.
- Docker service status.
- K3s service status.
- Kubernetes node availability.
- LabForge health endpoint at `http://127.0.0.1:30080/health`.

The inventory uses a local Ansible connection.

## Ansible Commands

    cd ~/labforge-platform
    ansible-playbook -i ansible/inventory/hosts.yml ansible/site.yml --syntax-check
    ansible-playbook -i ansible/inventory/hosts.yml ansible/site.yml
