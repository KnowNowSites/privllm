"""SQLite-backed conversation store for PrivLLM.

Stores conversations and their messages in a single SQLite file. Uses WAL
mode for concurrent reads. All methods open a fresh connection — the overhead
is trivial for the low write rate of a chat application.
"""
from __future__ import annotations

import sqlite3
import time
import uuid
from pathlib import Path
from typing import Optional


class ConversationStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._conn() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    model_id TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS harness_sessions (
                    session_id TEXT PRIMARY KEY,
                    model_id TEXT NOT NULL,
                    working_dir TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    messages_json TEXT NOT NULL,
                    read_paths_json TEXT NOT NULL,
                    turns_used INTEGER NOT NULL,
                    last_prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    context_limit INTEGER NOT NULL DEFAULT 8192,
                    server_ctx INTEGER NOT NULL DEFAULT 16384
                );
                CREATE INDEX IF NOT EXISTS idx_messages_conv
                    ON messages(conversation_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_conversations_updated
                    ON conversations(updated_at DESC);
            """)

            # Migration: CREATE TABLE IF NOT EXISTS does not add columns to a
            # table that already exists, so add them here if a pre-migration
            # DB is present. Safe to run on every startup.
            cols = {
                r["name"]
                for r in conn.execute("PRAGMA table_info(harness_sessions)")
            }
            if "context_limit" not in cols:
                conn.execute(
                    "ALTER TABLE harness_sessions "
                    "ADD COLUMN context_limit INTEGER NOT NULL DEFAULT 8192"
                )
            if "server_ctx" not in cols:
                conn.execute(
                    "ALTER TABLE harness_sessions "
                    "ADD COLUMN server_ctx INTEGER NOT NULL DEFAULT 16384"
                )

    def save_harness_session(
        self,
        session_id: str,
        model_id: str,
        working_dir: str,
        created_at: float,
        messages: list[dict],
        read_paths: set[str],
        turns_used: int,
        last_prompt_tokens: int,
        context_limit: int = 8192,
        server_ctx: int = 16384,
    ) -> None:
        import json
        now = time.time()
        with self._conn() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO harness_sessions
                   (session_id, model_id, working_dir, created_at, updated_at,
                    messages_json, read_paths_json, turns_used, last_prompt_tokens,
                    context_limit, server_ctx)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    session_id, model_id, working_dir, created_at, now,
                    json.dumps(messages), json.dumps(sorted(read_paths)),
                    turns_used, last_prompt_tokens,
                    context_limit, server_ctx,
                ),
            )

    def load_harness_session(self, session_id: str) -> Optional[dict]:
        import json
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM harness_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["messages"] = json.loads(d.pop("messages_json"))
            d["read_paths"] = set(json.loads(d.pop("read_paths_json")))
            return d

    def list_harness_sessions(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT session_id, model_id, working_dir, created_at, "
                "updated_at, turns_used, last_prompt_tokens, "
                "context_limit, server_ctx "
                "FROM harness_sessions ORDER BY updated_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    # ---------- CRUD ----------

    def list_conversations(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT c.id, c.title, c.model_id, c.created_at, c.updated_at,
                       (SELECT COUNT(*) FROM messages WHERE conversation_id = c.id) AS message_count
                FROM conversations c
                ORDER BY c.updated_at DESC
            """).fetchall()
            return [dict(r) for r in rows]

    def create_conversation(self, title: str = "New Chat", model_id: Optional[str] = None) -> dict:
        conv_id = str(uuid.uuid4())
        now = time.time()
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO conversations (id, title, model_id, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (conv_id, title, model_id, now, now),
            )
        return {
            "id": conv_id,
            "title": title,
            "model_id": model_id,
            "created_at": now,
            "updated_at": now,
            "message_count": 0,
        }

    def get_conversation(self, conv_id: str) -> Optional[dict]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM conversations WHERE id = ?", (conv_id,)
            ).fetchone()
            if not row:
                return None
            conv = dict(row)
            msgs = conn.execute(
                "SELECT id, role, content, created_at FROM messages "
                "WHERE conversation_id = ? ORDER BY created_at ASC",
                (conv_id,),
            ).fetchall()
            conv["messages"] = [dict(m) for m in msgs]
            return conv

    def update_conversation(
        self,
        conv_id: str,
        title: Optional[str] = None,
        model_id: Optional[str] = None,
    ) -> bool:
        with self._conn() as conn:
            updates = []
            params: list = []
            if title is not None:
                updates.append("title = ?")
                params.append(title)
            if model_id is not None:
                updates.append("model_id = ?")
                params.append(model_id)
            if not updates:
                return False
            updates.append("updated_at = ?")
            params.append(time.time())
            params.append(conv_id)
            cur = conn.execute(
                f"UPDATE conversations SET {', '.join(updates)} WHERE id = ?", params
            )
            return cur.rowcount > 0

    def delete_conversation(self, conv_id: str) -> bool:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
            return cur.rowcount > 0

    # ---------- Messages ----------

    def append_message(self, conv_id: str, role: str, content: str) -> dict:
        now = time.time()
        with self._conn() as conn:
            exists = conn.execute(
                "SELECT 1 FROM conversations WHERE id = ?", (conv_id,)
            ).fetchone()
            if not exists:
                raise ValueError(f"Conversation not found: {conv_id}")

            cur = conn.execute(
                "INSERT INTO messages (conversation_id, role, content, created_at) "
                "VALUES (?, ?, ?, ?)",
                (conv_id, role, content, now),
            )
            msg_id = cur.lastrowid

            # Auto-title from the FIRST user message in this conversation
            if role == "user":
                user_count = conn.execute(
                    "SELECT COUNT(*) FROM messages "
                    "WHERE conversation_id = ? AND role = 'user'",
                    (conv_id,),
                ).fetchone()[0]
                if user_count == 1:
                    stripped = " ".join(content.strip().split())
                    title = stripped[:60] + ("..." if len(stripped) > 60 else "")
                    conn.execute(
                        "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                        (title or "New Chat", now, conv_id),
                    )
                else:
                    conn.execute(
                        "UPDATE conversations SET updated_at = ? WHERE id = ?",
                        (now, conv_id),
                    )
            else:
                conn.execute(
                    "UPDATE conversations SET updated_at = ? WHERE id = ?",
                    (now, conv_id),
                )

            return {
                "id": msg_id,
                "conversation_id": conv_id,
                "role": role,
                "content": content,
                "created_at": now,
            }

    def clear_messages(self, conv_id: str) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                "DELETE FROM messages WHERE conversation_id = ?", (conv_id,)
            )
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (time.time(), conv_id),
            )
            return cur.rowcount