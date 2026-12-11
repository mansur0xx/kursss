import json
import logging
import time
from typing import Any

import pika
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.ai_job import AIJob
from app.repositories.ai_job_repository import AIJobRepository
from app.repositories.user_repository import UserRepository
from app.schemas.ai import GenerateQuestionsRequest
from app.schemas.question import QuestionRead
from app.services.ai_queue import AI_JOBS_QUEUE
from app.services.ai_service import AIService

logger = logging.getLogger(__name__)


def process_ai_job(
    db: Session,
    job_id: int,
    redis_client: Any | None = None,
) -> AIJob | None:
    """Process a single AIJob. Idempotent for already-done jobs; marks errors as failed."""
    job_repo = AIJobRepository(db)
    user_repo = UserRepository(db)

    job = job_repo.get(job_id)
    if job is None:
        return None
    if job.status == "done":
        return job

    job.status = "running"
    job.error = None
    job_repo.save(job)

    try:
        owner = user_repo.get(job.owner_id)
        if owner is None:
            raise ValueError("Тапсырма иесі табылмады")

        service = AIService(db, redis_client=redis_client)
        payload = GenerateQuestionsRequest(
            topic=job.topic,
            count=job.count,
            language=job.language,
        )
        source, questions = service.generate_questions_for_quiz(job.quiz_id, payload, owner)
        warning = (
            "LLM қолжетімсіз — шаблон-сұрақтар (fallback) қайтарылды"
            if source == "fallback"
            else None
        )
        job.status = "done"
        job.result = {
            "quiz_id": job.quiz_id,
            "source": source,
            "warning": warning,
            "questions": [QuestionRead.model_validate(q).model_dump() for q in questions],
        }
        job.error = None
        return job_repo.save(job)
    except Exception as exc:
        db.rollback()
        failed_job = job_repo.get(job_id)
        if failed_job is None:
            return None
        failed_job.status = "failed"
        failed_job.error = str(exc)[:500]
        return job_repo.save(failed_job)


def handle_delivery(
    channel: Any,
    method: Any,
    body: bytes,
    session_factory: Any = SessionLocal,
    redis_client: Any | None = None,
) -> None:
    """Handle one RabbitMQ message and ack strictly AFTER DB state is saved."""
    data = json.loads(body.decode("utf-8"))
    job_id = int(data["job_id"])

    with session_factory() as db:
        process_ai_job(db, job_id, redis_client=redis_client)

    channel.basic_ack(delivery_tag=method.delivery_tag)


def run_worker() -> None:
    logging.basicConfig(level=logging.INFO)
    url = (settings.RABBITMQ_URL or "").strip()
    if not url:
        raise RuntimeError("RABBITMQ_URL орнатылмаған")

    while True:
        try:
            connection = pika.BlockingConnection(pika.URLParameters(url))
            channel = connection.channel()
            channel.queue_declare(queue=AI_JOBS_QUEUE, durable=True)
            channel.basic_qos(prefetch_count=1)

            def _on_message(ch: Any, method: Any, _properties: Any, body: bytes) -> None:
                handle_delivery(ch, method, body)

            channel.basic_consume(
                queue=AI_JOBS_QUEUE,
                on_message_callback=_on_message,
                auto_ack=False,
            )
            logger.info("AI worker listening on queue '%s' (prefetch=1)", AI_JOBS_QUEUE)
            channel.start_consuming()
        except KeyboardInterrupt:
            break
        except Exception as exc:
            logger.warning("Worker connection error: %s — retrying in 3s", exc)
            time.sleep(3)


if __name__ == "__main__":
    run_worker()
