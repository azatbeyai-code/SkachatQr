"""Language-aware AI service; intentionally not wired into bot handlers yet."""
from .client import OpenAICompatibleClient
from .config import AIConfig
from .memory import ConversationMemory


_LANGUAGE_NAMES = {
    "kaa": "Qaraqalpaqsha",
    "uz": "O‘zbekcha",
    "ru": "Russian",
}


class AIAssistant:
    def __init__(self, config: AIConfig | None = None):
        self.config = config or AIConfig.from_env()
        self.client = OpenAICompatibleClient(self.config)
        self.memory = ConversationMemory(
            self.config.memory_db_path,
            self.config.max_history,
        )

    async def reply(self, user_id: int, language: str, user_text: str) -> str:
        if not self.config.ready:
            raise RuntimeError("AI assistant is disabled or missing gateway credentials.")
        language_name = _LANGUAGE_NAMES.get(language, _LANGUAGE_NAMES["kaa"])
        messages = [{
            "role": "system",
            "content": (
                "You are the SkachatQr assistant. Help users with the bot and general "
                "questions. Never claim to have changed code, deployed services, or "
                "performed an action unless a connected tool confirms it. "
                f"Reply in {language_name}. Be concise and clear."
            ),
        }]
        messages.extend(self.memory.history(user_id))
        messages.append({"role": "user", "content": user_text[:12000]})
        answer = await self.client.complete(messages)
        self.memory.add(user_id, "user", user_text)
        self.memory.add(user_id, "assistant", answer)
        return answer
