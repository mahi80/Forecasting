"""Celery task entry points. Retries preserve the LangGraph thread_id/checkpoint."""
from .job_queue import celery_app
from .enterprise_graph import _run_initial,_run_resume

@celery_app.task(name="forecast.run_initial",bind=True,max_retries=3,
                 autoretry_for=(Exception,),retry_backoff=True,retry_jitter=True)
def run_initial(self,state):
    _run_initial(state)

@celery_app.task(name="forecast.resume",bind=True,max_retries=3,
                 autoretry_for=(Exception,),retry_backoff=True,retry_jitter=True)
def resume(self,job_id,answer):
    _run_resume(job_id,answer)
