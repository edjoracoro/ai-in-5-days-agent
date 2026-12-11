"""Secure Secret Management & Configuration Provider.

Never hardcodes API keys or credentials. Fetches secrets from Google Cloud
Secret Manager when enabled in production, with clean environment variable
fallback for local development and automated test suites.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional


class SecretResolutionError(RuntimeError):
    """Raised when a required secret cannot be resolved securely."""


class SecretProvider:
    """Resolves application secrets via GCP Secret Manager or env fallback."""

    def __init__(
        self,
        project_id: Optional[str] = None,
        use_secret_manager: Optional[bool] = None,
    ) -> None:
        self.project_id = project_id or os.getenv("GCP_PROJECT_ID", "")
        if use_secret_manager is None:
            self.use_secret_manager = (
                os.getenv("SECRET_MANAGER_ENABLED", "false").lower() == "true"
            )
        else:
            self.use_secret_manager = use_secret_manager
        self._client = None

    def _get_secret_manager_client(self):
        if self._client is None:
            from google.cloud import secretmanager  # lazy import

            self._client = secretmanager.SecretManagerServiceClient()
        return self._client

    def get_secret(
        self,
        secret_id: str,
        env_var: Optional[str] = None,
        version: str = "latest",
        required: bool = False,
    ) -> Optional[str]:
        """Fetch a secret from Secret Manager or environment fallback."""
        if self.use_secret_manager:
            if not self.project_id:
                raise SecretResolutionError(
                    "GCP_PROJECT_ID must be set when SECRET_MANAGER_ENABLED=true."
                )
            client = self._get_secret_manager_client()
            name = f"projects/{self.project_id}/secrets/{secret_id}/versions/{version}"
            try:
                response = client.access_secret_version(request={"name": name})
                return response.payload.data.decode("utf-8").strip()
            except Exception as exc:  # pragma: no cover - network/GCP error path
                raise SecretResolutionError(
                    f"Failed to access Secret Manager secret '{secret_id}': {exc}"
                ) from exc

        lookup_key = env_var or secret_id.upper().replace("-", "_")
        value = os.getenv(lookup_key)
        if required and not value:
            raise SecretResolutionError(
                f"Required secret '{secret_id}' missing. Configure Secret Manager "
                f"or set environment variable '{lookup_key}'."
            )
        return value


@dataclass(frozen=True)
class AgentSettings:
    """Runtime settings for the SynthetixOps Triage Agent."""

    fast_model: str = "gemini-2.5-flash"
    reasoning_model: str = "gemini-2.5-pro"
    session_db_path: str = "./synthetix_sessions.db"
    max_history_turns: int = 8
    max_history_tokens: int = 6000
    dlp_enabled: bool = False
    gcp_project_id: str = "synthetic-sandbox-project"

    @classmethod
    @lru_cache(maxsize=1)
    def from_env(cls) -> "AgentSettings":
        return cls(
            fast_model=os.getenv("ADK_FAST_MODEL", "gemini-2.5-flash"),
            reasoning_model=os.getenv("ADK_REASONING_MODEL", "gemini-2.5-pro"),
            session_db_path=os.getenv("SESSION_DB_PATH", "./synthetix_sessions.db"),
            max_history_turns=int(os.getenv("MAX_HISTORY_TURNS", "8")),
            max_history_tokens=int(os.getenv("MAX_HISTORY_TOKENS", "6000")),
            dlp_enabled=os.getenv("DLP_REDACTION_ENABLED", "false").lower() == "true",
            gcp_project_id=os.getenv("GCP_PROJECT_ID", "synthetic-sandbox-project"),
        )
