"""Environment-backed configuration for the optional AI assistant."""
from dataclasses import dataclass
import os


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass(frozen=True)
class AIConfig:
    enabled: bool
    api_base_url: str
    api_key: str
    model: str
    memory_db_path: str
    request_timeout: float
    max_history: int

    @classmethod
    def from_env(cls) -> "AIConfig":
        return cls(
            enabled=_env("AI_ASSISTANT_ENABLED", "false").lower() in {"1", "true", "yes", "on"},
            api_base_url=_env("FREE_LLM_API_BASE_URL", "http://127.0.0.1:3001/v1").rstrip("/"),
            api_key=_env("FREE_LLM_API_KEY"),
            model=_env("FREE_LLM_MODEL"),
            memory_db_path=_env("AI_MEMORY_DB_PATH", "/data/ai_memory.sqlite3"),
            request_timeout=float(_env("AI_REQUEST_TIMEOUT", "45")),
            max_history=max(0, min(30, int(_env("AI_MAX_HISTORY", "12")))),
        )

    @property
    def ready(self) -> bool:
        return self.enabled and bool(self.api_key) and bool(self.model)
