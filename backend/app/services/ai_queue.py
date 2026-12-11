import json

import pika

from app.core.config import settings

AI_JOBS_QUEUE = "ai_jobs"


def publish_ai_job(job_id: int) -> None:
    """Publish ONLY job_id to a durable RabbitMQ queue as a persistent message."""
    url = (settings.RABBITMQ_URL or "").strip()
    if not url:
        raise RuntimeError("RABBITMQ_URL орнатылмаған")

    params = pika.URLParameters(url)
    connection = pika.BlockingConnection(params)
    try:
        channel = connection.channel()
        channel.queue_declare(queue=AI_JOBS_QUEUE, durable=True)
        body = json.dumps({"job_id": job_id}).encode("utf-8")
        channel.basic_publish(
            exchange="",
            routing_key=AI_JOBS_QUEUE,
            body=body,
            properties=pika.BasicProperties(
                delivery_mode=pika.DeliveryMode.Persistent,
                content_type="application/json",
            ),
        )
    finally:
        connection.close()
