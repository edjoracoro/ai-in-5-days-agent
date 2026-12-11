"""Synthetic incident triage tools and strict Pydantic JSON schemas."""

from src.tools.incident_tools import (
    classify_service_incident_severity,
    execute_approved_incident_escalation,
    lookup_synthetic_ticket_history,
    query_synthetic_knowledge_base,
    request_human_approval_for_incident_escalation,
)
from src.tools.schemas import (
    EscalationExecutionInput,
    EscalationExecutionOutput,
    EscalationProposalInput,
    EscalationProposalOutput,
    KnowledgeSearchInput,
    KnowledgeSearchOutput,
    SeverityClassificationInput,
    SeverityClassificationOutput,
    TicketLookupInput,
    TicketLookupOutput,
    ToolErrorResponse,
)

__all__ = [
    "EscalationExecutionInput",
    "EscalationExecutionOutput",
    "EscalationProposalInput",
    "EscalationProposalOutput",
    "KnowledgeSearchInput",
    "KnowledgeSearchOutput",
    "SeverityClassificationInput",
    "SeverityClassificationOutput",
    "TicketLookupInput",
    "TicketLookupOutput",
    "ToolErrorResponse",
    "classify_service_incident_severity",
    "execute_approved_incident_escalation",
    "lookup_synthetic_ticket_history",
    "query_synthetic_knowledge_base",
    "request_human_approval_for_incident_escalation",
]
