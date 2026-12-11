from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.user import User
from app.routers.deps import (
    get_ai_service,
    get_current_user,
    raise_http_error,
    require_role,
)
from app.schemas.ai import (
    AIJobAccepted,
    AIJobCreate,
    AIJobRead,
    GenerateQuestionsRequest,
    GenerateQuestionsResponse,
    GenerateRequest,
    GenerateResponse,
)
from app.schemas.question import QuestionRead
from app.services.ai_job_service import AIJobService
from app.services.ai_service import AIService
from app.services.exceptions import AppError

router = APIRouter(prefix="/api", tags=["AI"])


@router.post("/ai/generate-questions", response_model=GenerateResponse)
def generate_questions_from_text(
    body: GenerateRequest,
    _user: User = Depends(require_role("teacher", "admin")),
    service: AIService = Depends(get_ai_service),
) -> GenerateResponse:
    return service.generate_questions(body)


@router.post(
    "/quizzes/{quiz_id}/generate-questions",
    response_model=GenerateQuestionsResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_questions(
    quiz_id: int,
    payload: GenerateQuestionsRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GenerateQuestionsResponse:
    service = AIService(db)
    try:
        source, questions = service.generate_questions_for_quiz(quiz_id, payload, current_user)
        warning = (
            "LLM қолжетімсіз — шаблон-сұрақтар (fallback) қайтарылды"
            if source == "fallback"
            else None
        )
        return GenerateQuestionsResponse(
            quiz_id=quiz_id,
            source=source,
            warning=warning,
            questions=[QuestionRead.model_validate(q) for q in questions],
        )
    except AppError as exc:
        raise_http_error(exc)


@router.post(
    "/ai/jobs",
    response_model=AIJobAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_ai_job(
    payload: AIJobCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AIJobAccepted:
    service = AIJobService(db)
    try:
        job = service.enqueue(payload, current_user)
        return AIJobAccepted.model_validate(job)
    except AppError as exc:
        raise_http_error(exc)


@router.get("/ai/jobs/{job_id}", response_model=AIJobRead)
def get_ai_job(
    job_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AIJobRead:
    service = AIJobService(db)
    try:
        job = service.get_for_owner(job_id, current_user)
        return AIJobRead.model_validate(job)
    except AppError as exc:
        raise_http_error(exc)
