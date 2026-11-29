"""Persistent experiment/job store. PostgreSQL is required in production; SQLite is local development only."""
import json,os
from pathlib import Path
from functools import lru_cache
from sqlalchemy import create_engine,text

@lru_cache(maxsize=8)
def _engine_for(url):
    if url.startswith("postgres://"): url=url.replace("postgres://","postgresql+psycopg://",1)
    elif url.startswith("postgresql://"): url=url.replace("postgresql://","postgresql+psycopg://",1)
    if url.startswith("sqlite:///"):
        db_path=Path(url.replace("sqlite:///","",1))
        db_path.parent.mkdir(parents=True,exist_ok=True)
        eng=create_engine(url,connect_args={"check_same_thread":False},pool_pre_ping=True)
    else:
        eng=create_engine(url,pool_pre_ping=True,pool_size=5,max_overflow=10)
    with eng.begin() as c:
        c.execute(text("""CREATE TABLE IF NOT EXISTS forecast_experiments (
            job_id VARCHAR(64) PRIMARY KEY, file_path TEXT, status VARCHAR(32),
            payload TEXT NOT NULL, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )"""))
    return eng

def _engine():
    url=os.getenv("EXPERIMENT_DATABASE_URL","sqlite:///./data/experiments.db")
    if os.getenv("ENVIRONMENT","development")=="production" and not url.startswith(("postgres://","postgresql://","postgresql+psycopg://")):
        raise RuntimeError("EXPERIMENT_DATABASE_URL must point to PostgreSQL in production.")
    return _engine_for(url)

def upsert_experiment(job_id,file_path,status,payload):
    eng=_engine()
    with eng.begin() as c:
        c.execute(text("""INSERT INTO forecast_experiments(job_id,file_path,status,payload)
            VALUES(:id,:p,:s,:v)
            ON CONFLICT(job_id) DO UPDATE SET file_path=excluded.file_path,
            status=excluded.status,payload=excluded.payload,updated_at=CURRENT_TIMESTAMP"""),
            {"id":job_id,"p":file_path,"s":status,"v":json.dumps(payload,default=str)})

def get_experiment(job_id):
    with _engine().connect() as c:
        row=c.execute(text("SELECT * FROM forecast_experiments WHERE job_id=:id"),{"id":job_id}).mappings().first()
        if not row: return None
        out=dict(row); out["payload"]=json.loads(out["payload"]); return out

def list_experiments(limit=50):
    with _engine().connect() as c:
        rows=c.execute(text("SELECT * FROM forecast_experiments ORDER BY updated_at DESC LIMIT :n"),{"n":limit}).mappings()
        out=[]
        for row in rows:
            d=dict(row); d["payload"]=json.loads(d["payload"]); out.append(d)
        return out
