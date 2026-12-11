"""Explicit Pydantic JSON schemas and guided error responses for agent tools."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class ToolErrorResponse(BaseModel):
    """Structured, LLM-recoverable error payload returned instead of crashing."""

    status: Literal["error"] = "error"
    error_code: str = Field(description="Machine-readable error identifier.")
    message: str = Field(description="Clear explanation of why the tool call failed.")
    recoverable: bool = Field(description="Whether the LLM can retry with corrected args.")
    recovery_hint: str = Field(
        description="Actionable instruction telling the LLM how to recover."
    )


class TicketLookupInput(BaseModel):
    """Input schema for looking up synthetic incident tickets."""

    ticket_id: str = Field(
        description="Synthetic ticket ID formatted as 'SYN-XXXX' (e.g. 'SYN-1001').",
        min_length=4,
        max_length=20,
    )


class TicketLookupOutput(BaseModel):
    """Output schema for synthetic ticket lookup."""

    status: Literal["ok"] = "ok"
    ticket_id: str
    service_name: str
    summary: str
    reported_severity: Literal["P1", "P2", "P3", "P4"]
    region: str
    recent_events: list[str]


class SeverityClassificationInput(BaseModel):
    """Input schema for classifying incident severity."""

    service_name: str = Field(description="Synthetic service name, e.g. 'checkout-api'.")
    error_rate_percent: float = Field(
        ge=0.0, le=100.0, description="Observed 5xx error rate percentage (0-100)."
    )
    impacted_users_estimate: int = Field(
        ge=0, description="Estimated count of affected synthetic users."
    )


class SeverityClassificationOutput(BaseModel):
    """Output schema for severity classification."""

    status: Literal["ok"] = "ok"
    recommended_severity: Literal["P1", "P2", "P3", "P4"]
    requires_human_escalation: bool
    rationale: str


class KnowledgeSearchInput(BaseModel):
    """Input schema for searching the synthetic runbook vector store."""

    query: str = Field(description="Natural-language troubleshooting query.", min_length=3)
    top_k: int = Field(default=3, ge=1, le=5, description="Max runbook matches to return.")


class KnowledgeSearchOutput(BaseModel):
    """Output schema for runbook knowledge search."""

    status: Literal["ok"] = "ok"
    matches: list[dict[str, object]]


class EscalationProposalInput(BaseModel):
    """Input schema for staging a human-in-the-loop escalation request."""

    ticket_id: str = Field(description="Synthetic ticket ID, e.g. 'SYN-1001'.")
    target_severity: Literal["P1", "P2"] = Field(
        description="High-stakes severity level requiring human sign-off."
    )
    oncall_team: str = Field(description="Synthetic on-call rotation name.")
    justification: str = Field(description="Concise root-cause and impact justification.")


class EscalationProposalOutput(BaseModel):
    """Output schema for a staged human-approval request."""

    status: Literal["pending_human_approval"] = "pending_human_approval"
    approval_token: str
    ticket_id: str
    target_severity: str
    oncall_team: str
    instruction: str


class EscalationExecutionInput(BaseModel):
    """Input schema for executing an approved high-stakes escalation."""

    ticket_id: str = Field(description="Synthetic ticket ID, e.g. 'SYN-1001'.")
    approval_token: Optional[str] = Field(
        default=None,
        description="Explicit human confirmation token obtained from approval gate.",
    )
    human_confirmed: bool = Field(
        default=False,
        description="Must be True only after a human operator explicitly approves.",
    )


class EscalationExecutionOutput(BaseModel):
    """Output schema for an executed escalation."""

    status: Literal["ok"] = "ok"
    ticket_id: str
    paged_team: str
    incident_bridge_id: str
