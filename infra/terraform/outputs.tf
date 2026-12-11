output "agent_service_account_email" {
  value       = google_service_account.agent_runtime_sa.email
  description = "Least-privilege runtime service account for the ADK agent."
}

output "secret_resource_name" {
  value       = google_secret_manager_secret.gemini_api_key.name
  description = "Secret Manager resource storing the Gemini API key."
}

output "state_bucket_name" {
  value       = google_storage_bucket.agent_session_artifacts.name
  description = "GCS bucket for agent session/evaluation artifacts."
}
