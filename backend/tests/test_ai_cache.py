import base64
import json
import time

import fakeredis
import pytest
import redis
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services import ai_service

client = TestClient(app)


def _teacher_headers() -> dict[str, str]:
    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    payload = {
        "sub": "kc-cache-teacher",
        "iss": settings.keycloak_issuer,
        "aud": settings.KEYCLOAK_AUDIENCE,
        "exp": now + 300,
        "email": "cache-teacher@demo.kz",
        "name": "Cache Teacher",
        "realm_access": {"roles": ["teacher"]},
    }
    h = base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"=").decode()
    p = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    s = base64.urlsafe_b64encode(b"sig").rstrip(b"=").decode()
    return {"Authorization": f"Bearer {h}.{p}.{s}"}


def _create_quiz(headers: dict[str, str]) -> int:
    res = client.post(
        "/api/quizzes",
        headers=headers,
        json={"title": "Cache Quiz", "topic": "Redis"},
    )
    assert res.status_code == 201
    return res.json()["id"]


def test_cache_key_changes_with_inputs_and_prompt_version():
    k1 = ai_service.build_cache_key(
        topic="Python", count=3, language="kk", model="qwen2.5-coder:3b", prompt_version="v1"
    )
    k2 = ai_service.build_cache_key(
        topic="Python", count=3, language="kk", model="qwen2.5-coder:3b", prompt_version="v1"
    )
    k_diff_lang = ai_service.build_cache_key(
        topic="Python", count=3, language="ru", model="qwen2.5-coder:3b", prompt_version="v1"
    )
    k_diff_ver = ai_service.build_cache_key(
        topic="Python", count=3, language="kk", model="qwen2.5-coder:3b", prompt_version="v2"
    )
    assert k1 == k2
    assert k1.startswith("ai:questions:")
    assert k1 != k_diff_lang
    assert k1 != k_diff_ver


def test_redis_cache_hit_returns_cache_source_and_skips_llm(monkeypatch: pytest.MonkeyPatch):
    fake_redis = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(ai_service, "_get_redis_client", lambda: fake_redis)

    llm_calls = 0

    def fake_ollama(topic: str, count: int):
        nonlocal llm_calls
        llm_calls += 1
        return [
            {
                "prompt": f"{topic} сұрағы #{i + 1}",
                "options": ["Дұрыс", "Қате 1", "Қате 2", "Қате 3"],
                "correct_index": 0,
            }
            for i in range(count)
        ]

    monkeypatch.setattr(ai_service, "_try_ollama_questions", fake_ollama)

    headers = _teacher_headers()
    quiz_id = _create_quiz(headers)

    # 1st call -> cache miss -> Ollama -> cached with 24h TTL
    r1 = client.post(
        f"/api/quizzes/{quiz_id}/generate-questions",
        headers=headers,
        json={"topic": "Redis кэш", "count": 2, "language": "kk"},
    )
    assert r1.status_code == 201
    assert r1.json()["source"] == "ollama"
    assert llm_calls == 1

    keys = fake_redis.keys("ai:questions:*")
    assert len(keys) == 1
    ttl = fake_redis.ttl(keys[0])
    assert 86000 <= ttl <= ai_service.CACHE_TTL_SECONDS

    # 2nd call with same parameters -> cache hit -> source="cache", LLM not called again
    r2 = client.post(
        f"/api/quizzes/{quiz_id}/generate-questions",
        headers=headers,
        json={"topic": "Redis кэш", "count": 2, "language": "kk"},
    )
    assert r2.status_code == 201
    assert r2.json()["source"] == "cache"
    assert len(r2.json()["questions"]) == 2
    assert r2.json()["questions"][0]["source"] == "cache"
    assert llm_calls == 1


def test_fallback_is_never_cached(monkeypatch: pytest.MonkeyPatch):
    fake_redis = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(ai_service, "_get_redis_client", lambda: fake_redis)
    monkeypatch.setattr(ai_service, "_try_ollama_questions", lambda topic, count: None)

    headers = _teacher_headers()
    quiz_id = _create_quiz(headers)

    r1 = client.post(
        f"/api/quizzes/{quiz_id}/generate-questions",
        headers=headers,
        json={"topic": "Fallback тақырыбы", "count": 2},
    )
    assert r1.status_code == 201
    assert r1.json()["source"] == "fallback"
    assert fake_redis.keys("*") == []


def test_redis_down_or_empty_url_works_without_500(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(ai_service, "_try_ollama_questions", lambda topic, count: None)
    headers = _teacher_headers()
    quiz_id = _create_quiz(headers)

    # 1. Empty REDIS_URL -> works without cache, no 500
    monkeypatch.setattr(settings, "REDIS_URL", "")
    r_empty = client.post(
        f"/api/quizzes/{quiz_id}/generate-questions",
        headers=headers,
        json={"topic": "No Redis", "count": 1},
    )
    assert r_empty.status_code == 201
    assert r_empty.json()["source"] == "fallback"

    # 2. Redis raises ConnectionError -> degrades gracefully, no 500
    class BrokenRedis:
        def get(self, _key: str):
            raise redis.ConnectionError("Redis is down")

        def setex(self, _key: str, _ttl: int, _value: str):
            raise redis.ConnectionError("Redis is down")

    monkeypatch.setattr(ai_service, "_get_redis_client", lambda: BrokenRedis())
    monkeypatch.setattr(
        ai_service,
        "_try_ollama_questions",
        lambda topic, count: [
            {"prompt": "OK", "options": ["A", "B"], "correct_index": 0}
        ],
    )
    r_down = client.post(
        f"/api/quizzes/{quiz_id}/generate-questions",
        headers=headers,
        json={"topic": "Redis Down", "count": 1},
    )
    assert r_down.status_code == 201
    assert r_down.json()["source"] == "ollama"
