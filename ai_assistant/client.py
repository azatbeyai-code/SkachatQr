"""Small OpenAI-compatible client for FreeLLMAPI or another trusted gateway."""
import asyncio
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .config import AIConfig


class AIServiceError(RuntimeError):
    """Raised when the configured model gateway cannot answer."""


class OpenAICompatibleClient:
    def __init__(self, config: AIConfig):
        self.config = config

    async def complete(self, messages: list[dict[str, str]]) -> str:
        if not self.config.ready:
            raise AIServiceError("AI assistant is not configured.")

        payload = json.dumps({
            "model": self.config.model,
            "messages": messages,
            "temperature": 0.4,
        }).encode("utf-8")
        request = Request(
            f"{self.config.api_base_url}/chat/completions",
            data=payload,
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        def send() -> str:
            try:
                with urlopen(request, timeout=self.config.request_timeout) as response:
                    result = json.loads(response.read().decode("utf-8"))
            except HTTPError as exc:
                detail = exc.read(1000).decode("utf-8", errors="replace")
                raise AIServiceError(f"Model gateway returned HTTP {exc.code}: {detail}") from exc
            except (URLError, TimeoutError, OSError) as exc:
                raise AIServiceError(f"Model gateway connection failed: {exc}") from exc

            try:
                content = result["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as exc:
                raise AIServiceError("Model gateway returned an unexpected response.") from exc
            if not isinstance(content, str) or not content.strip():
                raise AIServiceError("Model gateway returned an empty answer.")
            return content.strip()

        return await asyncio.to_thread(send)
