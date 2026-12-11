"""Synthetic incident triage tools with strict schemas and guided error handling.

All data in this module is 100% synthetic for educational demonstration.
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import ValidationError

from src.context.session_store import SyntheticVectorStore
from src.observability.tracing import trace_span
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

# Strictly synthetic incident database (no real or internal data)
SYNTHETIC_TICKETS: dict[str, dict[str, Any]] = {
    "SYN-1001": {
        "ticket_id": "SYN-1001",
        "service_name": "checkout-api",
        "summary": "Elevated HTTP 503 responses after cache node failover in us-central-sim.",
        "reported_severity": "P2",
        "region": "us-central-sim",
        "recent_events": [
            "10:02Z: Redis-sim primary node restarted due to memory pressure.",
            "10:04Z: Connection pool saturation observed on checkout-api pods.",
            "10:07Z: Error rate climbed to 18.4% across 1200 synthetic users.",
        ],
    },
    "SYN-1002": {
        "ticket_id": "SYN-1002",
        "service_name": "billing-worker",
        "summary": "Delayed invoice batch export job in eu-west-sim.",
        "reported_severity": "P3",
        "region": "eu-west-sim",
        "recent_events": [
            "09:15Z: Batch queue depth reached 4,500 items.",
            "09:30Z: Autoscaler added 2 worker replicas; backlog draining.",
        ],
    },
}

SYNTHETIC_RUNBOOKS = [
    {
        "id": "RB-CACHE-01",
        "title": "Checkout API Cache Failover & Pool Saturation",
        "content": (
            "When checkout-api experiences HTTP 503 after Redis cache failover, "
            "verify connection pool max_idle settings, flush stale DNS entries, "
            "and enable circuit-breaker fallback to read-through mode."
        ),
    },
    {
        "id": "RB-QUEUE-02",
        "title": "Billing Worker Queue Backlog Drainage",
        "content": (
            "If billing-worker batch queue exceeds 3,000 items, inspect dead-letter "
            "counts, scale worker replicas up to 6, and throttle non-urgent retries."
        ),
    },
]

_VECTOR_STORE = SyntheticVectorStore(SYNTHETIC_RUNBOOKS)
_PENDING_APPROVALS: dict[str, dict[str, str]] = {}


def lookup_synthetic_ticket_history(ticket_id: str) -> dict[str, Any]:
    """Retrieve synthetic incident metadata and recent timeline events by ticket ID.

    Args:
        ticket_id: Synthetic ticket identifier formatted as 'SYN-XXXX' (e.g. 'SYN-1001').

    Returns:
        Structured TicketLookupOutput dictionary on success, or a ToolErrorResponse
        with recovery instructions if the ticket ID format is invalid or not found.
    """
    with trace_span("tool.lookup_synthetic_ticket_history", {"ticket_id": ticket_id}):
        try:
            validated = TicketLookupInput(ticket_id=ticket_id)
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_TICKET_ID_FORMAT",
                message=f"Ticket ID validation failed: {exc.errors()[0]['msg']}",
                recoverable=True,
                recovery_hint="Pass a valid synthetic ticket ID like 'SYN-1001' or 'SYN-1002'.",
            ).model_dump()

        normalized = validated.ticket_id.strip().upper()
        record = SYNTHETIC_TICKETS.get(normalized)
        if not record:
            available = ", ".join(sorted(SYNTHETIC_TICKETS.keys()))
            return ToolErrorResponse(
                error_code="TICKET_NOT_FOUND",
                message=f"Synthetic ticket '{normalized}' does not exist.",
                recoverable=True,
                recovery_hint=f"Retry using one of the available synthetic tickets: {available}.",
            ).model_dump()

        return TicketLookupOutput(**record).model_dump()


def classify_service_incident_severity(
    service_name: str,
    error_rate_percent: float,
    impacted_users_estimate: int,
) -> dict[str, Any]:
    """Classify incident severity (P1-P4) from error rate and user impact metrics.

    Args:
        service_name: Name of the affected synthetic microservice.
        error_rate_percent: Observed 5xx error percentage between 0.0 and 100.0.
        impacted_users_estimate: Estimated number of impacted synthetic users (>= 0).

    Returns:
        SeverityClassificationOutput dictionary with recommended severity and
        whether human-in-the-loop escalation approval is required.
    """
    with trace_span(
        "tool.classify_service_incident_severity", {"service_name": service_name}
    ):
        try:
            req = SeverityClassificationInput(
                service_name=service_name,
                error_rate_percent=error_rate_percent,
                impacted_users_estimate=impacted_users_estimate,
            )
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_METRICS_INPUT",
                message=f"Metric validation failed: {exc.errors()[0]['msg']}",
                recoverable=True,
                recovery_hint="Ensure error_rate_percent is 0..100 and impacted_users_estimate >= 0.",
            ).model_dump()

        if req.error_rate_percent >= 15.0 or req.impacted_users_estimate >= 1000:
            severity = "P1"
            needs_hitl = True
            rationale = (
                f"{req.service_name} exceeds P1 threshold "
                f"({req.error_rate_percent}% errors, {req.impacted_users_estimate} users)."
            )
        elif req.error_rate_percent >= 5.0 or req.impacted_users_estimate >= 250:
            severity = "P2"
            needs_hitl = True
            rationale = f"{req.service_name} meets P2 degradation threshold."
        elif req.error_rate_percent >= 1.0:
            severity = "P3"
            needs_hitl = False
            rationale = f"{req.service_name} shows minor P3 elevated errors."
        else:
            severity = "P4"
            needs_hitl = False
            rationale = f"{req.service_name} is within normal P4 operational bounds."

        return SeverityClassificationOutput(
            recommended_severity=severity,
            requires_human_escalation=needs_hitl,
            rationale=rationale,
        ).model_dump()


def query_synthetic_knowledge_base(query: str, top_k: int = 3) -> dict[str, Any]:
    """Search the synthetic runbook vector store for remediation procedures.

    Args:
        query: Natural-language description of symptoms or service name.
        top_k: Maximum number of matching runbooks to return (1 to 5).

    Returns:
        KnowledgeSearchOutput dictionary with ranked synthetic runbook matches.
    """
    with trace_span("tool.query_synthetic_knowledge_base", {"top_k": top_k}):
        try:
            req = KnowledgeSearchInput(query=query, top_k=top_k)
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_SEARCH_QUERY",
                message=f"Search validation failed: {exc.errors()[0]['msg']}",
                recoverable=True,
                recovery_hint="Provide a search query of at least 3 characters and top_k between 1 and 5.",
            ).model_dump()

        matches = _VECTOR_STORE.search(req.query, top_k=req.top_k)
        return KnowledgeSearchOutput(matches=matches).model_dump()


def request_human_approval_for_incident_escalation(
    ticket_id: str,
    target_severity: str,
    oncall_team: str,
    justification: str,
) -> dict[str, Any]:
    """Stage a high-stakes P1/P2 escalation and return a human-in-the-loop approval token.

    Args:
        ticket_id: Synthetic ticket ID being escalated.
        target_severity: Target severity ('P1' or 'P2').
        oncall_team: Synthetic on-call team name (e.g. 'checkout-sre-sim').
        justification: Concise root-cause and impact summary for the human approver.

    Returns:
        EscalationProposalOutput containing an approval_token that must be confirmed
        by a human before calling execute_approved_incident_escalation.
    """
    with trace_span("tool.request_human_approval", {"ticket_id": ticket_id}):
        try:
            req = EscalationProposalInput(
                ticket_id=ticket_id,
                target_severity=target_severity,  # type: ignore[arg-type]
                oncall_team=oncall_team,
                justification=justification,
            )
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_ESCALATION_PROPOSAL",
                message=f"Proposal validation failed: {exc.errors()[0]['msg']}",
                recoverable=True,
                recovery_hint="Set target_severity to 'P1' or 'P2' with a non-empty oncall_team.",
            ).model_dump()

        token = f"HITL-{uuid.uuid4().hex[:8].upper()}"
        _PENDING_APPROVALS[req.ticket_id] = {
            "token": token,
            "oncall_team": req.oncall_team,
            "target_severity": req.target_severity,
        }
        return EscalationProposalOutput(
            approval_token=token,
            ticket_id=req.ticket_id,
            target_severity=req.target_severity,
            oncall_team=req.oncall_team,
            instruction=(
                f"HUMAN CONFIRMATION REQUIRED: Ask the operator to confirm paging "
                f"'{req.oncall_team}' at {req.target_severity} using token '{token}'."
            ),
        ).model_dump()


def execute_approved_incident_escalation(
    ticket_id: str,
    approval_token: str | None = None,
    human_confirmed: bool = False,
) -> dict[str, Any]:
    """Execute a high-stakes incident escalation ONLY after explicit human confirmation.

    Args:
        ticket_id: Synthetic ticket ID to escalate.
        approval_token: Confirmation token generated by request_human_approval_for_incident_escalation.
        human_confirmed: Must be True only after explicit human operator approval.

    Returns:
        EscalationExecutionOutput on success, or ToolErrorResponse if HITL approval is missing.
    """
    with trace_span("tool.execute_approved_incident_escalation", {"ticket_id": ticket_id}):
        try:
            req = EscalationExecutionInput(
                ticket_id=ticket_id,
                approval_token=approval_token,
                human_confirmed=human_confirmed,
            )
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_EXECUTION_INPUT",
                message=str(exc),
                recoverable=True,
                recovery_hint="Provide ticket_id, approval_token, and human_confirmed=True.",
            ).model_dump()

        pending = _PENDING_APPROVALS.get(req.ticket_id)
        if not req.human_confirmed or not pending or req.approval_token != pending["token"]:
            return ToolErrorResponse(
                error_code="HUMAN_APPROVAL_REQUIRED",
                message="High-stakes escalation blocked: valid human confirmation is missing.",
                recoverable=True,
                recovery_hint=(
                    "Call request_human_approval_for_incident_escalation first, present "
                    "the approval_token to the human operator, and wait for explicit approval."
                ),
            ).model_dump()

        _PENDING_APPROVALS.pop(req.ticket_id, None)
        return EscalationExecutionOutput(
            ticket_id=req.ticket_id,
            paged_team=pending["oncall_team"],
            incident_bridge_id=f"BRIDGE-{req.ticket_id}",
        ).model_dump()
