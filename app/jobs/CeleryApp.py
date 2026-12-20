import os

from celery import Celery

from app.core.Config import settings


def broker_url() -> str:
    return os.environ.get("REDIS_URL") or settings().redis_url


celery_app = Celery(
    settings().app_slug,
    broker=broker_url(),
    backend=broker_url(),
    include=["app.jobs.WorkflowTask"],
)
celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    result_expires=86400,
    broker_connection_retry_on_startup=True,
)
