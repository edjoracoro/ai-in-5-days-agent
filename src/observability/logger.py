"""Structured JSON logging and Intent vs. Outcome capture."""

from __future__ import annotations

import json
import logging
import sys
import time
from datetime import datetime, timezone
from typing import Any, Optional

from opentelemetry import trace

from src.observability.pii_redactor import PIIRedactor


class StructuredJsonLogger:
    """Emits single-line JSON logs with OpenTelemetry trace correlation and PII scrubbing."""

    def __init__(
        self,
        name: str = "synthetix_ops_agent",
        redactor: Optional[PIIRedactor] = None,
        level: int = logging.INFO,
    ) -> None:
        self.redactor = redactor or PIIRedactor()
        self._logger = logging.getLogger(name)
        self._logger.setLevel(level)
        if not self._logger.handlers:
            handler = logging.StreamHandler(sys.stdout)
            handler.setFormatter(logging.Formatter("%(message)s"))
            self._logger.addHandler(handler)
        self._logger.propagate = False

    def log_event(
        self,
        event_type: str,
        message: str,
        *,
        level: str = "INFO",
        session_id: Optional[str] = None,
        agent_name: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Serialize, redact, and emit a structured JSON log record."""
        span_ctx = trace.get_current_span().get_span_context()
        trace_id = (
            format(span_ctx.trace_id, "032x") if span_ctx and span_ctx.is_valid else None
        )
        span_id = (
            format(span_ctx.span_id, "016x") if span_ctx and span_ctx.is_valid else None
        )

        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": level,
            "event_type": event_type,
            "message": self.redactor.redact_text(message),
            "trace_id": trace_id,
            "span_id": span_id,
            "session_id": session_id,
            "agent_name": agent_name,
            "metadata": self.redactor.redact_value(metadata or {}),
        }
        log_fn = getattr(self._logger, level.lower(), self._logger.info)
        log_fn(json.dumps(record, default=str))
        return record


class IntentOutcomeTracker:
    """Explicitly records agent INTENT before execution and OUTCOME after execution."""

    def __init__(self, logger: StructuredJsonLogger) -> None:
        self.logger = logger
        self._inflight: dict[str, float] = {}

    def record_intent(
        self,
        action_id: str,
        action_name: str,
        intended_args: dict[str, Any],
        *,
        rationale: str,
        session_id: Optional[str] = None,
        agent_name: Optional[str] = None,
    ) -> dict[str, Any]:
        """Log the agent's intended action and parameters prior to execution."""
        self._inflight[action_id] = time.perf_counter()
        return self.logger.log_event(
            "AGENT_INTENT",
            f"Intending to execute {action_name}",
            session_id=session_id,
            agent_name=agent_name,
            metadata={
                "action_id": action_id,
                "action_name": action_name,
                "intended_args": intended_args,
                "rationale": rationale,
            },
        )

    def record_outcome(
        self,
        action_id: str,
        action_name: str,
        status: str,
        *,
        outcome_summary: Any = None,
        error_code: Optional[str] = None,
        session_id: Optional[str] = None,
        agent_name: Optional[str] = None,
    ) -> dict[str, Any]:
        """Log the actual outcome and latency after execution completes."""
        start = self._inflight.pop(action_id, None)
        duration_ms = round((time.perf_counter() - start) * 1000, 2) if start else None
        level = "ERROR" if status == "error" else "INFO"
        return self.logger.log_event(
            "AGENT_OUTCOME",
            f"Completed {action_name} with status={status}",
            level=level,
            session_id=session_id,
            agent_name=agent_name,
            metadata={
                "action_id": action_id,
                "action_name": action_name,
                "status": status,
                "duration_ms": duration_ms,
                "error_code": error_code,
                "outcome_summary": outcome_summary,
            },
        )
