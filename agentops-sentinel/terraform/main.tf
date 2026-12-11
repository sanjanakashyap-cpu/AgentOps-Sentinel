# Terraform configuration for AgentOps Sentinel
# Provisions infrastructure using Docker/Kubernetes or AWS EC2

# Provider configuration
terraform {
  required_version = ">= 1.5.0"

  required_providers {
    docker = {
      source = "kreuzwerker/docker"
      version = "~> 2.20"
    }
    kubernetes = {
      source = "hashicorp/kubernetes"
      version = "~> 2.5"
    }
    aws = {
      source = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Backend configuration (uncomment for remote state)
  # backend "s3" {
  #   bucket = "agentops-sentinel-tf-state"
  #   key = "terraform-state/agentops.tfstate"
  #   region = "us-east-1"
  #}

  # OPTIONAL: AWS Provider for EC2 instance
  # Uncomment if you want to deploy to AWS
  # provider "aws" {
  #   region = "us-east-1"
  #}
}

# Docker provider for local Docker management
provider "docker" {}

# OPTIONAL: Kubernetes provider for local Kind/Minikube
# provider "kubernetes" {
#   host                   = var.kube_host
#   token                  = var.kube_token
#   cluster_ca_certificate = var.kube_cert
#}

# OPTIONAL: AWS EC2 instance for cloud deployment
# resource "aws_instance" "agentops" {
#   ami           = data.aws_ami.amazon_linux.id
#   instance_type = "t2.micro"
#   key_name      = var.ssh_key_name
#
#   tags = {
#     Name = "agentops-sentinel-ec2"
#   }
#}

# Docker image resource
resource "docker_image" "agentops" {
  name = "agentops-sentinel:latest"
  # pull = true  # Unforce pull in production
}

# Kubernetes Deployment (for local Kind/Minikube)
resource "kubernetes_deployment" "agentops" {
  provider = docker # Will use docker context or switch to kubeconfig

  metadata_name = "agentops-sentinel"
  namespace     = "default"

  spec {
    replicas = 2

    selector {
      match_labels = {
        app = "agentops-sentinel"
      }
    }

    template_metadata {
      labels = {
        app = "agentops-sentinel"
      }
    }

    spec {
      container {
        image = docker_image.agentops.latest
        name  = "agentops"

        ports {
          container_port = 8000
        }

        resources {
          limits = {
            cpu    = "500m"
            memory = "512Mi"
          }

          requests = {
            cpu    = "100m"
            memory = "256Mi"
          }
        }

        env {
          # Set environment variables from inventory
          name  = "ENVIRONMENT"
          value = "production"
        }

        # Liveness and readiness probes
        liveness_probe {
          http_get {
            path = "/health"
            port = 8000
          }
          initial_delay_seconds = 15
          period_seconds        = 10
        }

        readiness_probe {
          http_get {
            path = "/health"
            port = 8000
          }
          initial_delay_seconds = 5
          period_seconds        = 5
        }
      }
    }
  }
}

# Kubernetes Service resource
resource "kubernetes_service" "agentops" {
  provider = docker

  metadata_name = "agentops-sentinel"
  namespace     = "default"

  spec {
    selector = {
      app = "agentops-sentinel"
    }

    ports {
      name     = "http"
      port     = 80
      target_port = 8000
    }

    ports {
      name     = "metrics"
      port     = 9090
      target_port = 9090
    }
  }
}

# Horizontal Pod Autoscaler
resource "kubernetes_horizontal_pod_autoscaler" "agentops" {
  provider = docker

  metadata_name = "agentops-sentinel-hpa"
  namespace     = "default"

  spec {
    scale_target_ref {
      api_version = "apps/v1"
      kind        = "Deployment"
      name        = "agentops-sentinel"
    }

    min_replicas = 2
    max_replicas = 5

    metric {
      type = "Resource"

      resource {
        name  = "cpu"
        target {
          type    = "utilizationAverage"
          # We can't set exact value in Terraform provider easily,
          # but this defines the intent
        }
      }
    }
  }
}

# Outputs
output "deployment_name" {
  description = "Name of the Kubernetes deployment"
  value       = kubernetes_deployment.agentops.metadata_name
}

output "service_name" {
  description = "Name of the Kubernetes service"
  value       = kubernetes_service.agentops.metadata_name
}

output "hpa_name" {
  description = "Name of the Horizontal Pod Autoscaler"
  value       = kubernetes_horizontal_pod_autoscaler.agentops.metadata_name
}