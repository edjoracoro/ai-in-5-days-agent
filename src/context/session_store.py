"""Persistent session state & synthetic vector knowledge store.

Persists multi-turn conversation history, session state variables, and
retrievable runbook/incident embeddings in SQLite so context survives
process restarts without external database dependencies in local dev.
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.observability.pii_redactor import PIIRedactor


class PersistentSessionStore:
    """SQLite-backed persistent session and conversation turn store."""

    def __init__(
        self,
        db_path: str = "./synthetix_sessions.db",
        redactor: Optional[PIIRedactor] = None,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.redactor = redactor or PIIRedactor()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    state_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    token_estimate INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES sessions(session_id)
                );
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def upsert_session(
        self, session_id: str, user_id: str, state: Optional[dict[str, Any]] = None
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        clean_state = self.redactor.redact_value(state or {})
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (session_id, user_id, state_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    state_json = excluded.state_json,
                    updated_at = excluded.updated_at
                """,
                (session_id, user_id, json.dumps(clean_state), now),
            )

    def get_session_state(self, session_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT state_json FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
            return json.loads(row["state_json"]) if row else {}

    def append_turn(self, session_id: str, user_id: str, role: str, content: str) -> None:
        self.upsert_session(session_id, user_id, self.get_session_state(session_id))
        clean_content = self.redactor.redact_text(content)
        token_estimate = max(1, len(clean_content) // 4)
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO turns (session_id, role, content, token_estimate, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, role, clean_content, token_estimate, now),
            )

    def get_turns(self, session_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT role, content, token_estimate, created_at FROM turns WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def save_memory(self, session_id: str, category: str, summary: str) -> None:
        clean_summary = self.redactor.redact_text(summary)
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO memories (session_id, category, summary, created_at) VALUES (?, ?, ?, ?)",
                (session_id, category, clean_summary, now),
            )

    def get_memories(self, session_id: Optional[str] = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if session_id:
                rows = conn.execute(
                    "SELECT session_id, category, summary, created_at FROM memories WHERE session_id = ? ORDER BY id DESC",
                    (session_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT session_id, category, summary, created_at FROM memories ORDER BY id DESC"
                ).fetchall()
            return [dict(r) for r in rows]


class SyntheticVectorStore:
    """Lightweight cosine-similarity vector store over synthetic runbooks."""

    def __init__(self, documents: Optional[list[dict[str, str]]] = None) -> None:
        self._docs: list[dict[str, Any]] = []
        for doc in documents or []:
            self.add_document(doc["id"], doc["title"], doc["content"])

    @staticmethod
    def _embed(text: str) -> Counter[str]:
        tokens = [t.strip(".,:;!?()[]{}\"'").lower() for t in text.split()]
        return Counter(t for t in tokens if len(t) > 2)

    @staticmethod
    def _cosine(a: Counter[str], b: Counter[str]) -> float:
        if not a or not b:
            return 0.0
        common = set(a.keys()) & set(b.keys())
        dot = sum(a[k] * b[k] for k in common)
        norm_a = math.sqrt(sum(v * v for v in a.values()))
        norm_b = math.sqrt(sum(v * v for v in b.values()))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return dot / (norm_a * norm_b)

    def add_document(self, doc_id: str, title: str, content: str) -> None:
        self._docs.append(
            {
                "id": doc_id,
                "title": title,
                "content": content,
                "vector": self._embed(f"{title} {content}"),
            }
        )

    def search(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        q_vec = self._embed(query)
        scored = [
            {
                "id": doc["id"],
                "title": doc["title"],
                "content": doc["content"],
                "score": round(self._cosine(q_vec, doc["vector"]), 4),
            }
            for doc in self._docs
        ]
        scored.sort(key=lambda item: item["score"], reverse=True)
        return [item for item in scored[:top_k] if item["score"] > 0.0]
