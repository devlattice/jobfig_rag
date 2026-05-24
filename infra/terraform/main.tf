# AWS production scaffold (Phase 2)
#
# Planned resources:
# - S3 bucket for job artifacts
# - RDS PostgreSQL for job metadata
# - ElastiCache Redis for Celery broker
# - EKS cluster for api + worker deployments
#
# Implement when moving from Docker Compose to cloud.

terraform {
  required_version = ">= 1.5.0"
}

variable "project_name" {
  type    = string
  default = "jobfit-rag"
}

variable "aws_region" {
  type    = string
  default = "us-east-1"
}

output "next_steps" {
  value = "Add aws provider modules for S3, RDS, ElastiCache, and EKS."
}
