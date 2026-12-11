"""Asynchronous background memory consolidation.

Offloads expensive memory extraction and PII-scrubbed consolidation to an
asyncio background worker so user-facing agent responses never block.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Optional

from src.context.session_store import PersistentSessionStore
from src.observability.logger import StructuredJsonLogger
from src.observability.pii_redactor import PIIRedactor


@dataclass(frozen=True)
class MemoryRecord:
    """A durable memory item queued for asynchronous consolidation."""

    session_id: str
    category: str
    raw_content: str


class AsyncMemoryConsolidator:
    """Non-blocking background worker for memory extraction and persistence."""

    def __init__(
        self,
        store: PersistentSessionStore,
        logger: Optional[StructuredJsonLogger] = None,
        redactor: Optional[PIIRedactor] = None,
    ) -> None:
        self.store = store
        self.logger = logger or StructuredJsonLogger()
        self.redactor = redactor or PIIRedactor()
        self._queue: asyncio.Queue[MemoryRecord] = asyncio.Queue()
        self._worker_task: Optional[asyncio.Task[None]] = None

    def start(self) -> None:
        """Start the background consolidation task on the active event loop."""
        if self._worker_task is None or self._worker_task.done():
            self._worker_task = asyncio.create_task(self._run_worker())

    async def enqueue(self, session_id: str, category: str, raw_content: str) -> None:
        """Queue a memory consolidation job without blocking the caller."""
        self.start()
        await self._queue.put(
            MemoryRecord(session_id=session_id, category=category, raw_content=raw_content)
        )

    async def _run_worker(self) -> None:
        while True:
            record = await self._queue.get()
            try:
                sanitized = self.redactor.redact_text(record.raw_content)
                condensed = sanitized.strip().replace("\n", " ")[:300]
                self.store.save_memory(record.session_id, record.category, condensed)
                self.logger.log_event(
                    "ASYNC_MEMORY_CONSOLIDATED",
                    f"Consolidated {record.category} memory in background",
                    session_id=record.session_id,
                    metadata={"length": len(condensed)},
                )
            finally:
                self._queue.task_done()

    async def flush(self) -> None:
        """Wait for all queued background memory jobs to complete (for tests/shutdown)."""
        await self._queue.join()

    async def stop(self) -> None:
        """Gracefully drain and stop the background worker."""
        await self.flush()
        if self._worker_task and not self._worker_task.done():
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
