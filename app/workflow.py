import threading, uuid, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
from .forecasting import diagnostics, run_models

POOL=ThreadPoolExecutor(max_workers=2)
JOBS={}
LOCK=threading.Lock()

def update(j,**kw):
    with LOCK: JOBS[j].update(kw)

def start(path,ts,target,xcols,models,horizon):
    job=uuid.uuid4().hex[:10]
    JOBS[job]={"status":"running","stage":"profiling","progress":5,"message":"Reading dataset","approvals":[]}
    POOL.submit(work,job,path,ts,target,xcols,models,horizon)
    return job

def work(job,path,ts,target,xcols,models,horizon):
    try:
        df=pd.read_csv(path); df[ts]=pd.to_datetime(df[ts]); df=df.sort_values(ts).drop_duplicates(ts).set_index(ts)
        diag=diagnostics(df,[target]+xcols)
        update(job,status="awaiting_approval",stage="diagnostics",progress=20,message="Review diagnostics and approve preprocessing",diagnostics=diag,columns=list(df.columns))
    except Exception as e: update(job,status="failed",progress=100,error=str(e))

def approve(job,stage):
    j=JOBS[job]
    if stage=="diagnostics":
        update(job,status="running",stage="preprocessing",progress=35,message="Preparing aligned numeric data")
        POOL.submit(preprocess_and_pause,job)
    elif stage=="features":
        update(job,status="running",stage="training",progress=55,message="Training models")
        POOL.submit(train,job)
    elif stage=="champion":
        update(job,status="completed",stage="completed",progress=100,message="Forecast experiment approved")

def preprocess_and_pause(job):
    j=JOBS[job]
    # Dataset/config are attached by API when job starts.
    df=pd.read_csv(j["path"]); df[j["ts"]]=pd.to_datetime(df[j["ts"]]); df=df.sort_values(j["ts"]).set_index(j["ts"])
    cols=[j["target"]]+j["xcols"]
    frame=df[cols].apply(pd.to_numeric,errors="coerce").resample(j["freq"]).mean().interpolate("time").ffill().bfill().dropna()
    update(job,status="awaiting_approval",stage="features",progress=45,message=f"Prepared {len(frame)} observations. Approve model training.",frame=frame)

def train(job):
    j=JOBS[job]; results=run_models(j["frame"],j["target"],j["xcols"],j["models"],j["horizon"])
    update(job,status="awaiting_approval",stage="champion",progress=90,message="Review leaderboard and approve final result",results=results,champion=results[0]["model"] if results and "rmse" in results[0] else None)
