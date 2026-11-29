"""Experiment history store. Use PostgreSQL URL in production; SQLite is for local development."""
import json, os
from functools import lru_cache
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

@lru_cache(maxsize=1)
def _engine():
    url=os.getenv("EXPERIMENT_DATABASE_URL")
    if not url:
        if os.getenv("ENVIRONMENT","development")=="production":
            raise RuntimeError("EXPERIMENT_DATABASE_URL is required in production; SQLite fallback is disabled")
        url="sqlite:///./data/experiments.db"
    if url.startswith("postgres://"): url=url.replace("postgres://","postgresql+psycopg://",1)
    elif url.startswith("postgresql://"): url=url.replace("postgresql://","postgresql+psycopg://",1)
    eng=create_engine(url,pool_pre_ping=True)
    with eng.begin() as c:
        c.execute(text("""CREATE TABLE IF NOT EXISTS forecast_experiments (
            job_id VARCHAR(64) PRIMARY KEY, file_path TEXT, status VARCHAR(32),
            payload TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )"""))
    return eng

def upsert_experiment(job_id,file_path,status,payload):
    eng=_engine()
    with eng.begin() as conn:
        exists=conn.execute(text("SELECT payload FROM forecast_experiments WHERE job_id=:id"),{"id":job_id}).first()
        if exists:
            merged=json.loads(exists[0]); merged.update(payload or {})
            conn.execute(text("UPDATE forecast_experiments SET file_path=:p,status=:s,payload=:v,updated_at=CURRENT_TIMESTAMP WHERE job_id=:id"),
                         {"id":job_id,"p":file_path,"s":status,"v":json.dumps(merged,default=str)})
        else:
            conn.execute(text("INSERT INTO forecast_experiments(job_id,file_path,status,payload) VALUES(:id,:p,:s,:v)"),
                         {"id":job_id,"p":file_path,"s":status,"v":json.dumps(payload or {},default=str)})

def get_experiment(job_id):
    eng=_engine()
    with eng.connect() as c:
        row=c.execute(text("SELECT * FROM forecast_experiments WHERE job_id=:id"),{"id":job_id}).mappings().first()
        if not row: return None
        out=dict(row); out["payload"]=json.loads(out["payload"]); return out

def list_experiments(limit=50):
    eng=_engine()
    with eng.connect() as c:
        rows=c.execute(text("SELECT * FROM forecast_experiments ORDER BY updated_at DESC LIMIT :n"),{"n":limit}).mappings()
        out=[]
        for row in rows:
            d=dict(row); d["payload"]=json.loads(d["payload"]); out.append(d)
        return out

def mark_task(job_id,status,extra=None):
    row=get_experiment(job_id)
    payload=(row or {}).get("payload",{})
    payload.update(extra or {})
    payload["status"]=status
    upsert_experiment(job_id,(row or {}).get("file_path",""),status,payload)

def is_cancel_requested(job_id):
    row=get_experiment(job_id)
    return bool((row or {}).get("payload",{}).get("cancel_requested"))

def request_cancel(job_id):
    row=get_experiment(job_id)
    if not row: return False
    payload=row.get("payload",{})
    payload["cancel_requested"]=True
    from datetime import datetime,timezone
    payload["cancel_requested_at"]=datetime.now(timezone.utc).isoformat()
    upsert_experiment(job_id,row.get("file_path",""),"cancelling",payload)
    return True
