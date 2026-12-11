"""Application entrypoint wiring secrets, tracing, session store, and async memory."""

from __future__ import annotations

import asyncio
import os
from typing import Optional

from src.agents.coordinator import build_agent_app
from src.config.secrets import AgentSettings, SecretProvider
from src.context.compaction import ContextCompactionManager
from src.context.memory_bank import AsyncMemoryConsolidator
from src.context.session_store import PersistentSessionStore
from src.observability.logger import StructuredJsonLogger
from src.observability.pii_redactor import PIIRedactor
from src.observability.tracing import init_tracing, trace_span


async def run_triage_turn(
    session_id: str,
    user_id: str,
    user_message: str,
    *,
    settings: Optional[AgentSettings] = None,
) -> dict[str, object]:
    """Execute a single governed triage turn with tracing, compaction, and async memory."""
    cfg = settings or AgentSettings.from_env()
    init_tracing(service_name="synthetix-ops-agent")

    secrets = SecretProvider(project_id=cfg.gcp_project_id)
    api_key = secrets.get_secret("gemini-api-key", env_var="GEMINI_API_KEY", required=False)
    if api_key and not os.getenv("GEMINI_API_KEY"):
        os.environ["GEMINI_API_KEY"] = api_key

    redactor = PIIRedactor(use_cloud_dlp=cfg.dlp_enabled, gcp_project_id=cfg.gcp_project_id)
    logger = StructuredJsonLogger(redactor=redactor)
    store = PersistentSessionStore(db_path=cfg.session_db_path, redactor=redactor)
    compactor = ContextCompactionManager(
        max_turns=cfg.max_history_turns, max_tokens=cfg.max_history_tokens
    )
    memory_consolidator = AsyncMemoryConsolidator(store=store, logger=logger, redactor=redactor)

    with trace_span("agent.run_triage_turn", {"session_id": session_id}):
        store.append_turn(session_id, user_id, "user", user_message)
        compacted = compactor.compact(store.get_turns(session_id))

        # Offload durable memory extraction asynchronously without blocking response
        await memory_consolidator.enqueue(
            session_id=session_id,
            category="triage_context",
            raw_content=user_message,
        )

        app, coordinator = build_agent_app(cfg)
        logger.log_event(
            "TRIAGE_TURN_READY",
            "Initialized ADK app and compacted context",
            session_id=session_id,
            agent_name=coordinator.name,
            metadata={
                "app_name": app.name,
                "retained_turns": len(compacted.retained_turns),
                "compacted_count": compacted.compacted_count,
            },
        )
        await memory_consolidator.stop()
        return {
            "app_name": app.name,
            "root_agent": coordinator.name,
            "retained_turns": len(compacted.retained_turns),
            "compacted_count": compacted.compacted_count,
        }


if __name__ == "__main__":  # pragma: no cover
    result = asyncio.run(
        run_triage_turn(
            session_id="demo-session-001",
            user_id="demo-operator",
            user_message="Investigate synthetic ticket SYN-1001 for checkout-api 503 errors.",
        )
    )
    print(result)
