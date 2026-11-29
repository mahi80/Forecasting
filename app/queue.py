"""Celery durable queue. Redis is the broker/result backend; PostgreSQL remains workflow state of record."""
import os
from celery import Celery
BROKER=os.getenv("CELERY_BROKER_URL","redis://redis:6379/0")
BACKEND=os.getenv("CELERY_RESULT_BACKEND","redis://redis:6379/1")
celery_app=Celery("forecasting",broker=BROKER,backend=BACKEND,include=["app.tasks"])
celery_app.conf.update(
    task_track_started=True, task_acks_late=True, task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1, task_time_limit=6*60*60, task_soft_time_limit=5*60*60,
    broker_connection_retry_on_startup=True, result_expires=86400,
    task_routes={"app.tasks.run_initial":{"queue":"forecasting"},
                 "app.tasks.run_resume":{"queue":"forecasting"}},
    task_annotations={"app.tasks.run_initial":{"max_retries":3,"default_retry_delay":30},
                      "app.tasks.run_resume":{"max_retries":3,"default_retry_delay":15}},
)
