# ==============================================================================
# Terraform — GCP GPU Node Pool for vLLM
# Provisions: GKE cluster + NVIDIA T4 GPU node pool for Llama-3 hosting
# terraform/gcp/main.tf
# ==============================================================================

terraform {
  required_version = ">= 1.5"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
  }

  backend "gcs" {
    bucket = "llmops-terraform-state"
    prefix = "gcp/llmops-gateway"
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

# ---- GKE Cluster -----------------------------------------------------------

resource "google_container_cluster" "llmops_cluster" {
  name                     = var.cluster_name
  location                 = var.region
  remove_default_node_pool = true
  initial_node_count       = 1
  min_master_version       = "1.28"

  network    = google_compute_network.llmops_vpc.self_link
  subnetwork = google_compute_subnetwork.llmops_subnet.self_link

  workload_identity_config {
    workload_pool = "${var.project_id}.svc.id.goog"
  }

  addons_config {
    http_load_balancing { disabled = false }
    horizontal_pod_autoscaling { disabled = false }
  }

  logging_service    = "logging.googleapis.com/kubernetes"
  monitoring_service = "monitoring.googleapis.com/kubernetes"
}

# ---- CPU System Node Pool --------------------------------------------------

resource "google_container_node_pool" "system_pool" {
  name       = "system-pool"
  cluster    = google_container_cluster.llmops_cluster.name
  location   = var.region
  node_count = 2

  node_config {
    machine_type = "n2-standard-4"
    oauth_scopes = ["https://www.googleapis.com/auth/cloud-platform"]
    labels       = { workload = "system" }

    workload_metadata_config {
      mode = "GKE_METADATA"
    }
  }
}

# ---- GPU Node Pool for vLLM Inference -------------------------------------

resource "google_container_node_pool" "vllm_gpu_pool" {
  name     = "vllm-gpu-pool"
  cluster  = google_container_cluster.llmops_cluster.name
  location = var.region

  node_config {
    machine_type = var.gpu_machine_type  # default: n1-standard-8

    guest_accelerator {
      type  = var.gpu_type   # default: nvidia-tesla-t4
      count = var.gpu_count  # default: 1

      gpu_driver_installation_config {
        gpu_driver_version = "DEFAULT"
      }

      gpu_sharing_config {
        gpu_sharing_strategy       = "TIME_SHARING"
        max_shared_clients_per_gpu = 2
      }
    }

    oauth_scopes = ["https://www.googleapis.com/auth/cloud-platform"]

    labels = {
      workload    = "vllm-inference"
      environment = var.environment
    }

    taint {
      key    = "nvidia.com/gpu"
      value  = "present"
      effect = "NO_SCHEDULE"
    }

    metadata = {
      disable-legacy-endpoints = "true"
    }

    workload_metadata_config {
      mode = "GKE_METADATA"
    }

    shielded_instance_config {
      enable_secure_boot          = true
      enable_integrity_monitoring = true
    }
  }

  autoscaling {
    min_node_count = var.gpu_min_nodes
    max_node_count = var.gpu_max_nodes
  }

  management {
    auto_repair  = true
    auto_upgrade = true
  }
}

# ---- VPC Network -----------------------------------------------------------

resource "google_compute_network" "llmops_vpc" {
  name                    = "${var.cluster_name}-vpc"
  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "llmops_subnet" {
  name          = "${var.cluster_name}-subnet"
  ip_cidr_range = "10.10.0.0/16"
  region        = var.region
  network       = google_compute_network.llmops_vpc.id

  secondary_ip_range {
    range_name    = "pods"
    ip_cidr_range = "10.20.0.0/14"
  }
  secondary_ip_range {
    range_name    = "services"
    ip_cidr_range = "10.24.0.0/20"
  }
}

# ---- Outputs ---------------------------------------------------------------

output "cluster_name" {
  value = google_container_cluster.llmops_cluster.name
}

output "cluster_endpoint" {
  value     = google_container_cluster.llmops_cluster.endpoint
  sensitive = true
}

output "gpu_pool_name" {
  value = google_container_node_pool.vllm_gpu_pool.name
}
