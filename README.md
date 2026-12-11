# SynthetixOps Incident Triage Agent (ADK-Python)

A strictly synthetic, production-patterned **Enterprise Incident Triage & Runbook Assistant** built with **Google ADK-Python** for the *AI in 5 Days* Final Project Assessment.

> **Security Note:** All tickets, services, and runbooks in this repository are 100% synthetic. No real customer, production, or internal data or credentials are included.

## Architecture

- **Coordinator (`triage_coordinator_agent`, `gemini-2.5-pro`)**: Enforces the system constitution, routes requests, and coordinates sub-agents.
- **Sequential Investigation Pipeline (`investigation_pipeline_agent`)**:
  1. `intake_classifier_agent` (`gemini-2.5-flash`): Fast ticket lookup and P1–P4 severity classification.
  2. `runbook_research_agent` (`gemini-2.5-pro`): Vector runbook retrieval and remediation planning.
- **HITL Escalation Executor (`escalation_executor_agent`, `gemini-2.5-flash`)**: Stages P1/P2 escalations with an approval token and blocks execution until explicit human confirmation.

## AgentOps Code Review Matrix Coverage

| Category | Criterion | Implementation |
| :--- | :--- | :--- |
| **1. Tool & Interface Design** | Comprehensive Tool Docstrings | [`src/tools/incident_tools.py`](src/tools/incident_tools.py) |
| | Descriptive Naming | Specific verbs (`lookup_synthetic_ticket_history`, `classify_service_incident_severity`, etc.) |
| | Explicit JSON Schemas | Pydantic v2 input/output models in [`src/tools/schemas.py`](src/tools/schemas.py) |
| | Guided Error Handling | `ToolErrorResponse` with `recoverable` and `recovery_hint` |
| **2. Context & Memory** | Robust System Instructions | Constitution & constraints in [`src/agents/prompts.py`](src/agents/prompts.py) |
| | History Compaction | `ContextCompactionManager` + ADK `EventsCompactionConfig` |
| | Persistent Session State | SQLite session/turn store + `SyntheticVectorStore` in [`src/context/session_store.py`](src/context/session_store.py) |
| | Async Memory Operations | Background `asyncio.Queue` worker in [`src/context/memory_bank.py`](src/context/memory_bank.py) |
| **3. Orchestration & Logic** | Multi-Agent Patterns | Coordinator + `SequentialAgent` + specialized `LlmAgent`s in [`src/agents/coordinator.py`](src/agents/coordinator.py) |
| | Strategic Model Routing | `gemini-2.5-flash` for intake/escalation; `gemini-2.5-pro` for planning |
| | Guardrails & Policy Plugins | `AgentOpsPolicyPlugin` (`BasePlugin`) in [`src/plugins/policy_plugin.py`](src/plugins/policy_plugin.py) |
| | Human-in-the-Loop Hooks | `before_tool_callback` + `request_human_approval_for_incident_escalation` |
| **4. Observability & Tracing** | Structured JSON Logging | `StructuredJsonLogger` in [`src/observability/logger.py`](src/observability/logger.py) |
| | Intent vs. Outcome Capture | `IntentOutcomeTracker` logging `AGENT_INTENT` & `AGENT_OUTCOME` |
| | Distributed Tracing | OpenTelemetry spans in [`src/observability/tracing.py`](src/observability/tracing.py) |
| | PII Redaction | `PIIRedactor` (regex + optional Cloud DLP) in [`src/observability/pii_redactor.py`](src/observability/pii_redactor.py) |
| **5. Infrastructure & CI/CD** | Automated Evaluation Suites | [`evals/golden_dataset.json`](evals/golden_dataset.json), [`tests/test_agent_eval.py`](tests/test_agent_eval.py), [`.github/workflows/ci.yml`](.github/workflows/ci.yml) |
| | Infrastructure as Code | Terraform in [`infra/terraform/`](infra/terraform/main.tf) |
| | Secure Secret Management | `SecretProvider` (GCP Secret Manager + env fallback) in [`src/config/secrets.py`](src/config/secrets.py) |

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env  # add GEMINI_API_KEY locally; use Secret Manager in prod
pytest -v
```

## Deploy with ADK / Agent CLI

```bash
# Provision IAM, Secret Manager, and GCS state bucket
cd infra/terraform && terraform init && terraform apply -var="project_id=YOUR_PROJECT_ID"

# Deploy agent to Vertex AI Agent Engine / Cloud Run
adk deploy agent_engine --project=YOUR_PROJECT_ID --region=us-central1 src/agents
```
