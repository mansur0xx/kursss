import base64
import json
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


def _kc_headers(sub: str, email: str, name: str, role: str) -> dict[str, str]:
    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    payload = {
        "sub": sub,
        "iss": settings.keycloak_issuer,
        "aud": settings.KEYCLOAK_AUDIENCE,
        "exp": now + 300,
        "email": email,
        "name": name,
        "realm_access": {"roles": [role]},
    }
    h = base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"=").decode()
    p = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    s = base64.urlsafe_b64encode(b"sig").rstrip(b"=").decode()
    return {"Authorization": f"Bearer {h}.{p}.{s}"}


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def teacher_headers() -> dict[str, str]:
    return _kc_headers("kc-boundary-teacher", "teacher@boundary.kz", "Teacher", "teacher")


@pytest.fixture
def student_headers() -> dict[str, str]:
    return _kc_headers("kc-boundary-student", "student@boundary.kz", "Student", "student")


@pytest.fixture
def draft_quiz_id(client: TestClient, teacher_headers: dict[str, str]) -> int:
    res = client.post(
        "/api/quizzes",
        headers=teacher_headers,
        json={"title": "Boundary Quiz", "topic": "Testing"},
    )
    assert res.status_code == 201
    return int(res.json()["id"])


@pytest.fixture
def published_quiz_id(
    client: TestClient, teacher_headers: dict[str, str], draft_quiz_id: int
) -> int:
    q_res = client.post(
        f"/api/quizzes/{draft_quiz_id}/questions",
        headers=teacher_headers,
        json={"prompt": "2+2?", "options": ["3", "4"], "correct_index": 1},
    )
    assert q_res.status_code == 201
    pub_res = client.post(f"/api/quizzes/{draft_quiz_id}/publish", headers=teacher_headers)
    assert pub_res.status_code == 200
    return draft_quiz_id


@pytest.fixture(autouse=True)
def stub_ollama(monkeypatch: pytest.MonkeyPatch) -> None:
    """Нақты Ollama/LLM шақырылмауын кепілдейді."""
    monkeypatch.setattr("app.services.ai_service._try_ollama_questions", lambda topic, count: None)


# ---------------------------------------------------------------------------
# 1. AI generate-questions кіріс шекаралары (GenerateQuestionsRequest)
#    topic: min_length=2, max_length=200
#    count: ge=1, le=10
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("payload", "expected_field"),
    [
        pytest.param({"topic": "a", "count": 3}, "topic", id="ai_topic_min_minus_1"),
        pytest.param({"topic": "a" * 201, "count": 3}, "topic", id="ai_topic_max_plus_1"),
        pytest.param({"topic": "Python", "count": 0}, "count", id="ai_count_min_minus_1"),
        pytest.param({"topic": "Python", "count": 11}, "count", id="ai_count_max_plus_1"),
    ],
)
def test_ai_generate_questions_out_of_bounds_returns_422(
    client: TestClient,
    teacher_headers: dict[str, str],
    draft_quiz_id: int,
    payload: dict[str, Any],
    expected_field: str,
) -> None:
    res = client.post(
        f"/api/quizzes/{draft_quiz_id}/generate-questions",
        headers=teacher_headers,
        json=payload,
    )
    assert res.status_code == 422
    assert res.json()["detail"][0]["loc"][-1] == expected_field


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"topic": "ab", "count": 3}, id="ai_topic_exact_min_2"),
        pytest.param({"topic": "a" * 200, "count": 3}, id="ai_topic_exact_max_200"),
        pytest.param({"topic": "Python", "count": 1}, id="ai_count_exact_min_1"),
        pytest.param({"topic": "Python", "count": 10}, id="ai_count_exact_max_10"),
    ],
)
def test_ai_generate_questions_exact_boundaries_succeed(
    client: TestClient,
    teacher_headers: dict[str, str],
    draft_quiz_id: int,
    payload: dict[str, Any],
) -> None:
    res = client.post(
        f"/api/quizzes/{draft_quiz_id}/generate-questions",
        headers=teacher_headers,
        json=payload,
    )
    assert res.status_code == 201
    assert len(res.json()["questions"]) == payload["count"]


# ---------------------------------------------------------------------------
# 2. QuizCreate / QuizUpdate кіріс шекаралары
#    title: min_length=1, max_length=200
#    topic: max_length=120
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("payload", "expected_field"),
    [
        pytest.param({"title": "", "topic": "Math"}, "title", id="quiz_title_min_minus_1"),
        pytest.param({"title": "t" * 201, "topic": "Math"}, "title", id="quiz_title_max_plus_1"),
        pytest.param({"title": "Valid", "topic": "k" * 121}, "topic", id="quiz_topic_max_plus_1"),
    ],
)
def test_quiz_create_out_of_bounds_returns_422(
    client: TestClient,
    teacher_headers: dict[str, str],
    payload: dict[str, Any],
    expected_field: str,
) -> None:
    res = client.post("/api/quizzes", headers=teacher_headers, json=payload)
    assert res.status_code == 422
    assert res.json()["detail"][0]["loc"][-1] == expected_field


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"title": "A", "topic": ""}, id="quiz_title_exact_min_1_topic_empty"),
        pytest.param({"title": "t" * 200, "topic": "k" * 120}, id="quiz_title_max_200_topic_max_120"),
    ],
)
def test_quiz_create_exact_boundaries_succeed(
    client: TestClient,
    teacher_headers: dict[str, str],
    payload: dict[str, Any],
) -> None:
    res = client.post("/api/quizzes", headers=teacher_headers, json=payload)
    assert res.status_code == 201


@pytest.mark.parametrize(
    ("payload", "expected_field"),
    [
        pytest.param({"title": ""}, "title", id="quiz_patch_title_min_minus_1"),
        pytest.param({"title": "t" * 201}, "title", id="quiz_patch_title_max_plus_1"),
        pytest.param({"topic": "k" * 121}, "topic", id="quiz_patch_topic_max_plus_1"),
    ],
)
def test_quiz_patch_out_of_bounds_returns_422(
    client: TestClient,
    teacher_headers: dict[str, str],
    draft_quiz_id: int,
    payload: dict[str, Any],
    expected_field: str,
) -> None:
    res = client.patch(f"/api/quizzes/{draft_quiz_id}", headers=teacher_headers, json=payload)
    assert res.status_code == 422
    assert res.json()["detail"][0]["loc"][-1] == expected_field


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"title": "A", "topic": ""}, id="quiz_patch_exact_min"),
        pytest.param({"title": "t" * 200, "topic": "k" * 120}, id="quiz_patch_exact_max"),
    ],
)
def test_quiz_patch_exact_boundaries_return_200(
    client: TestClient,
    teacher_headers: dict[str, str],
    draft_quiz_id: int,
    payload: dict[str, Any],
) -> None:
    res = client.patch(f"/api/quizzes/{draft_quiz_id}", headers=teacher_headers, json=payload)
    assert res.status_code == 200


# ---------------------------------------------------------------------------
# 3. QuestionCreate кіріс шекаралары
#    prompt: min_length=1
#    options: min_length=2, max_length=6
#    correct_index: ge=0
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("payload", "expected_field"),
    [
        pytest.param(
            {"prompt": "", "options": ["A", "B"], "correct_index": 0},
            "prompt",
            id="question_prompt_min_minus_1",
        ),
        pytest.param(
            {"prompt": "Q?", "options": ["Only one"], "correct_index": 0},
            "options",
            id="question_options_min_minus_1",
        ),
        pytest.param(
            {"prompt": "Q?", "options": ["1", "2", "3", "4", "5", "6", "7"], "correct_index": 0},
            "options",
            id="question_options_max_plus_1",
        ),
        pytest.param(
            {"prompt": "Q?", "options": ["A", "B"], "correct_index": -1},
            "correct_index",
            id="question_correct_index_min_minus_1",
        ),
    ],
)
def test_question_create_out_of_bounds_returns_422(
    client: TestClient,
    teacher_headers: dict[str, str],
    draft_quiz_id: int,
    payload: dict[str, Any],
    expected_field: str,
) -> None:
    res = client.post(
        f"/api/quizzes/{draft_quiz_id}/questions",
        headers=teacher_headers,
        json=payload,
    )
    assert res.status_code == 422
    assert res.json()["detail"][0]["loc"][-1] == expected_field


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(
            {"prompt": "?", "options": ["A", "B"], "correct_index": 0},
            id="question_exact_min_prompt_1_options_2_index_0",
        ),
        pytest.param(
            {"prompt": "Max options?", "options": ["1", "2", "3", "4", "5", "6"], "correct_index": 5},
            id="question_exact_max_options_6",
        ),
    ],
)
def test_question_create_exact_boundaries_succeed(
    client: TestClient,
    teacher_headers: dict[str, str],
    draft_quiz_id: int,
    payload: dict[str, Any],
) -> None:
    res = client.post(
        f"/api/quizzes/{draft_quiz_id}/questions",
        headers=teacher_headers,
        json=payload,
    )
    assert res.status_code == 201


# ---------------------------------------------------------------------------
# 4. AttemptCreate кіріс шекаралары
#    answers: min_length=1
# ---------------------------------------------------------------------------


def test_attempt_answers_empty_returns_422(
    client: TestClient,
    student_headers: dict[str, str],
    published_quiz_id: int,
) -> None:
    res = client.post(
        f"/api/quizzes/{published_quiz_id}/attempts",
        headers=student_headers,
        json={"answers": []},
    )
    assert res.status_code == 422
    assert res.json()["detail"][0]["loc"][-1] == "answers"


def test_attempt_answers_exact_min_succeeds(
    client: TestClient,
    student_headers: dict[str, str],
    published_quiz_id: int,
) -> None:
    res = client.post(
        f"/api/quizzes/{published_quiz_id}/attempts",
        headers=student_headers,
        json={"answers": [1]},
    )
    assert res.status_code == 201


# ---------------------------------------------------------------------------
# 5. PROTECTED торы: токенсіз барлық қорғалған endpoint-тер -> 401
# ---------------------------------------------------------------------------

PROTECTED: list[tuple[str, str]] = [
    ("GET", "/api/auth/me"),
    ("GET", "/api/users"),
    ("GET", "/api/users/1"),
    ("DELETE", "/api/users/1"),
    ("GET", "/api/quizzes"),
    ("POST", "/api/quizzes"),
    ("GET", "/api/quizzes/1"),
    ("PATCH", "/api/quizzes/1"),
    ("DELETE", "/api/quizzes/1"),
    ("POST", "/api/quizzes/1/publish"),
    ("POST", "/api/quizzes/1/questions"),
    ("PATCH", "/api/questions/1"),
    ("DELETE", "/api/questions/1"),
    ("POST", "/api/quizzes/1/attempts"),
    ("GET", "/api/attempts/me"),
    ("GET", "/api/quizzes/1/results"),
    ("GET", "/api/quizzes/1/results/export"),
    ("POST", "/api/quizzes/1/generate-questions"),
]


@pytest.mark.parametrize(
    ("method", "path"),
    PROTECTED,
    ids=[f"{method}_{path}" for method, path in PROTECTED],
)
def test_protected_endpoints_require_auth_401(
    client: TestClient,
    method: str,
    path: str,
) -> None:
    res = client.request(method, path)
    assert res.status_code == 401
