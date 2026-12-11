"""Multi-agent ADK architecture with Strategic Model Routing & Compaction.

Implements:
- Coordinator Pattern (`triage_coordinator_agent`)
- Sequential Pipeline (`investigation_pipeline_agent`)
- Strategic Model Routing (Flash for fast intake, Pro for deep reasoning)
- ADK App with EventsCompactionConfig and AgentOpsPolicyPlugin
"""

from __future__ import annotations

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.apps.app import App, EventsCompactionConfig

from src.agents.prompts import (
    COORDINATOR_CONSTITUTION,
    ESCALATION_EXECUTOR_INSTRUCTION,
    INTAKE_CLASSIFIER_INSTRUCTION,
    RUNBOOK_RESEARCH_INSTRUCTION,
)
from src.config.secrets import AgentSettings
from src.plugins.policy_plugin import AgentOpsPolicyPlugin
from src.tools.incident_tools import (
    classify_service_incident_severity,
    execute_approved_incident_escalation,
    lookup_synthetic_ticket_history,
    query_synthetic_knowledge_base,
    request_human_approval_for_incident_escalation,
)


def build_agent_app(settings: AgentSettings | None = None) -> tuple[App, LlmAgent]:
    """Construct the multi-agent ADK App with compaction and policy plugins."""
    cfg = settings or AgentSettings.from_env()

    # Fast tier (Flash) for structured intake & classification
    intake_classifier_agent = LlmAgent(
        name="intake_classifier_agent",
        model=cfg.fast_model,
        description="Fast triage sub-agent for ticket lookup and P1-P4 severity classification.",
        instruction=INTAKE_CLASSIFIER_INSTRUCTION,
        tools=[lookup_synthetic_ticket_history, classify_service_incident_severity],
    )

    # Reasoning tier (Pro) for root-cause synthesis & runbook planning
    runbook_research_agent = LlmAgent(
        name="runbook_research_agent",
        model=cfg.reasoning_model,
        description="Deep reasoning sub-agent for runbook retrieval and remediation planning.",
        instruction=RUNBOOK_RESEARCH_INSTRUCTION,
        tools=[query_synthetic_knowledge_base],
    )

    # Sequential multi-agent pipeline: Intake -> Runbook Research
    investigation_pipeline_agent = SequentialAgent(
        name="investigation_pipeline_agent",
        description="Sequential pipeline that classifies a ticket and researches remediation runbooks.",
        sub_agents=[intake_classifier_agent, runbook_research_agent],
    )

    # Fast tier (Flash) for HITL-gated escalation execution
    escalation_executor_agent = LlmAgent(
        name="escalation_executor_agent",
        model=cfg.fast_model,
        description="Handles HITL-gated P1/P2 on-call escalation staging and execution.",
        instruction=ESCALATION_EXECUTOR_INSTRUCTION,
        tools=[
            request_human_approval_for_incident_escalation,
            execute_approved_incident_escalation,
        ],
    )

    # Coordinator root agent
    coordinator = LlmAgent(
        name="triage_coordinator_agent",
        model=cfg.reasoning_model,
        description="Root coordinator routing incident investigation and HITL escalations.",
        instruction=COORDINATOR_CONSTITUTION,
        sub_agents=[investigation_pipeline_agent, escalation_executor_agent],
    )

    app = App(
        name="synthetix_ops_triage",
        root_agent=coordinator,
        plugins=[AgentOpsPolicyPlugin()],
        events_compaction_config=EventsCompactionConfig(
            compaction_interval=cfg.max_history_turns,
            overlap_size=2,
        ),
    )
    return app, coordinator


app, root_agent = build_agent_app()
