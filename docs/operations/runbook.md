# LabForge Operations Runbook

## Kubernetes Access

Use the explicit K3s binary and kubeconfig:

    sudo /usr/local/bin/k3s kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml

For repeated commands, define:

    K="sudo /usr/local/bin/k3s kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml"

## Cluster Health

    $K get nodes -o wide
    $K get pods -n labforge -o wide
    $K get pods -n monitoring

## LabForge Workloads

    $K -n labforge get deployments
    $K -n labforge get services
    $K -n labforge get events --sort-by=.lastTimestamp

## Application Health

    curl -i http://127.0.0.1:30080/health

## Application Logs

    $K -n labforge logs deployment/labforge-api --tail=100
    $K -n labforge logs deployment/labforge-worker --tail=100
    $K -n labforge logs deployment/labforge-frontend --tail=100

## Monitoring Checks

    $K -n monitoring get pods
    $K -n monitoring get servicemonitors
    $K -n monitoring get prometheusrules
    $K -n monitoring get prometheuses

## VM Services

    sudo systemctl is-active docker
    sudo systemctl is-active k3s

## Troubleshooting Sequence

1. Check Kubernetes node readiness.
2. Inspect pod status and restart counts.
3. Review recent namespace events.
4. Inspect logs for the affected workload.
5. Check the application health endpoint.
6. Review Prometheus alerts and Grafana dashboards.
7. Verify deployed image tags against GitOps configuration.

## Operational Safety

- Do not delete persistent data or volumes during routine troubleshooting.
- Do not remove Kubernetes resources without checking dependencies.
- Never commit kubeconfig files, credentials, Terraform state, or secrets.
- Prefer read-only inspection before applying changes.
