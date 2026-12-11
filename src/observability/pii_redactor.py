"""PII and credential redaction pipeline.

Scrubs sensitive data (emails, phone numbers, SSNs, payment cards, API keys,
and bearer tokens) before payloads are written to structured logs, session
databases, or long-term memory stores. Optionally delegates to Google Cloud
Sensitive Data Protection (DLP) when DLP_REDACTION_ENABLED=true.
"""

from __future__ import annotations

import re
from typing import Any, Optional

_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "API_KEY_OR_TOKEN",
        re.compile(
            r"(?i)\b(?:AIza[0-9A-Za-z\-_]{20,}|sk-[0-9A-Za-z]{16,}|ghp_[0-9A-Za-z]{20,}|Bearer\s+[A-Za-z0-9\-._~+/]+=*)"
        ),
        "[REDACTED_CREDENTIAL]",
    ),
    (
        "SSN",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
        "[REDACTED_SSN]",
    ),
    (
        "CREDIT_CARD",
        re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
        "[REDACTED_PAYMENT_CARD]",
    ),
    (
        "EMAIL",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
    (
        "PHONE",
        re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b"),
        "[REDACTED_PHONE]",
    ),
]


class PIIRedactor:
    """Redacts PII and credentials from text and nested JSON-like structures."""

    def __init__(
        self,
        use_cloud_dlp: bool = False,
        gcp_project_id: Optional[str] = None,
    ) -> None:
        self.use_cloud_dlp = use_cloud_dlp
        self.gcp_project_id = gcp_project_id
        self._dlp_client = None

    def _redact_with_cloud_dlp(self, text: str) -> Optional[str]:
        if not self.use_cloud_dlp or not self.gcp_project_id:
            return None
        try:  # pragma: no cover - requires live GCP DLP API
            from google.cloud import dlp_v2

            if self._dlp_client is None:
                self._dlp_client = dlp_v2.DlpServiceClient()
            parent = f"projects/{self.gcp_project_id}"
            inspect_config = {
                "info_types": [
                    {"name": "EMAIL_ADDRESS"},
                    {"name": "PHONE_NUMBER"},
                    {"name": "US_SOCIAL_SECURITY_NUMBER"},
                    {"name": "CREDIT_CARD_NUMBER"},
                ]
            }
            deidentify_config = {
                "info_type_transformations": {
                    "transformations": [
                        {
                            "primitive_transformation": {
                                "replace_with_info_type_config": {}
                            }
                        }
                    ]
                }
            }
            response = self._dlp_client.deidentify_content(
                request={
                    "parent": parent,
                    "deidentify_config": deidentify_config,
                    "inspect_config": inspect_config,
                    "item": {"value": text},
                }
            )
            return response.item.value
        except Exception:
            return None

    def redact_text(self, text: str) -> str:
        """Scrub PII and credentials from a string."""
        if not text:
            return text
        dlp_result = self._redact_with_cloud_dlp(text)
        sanitized = dlp_result if dlp_result is not None else text
        for _, pattern, replacement in _PATTERNS:
            sanitized = pattern.sub(replacement, sanitized)
        return sanitized

    def redact_value(self, value: Any) -> Any:
        """Recursively redact PII across dicts, lists, and strings."""
        if isinstance(value, str):
            return self.redact_text(value)
        if isinstance(value, dict):
            return {k: self.redact_value(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.redact_value(item) for item in value]
        if isinstance(value, tuple):
            return tuple(self.redact_value(item) for item in value)
        return value
