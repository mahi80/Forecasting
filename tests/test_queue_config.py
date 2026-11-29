from app.job_queue import celery_app

def test_queue_is_durable_and_acknowledges_after_execution():
    assert celery_app.conf.task_acks_late is True
    assert celery_app.conf.task_reject_on_worker_lost is True
    assert celery_app.conf.worker_prefetch_multiplier==1
    assert celery_app.conf.task_routes['forecast.run_initial']['queue']=='forecasting'
