variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "region" {
  description = "GCP Region for GKE cluster"
  type        = string
  default     = "us-central1"
}

variable "cluster_name" {
  description = "Name of the GKE cluster"
  type        = string
  default     = "llmops-prod"
}

variable "environment" {
  description = "Deployment environment (dev, staging, production)"
  type        = string
  default     = "production"
}

variable "gpu_machine_type" {
  description = "GCP machine type for GPU nodes"
  type        = string
  default     = "n1-standard-8"
}

variable "gpu_type" {
  description = "GPU accelerator type (nvidia-tesla-t4, nvidia-a100-80gb)"
  type        = string
  default     = "nvidia-tesla-t4"
}

variable "gpu_count" {
  description = "Number of GPUs per node"
  type        = number
  default     = 1
}

variable "gpu_min_nodes" {
  description = "Minimum GPU node count for autoscaling"
  type        = number
  default     = 1
}

variable "gpu_max_nodes" {
  description = "Maximum GPU node count for autoscaling"
  type        = number
  default     = 4
}

variable "gpu_node_count" {
  description = "Initial GPU node count"
  type        = number
  default     = 1
}
