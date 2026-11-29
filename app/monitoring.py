"""Prometheus metrics and structured operational logging."""
import logging,os
from prometheus_client import Counter,Histogram,generate_latest,CONTENT_TYPE_LATEST
from fastapi import Response
logger=logging.getLogger("forecasting")
if not logger.handlers: logging.basicConfig(level=os.getenv("LOG_LEVEL","INFO"))
JOB_SUBMITTED=Counter("forecast_jobs_submitted_total","Forecast jobs submitted")
JOB_FAILED=Counter("forecast_jobs_failed_total","Forecast jobs failed")
JOB_CANCELLED=Counter("forecast_jobs_cancelled_total","Forecast jobs cancelled")
JOB_DURATION=Histogram("forecast_job_duration_seconds","Forecast job duration")
def metrics_response():
    return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)
