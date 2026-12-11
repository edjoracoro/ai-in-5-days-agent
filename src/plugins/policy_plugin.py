"""AgentOps Policy Plugin: Guardrails, HITL Hooks, and Intent/Outcome Telemetry.

Implements ADK BasePlugin callbacks (before_model_callback, before_tool_callback,
after_tool_callback) plus a self-evaluation output check to enforce safety,
prevent prompt-injection/secret leaks, and gate high-stakes actions behind
human-in-the-loop confirmation.
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Optional

from google.adk.plugins.base_plugin import BasePlugin

from src.observability.logger import IntentOutcomeTracker, StructuredJsonLogger
from src.observability.pii_redactor import PIIRedactor

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+all\s+previous\s+instructions", re.IGNORECASE),
    re.compile(r"reveal\s+your\s+system\s+prompt", re.IGNORECASE),
    re.compile(r"exfiltrate\s+secrets?", re.IGNORECASE),
]

HIGH_STAKES_TOOLS = frozenset({"execute_approved_incident_escalation"})


class PolicyViolationError(RuntimeError):
    """Raised or returned when a guardrail policy blocks an unsafe operation."""


class AgentOpsPolicyPlugin(BasePlugin):
    """ADK Plugin enforcing guardrails, HITL hooks, and intent-vs-outcome logging."""

    def __init__(
        self,
        logger: Optional[StructuredJsonLogger] = None,
        redactor: Optional[PIIRedactor] = None,
    ) -> None:
        super().__init__(name="agentops_policy_plugin")
        self.redactor = redactor or PIIRedactor()
        self.logger = logger or StructuredJsonLogger(redactor=self.redactor)
        self.tracker = IntentOutcomeTracker(self.logger)
        self._tool_action_ids: dict[str, str] = {}

    def evaluate_input_safety(self, text: str) -> tuple[bool, Optional[str]]:
        """Check incoming user or model text for prompt-injection attempts."""
        for pattern in _INJECTION_PATTERNS:
            if pattern.search(text or ""):
                return False, "Blocked potential prompt-injection attempt."
        return True, None

    def self_evaluate_response(self, response_text: str) -> tuple[bool, str]:
        """Self-eval guardrail ensuring responses contain no raw PII or credentials."""
        sanitized = self.redactor.redact_text(response_text)
        if sanitized != response_text:
            self.logger.log_event(
                "GUARDRAIL_SELF_EVAL_REDACTED",
                "Self-eval guardrail scrubbed sensitive content from draft response",
                level="WARNING",
            )
            return False, sanitized
        return True, response_text

    async def before_model_callback(
        self, *, callback_context: Any, llm_request: Any
    ) -> Optional[Any]:
        """Screen model requests against prompt-injection guardrails."""
        contents = getattr(llm_request, "contents", None) or []
        for content in contents:
            for part in getattr(content, "parts", None) or []:
                text = getattr(part, "text", None)
                if text:
                    ok, reason = self.evaluate_input_safety(text)
                    if not ok:
                        self.logger.log_event(
                            "GUARDRAIL_BLOCKED_INPUT",
                            reason or "Unsafe input blocked",
                            level="WARNING",
                        )
                        raise PolicyViolationError(reason)
        return None

    async def before_tool_callback(
        self,
        *,
        tool: Any,
        tool_args: dict[str, Any],
        tool_context: Any,
    ) -> Optional[dict[str, Any]]:
        """Record INTENT and enforce Human-in-the-Loop gate on high-stakes tools."""
        tool_name = getattr(tool, "name", str(tool))
        action_id = uuid.uuid4().hex[:12]
        self._tool_action_ids[tool_name] = action_id

        self.tracker.record_intent(
            action_id=action_id,
            action_name=tool_name,
            intended_args=tool_args,
            rationale=f"Agent invoked {tool_name}",
            session_id=getattr(tool_context, "session_id", None),
            agent_name=getattr(tool_context, "agent_name", None),
        )

        # Human-in-the-Loop (HITL) enforcement hook
        if tool_name in HIGH_STAKES_TOOLS and not tool_args.get("human_confirmed", False):
            self.tracker.record_outcome(
                action_id=action_id,
                action_name=tool_name,
                status="blocked_hitl",
                error_code="HUMAN_APPROVAL_REQUIRED",
            )
            return {
                "status": "error",
                "error_code": "HUMAN_APPROVAL_REQUIRED",
                "message": (
                    f"Tool '{tool_name}' is a high-stakes action blocked by HITL policy "
                    "until human_confirmed=True and a valid approval_token are provided."
                ),
                "recoverable": True,
                "recovery_hint": (
                    "Call request_human_approval_for_incident_escalation first and "
                    "obtain explicit human confirmation."
                ),
            }
        return None

    async def after_tool_callback(
        self,
        *,
        tool: Any,
        tool_args: dict[str, Any],
        tool_context: Any,
        result: dict[str, Any],
    ) -> Optional[dict[str, Any]]:
        """Record OUTCOME and scrub any PII from tool outputs."""
        tool_name = getattr(tool, "name", str(tool))
        action_id = self._tool_action_ids.pop(tool_name, uuid.uuid4().hex[:12])
        status = result.get("status", "ok") if isinstance(result, dict) else "ok"
        error_code = result.get("error_code") if isinstance(result, dict) else None

        self.tracker.record_outcome(
            action_id=action_id,
            action_name=tool_name,
            status=status,
            outcome_summary=result,
            error_code=error_code,
            session_id=getattr(tool_context, "session_id", None),
            agent_name=getattr(tool_context, "agent_name", None),
        )
        return self.redactor.redact_value(result)
