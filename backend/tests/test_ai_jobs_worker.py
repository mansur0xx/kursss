import base64
import json
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import SessionLocal
from app.main import app
from app.services import ai_queue, ai_service
from app.worker import handle_delivery, process_ai_job

client = TestClient(app)


def _headers(sub: str, email: str, role: str) -> dict[str, str]:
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


def _create_quiz(headers: dict[str, str]) -> int:
    res = client.post(
        "/api/quizzes",
        headers=headers,
        json={"title": "Async AI Quiz", "topic": "RabbitMQ"},
    )
    assert res.status_code == 201
    return res.json()["id"]


def test_ai_jobs_endpoints_require_auth_401():
    assert client.post("/api/ai/jobs", json={"quiz_id": 1, "topic": "Test", "count": 2}).status_code == 401
    assert client.get("/api/ai/jobs/1").status_code == 401


def test_enqueue_returns_202_and_owner_only_get_404(monkeypatch: pytest.MonkeyPatch):
    published_ids: list[int] = []
    monkeypatch.setattr(ai_queue, "publish_ai_job", lambda job_id: published_ids.append(job_id))

    owner_h = _headers("kc-job-owner", "owner@demo.kz", "teacher")
    other_h = _headers("kc-job-other", "other@demo.kz", "teacher")
    student_h = _headers("kc-job-student", "student-job@demo.kz", "student")

    quiz_id = _create_quiz(owner_h)

    res = client.post(
        "/api/ai/jobs",
        headers=owner_h,
        json={"quiz_id": quiz_id, "topic": "RabbitMQ кезек", "count": 2},
    )
    assert res.status_code == 202
    data = res.json()
    assert data["status"] == "queued"
    job_id = data["id"]
    assert published_ids == [job_id]

    # Owner can view the job
    owner_get = client.get(f"/api/ai/jobs/{job_id}", headers=owner_h)
    assert owner_get.status_code == 200
    assert owner_get.json()["status"] == "queued"

    # Other teacher and student get 404 (not 403)
    assert client.get(f"/api/ai/jobs/{job_id}", headers=other_h).status_code == 404
    assert client.get(f"/api/ai/jobs/{job_id}", headers=student_h).status_code == 404


def test_worker_processes_job_acks_after_save_and_is_idempotent(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(ai_queue, "publish_ai_job", lambda job_id: None)
    monkeypatch.setattr(ai_service, "_get_redis_client", lambda: None)

    llm_calls = 0

    def fake_ollama(topic: str, count: int):
        nonlocal llm_calls
        llm_calls += 1
        return [
            {
                "prompt": f"{topic} сұрақ {i + 1}",
                "options": ["A", "B", "C", "D"],
                "correct_index": 0,
            }
            for i in range(count)
        ]

    monkeypatch.setattr(ai_service, "_try_ollama_questions", fake_ollama)

    owner_h = _headers("kc-worker-owner", "worker@demo.kz", "teacher")
    quiz_id = _create_quiz(owner_h)

    enqueue_res = client.post(
        "/api/ai/jobs",
        headers=owner_h,
        json={"quiz_id": quiz_id, "topic": "Worker", "count": 2},
    )
    assert enqueue_res.status_code == 202
    job_id = enqueue_res.json()["id"]

    # Fake channel verifies ack happens AFTER DB status is already "done"
    acked_tags: list[int] = []
    status_at_ack: list[str] = []

    class FakeChannel:
        def basic_ack(self, delivery_tag: int):
            acked_tags.append(delivery_tag)
            check = client.get(f"/api/ai/jobs/{job_id}", headers=owner_h)
            status_at_ack.append(check.json()["status"])

    handle_delivery(
        channel=FakeChannel(),
        method=SimpleNamespace(delivery_tag=42),
        body=json.dumps({"job_id": job_id}).encode("utf-8"),
        session_factory=SessionLocal,
    )

    assert acked_tags == [42]
    assert status_at_ack == ["done"]
    assert llm_calls == 1

    done_res = client.get(f"/api/ai/jobs/{job_id}", headers=owner_h)
    assert done_res.status_code == 200
    body = done_res.json()
    assert body["status"] == "done"
    assert body["result"]["source"] == "ollama"
    assert len(body["result"]["questions"]) == 2

    # Idempotency: re-running worker on a "done" job must NOT call LLM again
    with SessionLocal() as db:
        again = process_ai_job(db, job_id)
        assert again is not None
        assert again.status == "done"
    assert llm_calls == 1


def test_worker_marks_job_failed_on_error(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(ai_queue, "publish_ai_job", lambda job_id: None)

    owner_h = _headers("kc-fail-owner", "fail@demo.kz", "teacher")
    quiz_id = _create_quiz(owner_h)

    enqueue_res = client.post(
        "/api/ai/jobs",
        headers=owner_h,
        json={"quiz_id": quiz_id, "topic": "Broken", "count": 1},
    )
    assert enqueue_res.status_code == 202
    job_id = enqueue_res.json()["id"]

    def boom(*args, **kwargs):
        raise RuntimeError("Simulated LLM crash")

    monkeypatch.setattr(ai_service.AIService, "generate_questions_for_quiz", boom)

    with SessionLocal() as db:
        job = process_ai_job(db, job_id)
        assert job is not None
        assert job.status == "failed"
        assert "Simulated LLM crash" in (job.error or "")

    get_res = client.get(f"/api/ai/jobs/{job_id}", headers=owner_h)
    assert get_res.status_code == 200
    assert get_res.json()["status"] == "failed"
    assert "Simulated LLM crash" in get_res.json()["error"]
