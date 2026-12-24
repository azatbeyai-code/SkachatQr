"""Per-user SQLite conversation memory stored on FadeHost persistent storage."""
import sqlite3
from pathlib import Path


class ConversationMemory:
    def __init__(self, database_path: str, max_history: int = 12):
        self.database_path = database_path
        self.max_history = max_history
        Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS ai_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_ai_messages_user_id_id "
                "ON ai_messages(user_id, id)"
            )

    def _connect(self):
        return sqlite3.connect(self.database_path, timeout=10)

    def add(self, user_id: int, role: str, content: str) -> None:
        if role not in {"user", "assistant"}:
            raise ValueError("Unsupported message role.")
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO ai_messages(user_id, role, content) VALUES (?, ?, ?)",
                (user_id, role, content[:12000]),
            )
            if self.max_history:
                connection.execute("""
                    DELETE FROM ai_messages
                    WHERE user_id = ? AND id NOT IN (
                        SELECT id FROM ai_messages
                        WHERE user_id = ?
                        ORDER BY id DESC LIMIT ?
                    )
                """, (user_id, user_id, self.max_history))
            else:
                connection.execute("DELETE FROM ai_messages WHERE user_id = ?", (user_id,))

    def history(self, user_id: int) -> list[dict[str, str]]:
        if not self.max_history:
            return []
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT role, content FROM (
                    SELECT id, role, content FROM ai_messages
                    WHERE user_id = ? ORDER BY id DESC LIMIT ?
                ) ORDER BY id ASC
            """, (user_id, self.max_history)).fetchall()
        return [{"role": role, "content": content} for role, content in rows]

    def clear(self, user_id: int) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM ai_messages WHERE user_id = ?", (user_id,))
