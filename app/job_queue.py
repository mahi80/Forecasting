"""Durable Celery queue. Redis is the broker; PostgreSQL remains the LangGraph checkpoint store."""
import os
from celery import Celery

REDIS_URL=os.getenv("REDIS_URL","redis://localhost:6379/0")

def inline_jobs():
    """Run graph stages in the web process for single-service showcase deployments."""
    return os.getenv("INLINE_JOBS","false").lower()=="true"

celery_app=Celery("forecasting",broker=REDIS_URL,backend=REDIS_URL,include=["app.job_tasks"])
celery_app.conf.update(
    task_serializer="json",result_serializer="json",accept_content=["json"],
    task_acks_late=True,task_reject_on_worker_lost=True,worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,task_track_started=True,
    task_routes={"forecast.run_initial":{"queue":"forecasting"},
                 "forecast.resume":{"queue":"forecasting"}},
    result_expires=86400,
)
