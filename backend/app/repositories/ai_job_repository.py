from sqlalchemy.orm import Session

from app.models.ai_job import AIJob


class AIJobRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, job_id: int) -> AIJob | None:
        return self.db.get(AIJob, job_id)

    def create(
        self,
        *,
        owner_id: int,
        quiz_id: int,
        topic: str,
        count: int,
        language: str = "kk",
    ) -> AIJob:
        job = AIJob(
            owner_id=owner_id,
            quiz_id=quiz_id,
            topic=topic,
            count=count,
            language=language,
            status="queued",
        )
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def save(self, job: AIJob) -> AIJob:
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job
