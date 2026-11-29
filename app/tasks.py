"""Durable worker entry points. Each invocation rebuilds graph + PostgreSQL saver in worker process."""
from app.queue import celery_app
from app.enterprise_graph import _run_initial, _run_resume
from app.experiment_store import mark_task, is_cancel_requested

@celery_app.task(bind=True,name="app.tasks.run_initial",max_retries=3,default_retry_delay=30)
def run_initial(self,state):
    job=state["job_id"]
    if is_cancel_requested(job):
        mark_task(job,"cancelled",{"message":"Cancelled before execution"}); return
    try:
        mark_task(job,"running",{"celery_task_id":self.request.id,"attempt":self.request.retries+1})
        _run_initial(state)
        if is_cancel_requested(job):
            mark_task(job,"cancelled",{"message":"Cancellation requested"}); return
    except Exception as exc:
        mark_task(job,"retrying",{"error":str(exc),"attempt":self.request.retries+1})
        raise self.retry(exc=exc)
    # _sync_status writes the authoritative LangGraph stage (including approval interrupts).

@celery_app.task(bind=True,name="app.tasks.run_resume",max_retries=3,default_retry_delay=15)
def run_resume(self,job_id,answer):
    if is_cancel_requested(job_id):
        mark_task(job_id,"cancelled",{"message":"Cancelled before resume"}); return
    try:
        _run_resume(job_id,answer)
    except Exception as exc:
        mark_task(job_id,"retrying",{"error":str(exc),"attempt":self.request.retries+1})
        raise self.retry(exc=exc)
