import tempfile
import unittest
from pathlib import Path

from ai_assistant.config import AIConfig
from ai_assistant.memory import ConversationMemory


class AIConfigTests(unittest.TestCase):
    def test_disabled_by_default(self):
        config = AIConfig(
            enabled=False,
            api_base_url="http://127.0.0.1:3001/v1",
            api_key="",
            model="",
            memory_db_path="/tmp/skachatqr-ai-test.sqlite3",
            request_timeout=45,
            max_history=12,
        )
        self.assertFalse(config.ready)


class ConversationMemoryTests(unittest.TestCase):
    def test_history_is_isolated_and_limited(self):
        with tempfile.TemporaryDirectory() as directory:
            memory = ConversationMemory(str(Path(directory) / "memory.sqlite3"), max_history=2)
            memory.add(100, "user", "first")
            memory.add(100, "assistant", "second")
            memory.add(100, "user", "third")
            memory.add(200, "user", "other user")
            self.assertEqual(
                memory.history(100),
                [
                    {"role": "assistant", "content": "second"},
                    {"role": "user", "content": "third"},
                ],
            )
            self.assertEqual(
                memory.history(200),
                [{"role": "user", "content": "other user"}],
            )
            memory.clear(100)
            self.assertEqual(memory.history(100), [])


if __name__ == "__main__":
    unittest.main()
