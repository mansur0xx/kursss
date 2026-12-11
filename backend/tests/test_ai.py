import base64
import json
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.llm.client import FakeLLMClient, LLMError
from app.main import app
from app.routers.deps import get_ai_service
from app.services.ai_service import AIService, fallback_questions

client = TestClient(app)

SAMPLE_TEXT = (
    "HTTP протоколы клиент пен сервер арасында дерек алмасу үшін қолданылады. "
    "REST архитектурасы ресурстарды нақты URL арқылы сипаттауға мүмкіндік береді. "
    "Pydantic кітапханасы кіріс және шығыс деректерін схема бойынша тексереді. "
    "FastAPI фреймворкі автоматты OpenAPI құжаттамасын құрастырады."
)


def _auth_headers(sub: str, email: str, role: str) -> dict[str, str]:
    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    payload = {
        "sub": sub,
        "iss": settings.keycloak_issuer,
        "aud": settings.KEYCLOAK_AUDIENCE,
        "exp": now + 300,
        "email": email,
        "name": email.split("@")[0],
        "realm_access": {"roles": [role]},
    }
    h = base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"=").decode()
    p = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    s = base64.urlsafe_b64encode(b"sig").rstrip(b"=").decode()
    return {"Authorization": f"Bearer {h}.{p}.{s}"}


@pytest.fixture(autouse=True)
def reset_ai_override():
    yield
    app.dependency_overrides.pop(get_ai_service, None)


class BrokenLLM:
    model = "broken"

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        raise LLMError("Ollama өшірулі")

    def status(self) -> str:
        return "down"


class InvalidJSONLLM:
    model = "bad-json"

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "questions": [
                {
                    "text": "Қате индексі бар сұрақ?",
                    "options": ["A", "B", "C", "D"],
                    "correct_index": 99,
                }
            ]
        }

    def status(self) -> str:
        return "up"


def test_generate_with_fake_llm():
    app.dependency_overrides[get_ai_service] = lambda: AIService(llm=FakeLLMClient())
    headers = _auth_headers("kc-ai-teacher", "ai-teacher@demo.kz", "teacher")

    res = client.post(
        "/api/ai/generate-questions",
        headers=headers,
        json={"text": SAMPLE_TEXT, "count": 3, "language": "kk"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "ai"
    assert body["model"] == "fake"
    assert body["warning"] is None
    assert len(body["questions"]) >= 1
    q = body["questions"][0]
    assert 0 <= q["correct_index"] < len(q["options"])


def test_llm_down_uses_fallback():
    app.dependency_overrides[get_ai_service] = lambda: AIService(llm=BrokenLLM())
    headers = _auth_headers("kc-ai-teacher-2", "ai-teacher2@demo.kz", "teacher")

    res = client.post(
        "/api/ai/generate-questions",
        headers=headers,
        json={"text": SAMPLE_TEXT, "count": 3, "language": "kk"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "fallback"
    assert body["model"] is None
    assert body["warning"]
    assert len(body["questions"]) == 3


def test_invalid_llm_json_is_rejected():
    app.dependency_overrides[get_ai_service] = lambda: AIService(llm=InvalidJSONLLM())
    headers = _auth_headers("kc-ai-teacher-3", "ai-teacher3@demo.kz", "teacher")

    res = client.post(
        "/api/ai/generate-questions",
        headers=headers,
        json={"text": SAMPLE_TEXT, "count": 2, "language": "kk"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "fallback"
    assert body["warning"]
    assert len(body["questions"]) == 2


def test_students_cannot_use_ai():
    app.dependency_overrides[get_ai_service] = lambda: AIService(llm=FakeLLMClient())
    headers = _auth_headers("kc-ai-student", "ai-student@demo.kz", "student")

    res = client.post(
        "/api/ai/generate-questions",
        headers=headers,
        json={"text": SAMPLE_TEXT, "count": 3, "language": "kk"},
    )
    assert res.status_code == 403


def test_too_short_text_returns_422():
    app.dependency_overrides[get_ai_service] = lambda: AIService(llm=FakeLLMClient())
    headers = _auth_headers("kc-ai-teacher-4", "ai-teacher4@demo.kz", "teacher")

    short_res = client.post(
        "/api/ai/generate-questions",
        headers=headers,
        json={"text": "Тым қысқа мәтін", "count": 3, "language": "kk"},
    )
    assert short_res.status_code == 422

    too_many_res = client.post(
        "/api/ai/generate-questions",
        headers=headers,
        json={"text": SAMPLE_TEXT, "count": 15, "language": "kk"},
    )
    assert too_many_res.status_code == 422


def test_fallback_answer_is_in_options():
    questions = fallback_questions(SAMPLE_TEXT, count=3)
    assert len(questions) == 3
    for q in questions:
        assert 2 <= len(q.options) <= 6
        assert 0 <= q.correct_index < len(q.options)
        answer = q.options[q.correct_index]
        assert answer in q.options
        assert answer.strip() != ""
