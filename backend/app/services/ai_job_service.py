from collections.abc import Callable

from sqlalchemy.orm import Session

from app.models.ai_job import AIJob
from app.models.user import User
from app.repositories.ai_job_repository import AIJobRepository
from app.repositories.quiz_repository import QuizRepository
from app.schemas.ai import AIJobCreate
from app.services import ai_queue
from app.services.exceptions import BadRequestError, ForbiddenError, NotFoundError


class AIJobService:
    def __init__(
        self,
        db: Session,
        publisher: Callable[[int], None] | None = None,
    ) -> None:
        self.repo = AIJobRepository(db)
        self.quiz_repo = QuizRepository(db)
        self._publisher = publisher

    def enqueue(self, payload: AIJobCreate, current_user: User) -> AIJob:
        if current_user.role not in ("teacher", "admin"):
            raise ForbiddenError("Тек мұғалім немесе әкімші AI тапсырмасын жібере алады")
        quiz = self.quiz_repo.get(payload.quiz_id)
        if quiz is None:
            raise NotFoundError("Тест табылмады")
        if current_user.role == "teacher" and quiz.owner_id != current_user.id:
            raise ForbiddenError("Бөтен тестке AI тапсырмасын жіберуге болмайды")
        if quiz.is_published:
            raise BadRequestError("Жарияланған тестке сұрақ қосуға болмайды")

        job = self.repo.create(
            owner_id=current_user.id,
            quiz_id=quiz.id,
            topic=payload.topic,
            count=payload.count,
            language=payload.language,
        )
        publish_fn = self._publisher or ai_queue.publish_ai_job
        try:
            publish_fn(job.id)
        except Exception as exc:
            job.status = "failed"
            job.error = f"Кезекке жіберу қатесі: {exc}"[:500]
            self.repo.save(job)
            raise BadRequestError("Кезекке (RabbitMQ) жіберу сәтсіз аяқталды") from exc
        return job

    def get_for_owner(self, job_id: int, current_user: User) -> AIJob:
        job = self.repo.get(job_id)
        if job is None or job.owner_id != current_user.id:
            raise NotFoundError("Тапсырма табылмады")
        return job
