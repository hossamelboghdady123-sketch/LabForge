# LabForge Monitoring

## Monitoring Stack

LabForge uses kube-prometheus-stack in the `monitoring` namespace.

Components:
- Prometheus for metrics collection.
- Grafana for dashboards.
- Alertmanager for alert handling.
- kube-state-metrics for Kubernetes object metrics.
- Prometheus Node Exporter for node metrics.

## Verified Kubernetes Resources

The monitoring namespace contains ServiceMonitors for Grafana,
Prometheus, Alertmanager, Kubernetes components, and exporters.

The LabForge alert rule resource is:
`labforge-platform-alerts`

Prometheus resource:
`monitoring-kube-prometheus-prometheus`

The verified Prometheus version is `v3.16.0-distroless`.

## LabForge Alert Rules

Configured rules in `monitoring/labforge-alerts.yaml`:

| Alert | Severity | Threshold |
|---|---|---|
| LabForgePodNotReady | warning | Not ready for 2 minutes |
| LabForgeDeploymentReplicasMismatch | critical | Unavailable replicas for 3 minutes |
| LabForgeHighCPU | warning | Above 0.8 cores for 5 minutes |
| LabForgeHighMemory | warning | Above 512 MiB for 5 minutes |

## Resource and Retention Settings

Configuration is maintained in `monitoring/values.yaml`.

- Prometheus retention: 3 days.
- Prometheus retention size: 2GB.
- Grafana persistence: disabled.
- CPU and memory requests and limits are configured for monitoring components.

## Verification Commands

Check monitoring pods:

    sudo /usr/local/bin/k3s kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml -n monitoring get pods

Check ServiceMonitors:

    sudo /usr/local/bin/k3s kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml -n monitoring get servicemonitors

Check Prometheus rules:

    sudo /usr/local/bin/k3s kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml -n monitoring get prometheusrules

Check Prometheus status:

    sudo /usr/local/bin/k3s kubectl --kubeconfig /etc/rancher/k3s/k3s.yaml -n monitoring get prometheuses

External notification integrations must be configured separately if email,
Slack, or another notification destination is required.
