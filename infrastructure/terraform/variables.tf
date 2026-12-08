variable "project_name" {
  description = "Project name"
  type        = string
  default     = "labforge"
}

variable "environment" {
  description = "Deployment environment"
  type        = string
  default     = "development"
}

variable "project_root" {
  description = "Absolute path to the LabForge project"
  type        = string
  default     = "/home/hossam/labforge-platform"
}

variable "kubernetes_namespace" {
  description = "Existing Kubernetes namespace"
  type        = string
  default     = "labforge"
}

variable "monitoring_namespace" {
  description = "Existing monitoring namespace"
  type        = string
  default     = "monitoring"
}

variable "kubernetes_api_endpoint" {
  description = "Local K3s API endpoint"
  type        = string
  default     = "https://127.0.0.1:6443"
}
