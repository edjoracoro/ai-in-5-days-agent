"""Context history compaction to prevent token bloat across long sessions.

Implements both ADK-compatible EventsCompactionConfig settings and a
deterministic sliding-window + extractive summarizer for older turns.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CompactionResult:
    """Result of compacting conversation history."""

    summary: str
    retained_turns: list[dict[str, Any]]
    compacted_count: int
    total_tokens_after: int


class ContextCompactionManager:
    """Manages context window budgets via sliding windows and turn summarization."""

    def __init__(self, max_turns: int = 6, max_tokens: int = 4000) -> None:
        self.max_turns = max_turns
        self.max_tokens = max_tokens

    @staticmethod
    def estimate_tokens(turns: list[dict[str, Any]]) -> int:
        return sum(
            turn.get("token_estimate", max(1, len(turn.get("content", "")) // 4))
            for turn in turns
        )

    def compact(self, turns: list[dict[str, Any]]) -> CompactionResult:
        """Compact older turns into a concise summary when budgets are exceeded."""
        total_tokens = self.estimate_tokens(turns)
        if len(turns) <= self.max_turns and total_tokens <= self.max_tokens:
            return CompactionResult(
                summary="",
                retained_turns=list(turns),
                compacted_count=0,
                total_tokens_after=total_tokens,
            )

        split_idx = max(1, len(turns) - self.max_turns)
        older = turns[:split_idx]
        recent = list(turns[split_idx:])

        # Enforce token budget on retained recent turns too.
        while len(recent) > 1 and self.estimate_tokens(recent) > self.max_tokens:
            older.append(recent.pop(0))

        summary_lines = [
            f"- [{t.get('role', 'user')}]: {t.get('content', '')[:120]}"
            for t in older
        ]
        summary = "Compacted earlier conversation summary:\n" + "\n".join(summary_lines)
        return CompactionResult(
            summary=summary,
            retained_turns=recent,
            compacted_count=len(older),
            total_tokens_after=self.estimate_tokens(recent) + max(1, len(summary) // 4),
        )
