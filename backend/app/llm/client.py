import json
from typing import Any, Literal, Protocol

import httpx

from app.core.config import settings

LLMStatus = Literal["up", "model-missing", "down", "fake"]


class LLMError(Exception):
    pass


class LLMClient(Protocol):
    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]: ...

    def status(self) -> LLMStatus: ...


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: float = 30.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "format": schema,
            "stream": False,
            "options": {"temperature": 0.2},
        }
        try:
            response = httpx.post(
                f"{self.base_url}/api/chat",
                json=body,
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as exc:
            raise LLMError(
                f"LLM жауап беру уақыты өтті ({self.timeout_seconds} с)"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMError(f"LLM қатесі: {exc!r}") from exc

        content = data.get("message", {}).get("content")
        if not isinstance(content, str) or not content.strip():
            raise LLMError("LLM бос жауап қайтарды")

        try:
            parsed = json.loads(content)
        except ValueError as exc:
            raise LLMError(f"Модель жарамсыз JSON қайтарды: {exc}") from exc

        if not isinstance(parsed, dict):
            raise LLMError("Модель JSON объектісін қайтармады")
        return parsed

    def status(self) -> LLMStatus:
        try:
            response = httpx.get(
                f"{self.base_url}/api/tags",
                timeout=min(self.timeout_seconds, 3.0),
            )
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError):
            return "down"

        models = data.get("models", [])
        installed_names = {
            str(item.get("name", ""))
            for item in models
            if isinstance(item, dict)
        }
        if self.model in installed_names or f"{self.model}:latest" in installed_names:
            return "up"
        return "model-missing"


class FakeLLMClient:
    model: str = "fake"

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "topic": user_prompt[:80],
            "questions": [
                {
                    "text": "FakeLLM тест сұрағы: HTTP протоколы не үшін қолданылады?",
                    "options": [
                        "Клиент пен сервер арасында дерек алмасу үшін",
                        "Тек сурет салу үшін",
                        "Файлдарды архивтеу үшін",
                        "Принтерді қосу үшін",
                    ],
                    "correct_index": 0,
                }
            ],
        }

    def status(self) -> LLMStatus:
        return "fake"


def get_llm_client() -> LLMClient:
    if settings.llm_provider == "fake":
        return FakeLLMClient()
    return OllamaClient(
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
    )
