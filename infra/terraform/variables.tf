variable "project_id" {
  type        = string
  description = "Target Google Cloud project ID for deploying the ADK agent."
}

variable "region" {
  type        = string
  description = "Google Cloud region for Agent Runtime and state storage."
  default     = "us-central1"
}
