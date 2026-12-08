resource "local_file" "ansible_inventory" {
  file_permission      = "0644"
  directory_permission = "0755"
  filename             = "${path.module}/../../ansible/inventory/hosts.yml"

  content = yamlencode({
    all = {
      hosts = {
        labforge_vm = {
          ansible_connection   = "local"
          ansible_user         = "hossam"
          project_root         = var.project_root
          kubernetes_api       = var.kubernetes_api_endpoint
          kubernetes_namespace = var.kubernetes_namespace
          monitoring_namespace = var.monitoring_namespace
          kubeconfig           = "/etc/rancher/k3s/k3s.yaml"
          environment          = var.environment
        }
      }
    }
  })
}
