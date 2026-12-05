from celery import Celery
from app.core.config import settings

celery_app = Celery(
    "gateway_workers",
    broker=settings.CELERY_BROKER_URL,
    backend=None,
    include=["app.workers.tasks"]
)

# Core configurations
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    
    # Scaling optimizations
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    worker_concurrency=4,
    
    # Configure Celery Beat Scheduler for ClickHouse Batching
    beat_schedule={
        "flush-logs-to-clickhouse-every-5s": {
            "task": "app.workers.tasks.flush_logs_to_clickhouse",
            "schedule": 5.0, # Run flusher every 5 seconds
        }
    }
)
