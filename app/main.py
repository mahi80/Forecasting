from pathlib import Path
import os, uuid
from fastapi import FastAPI, Request, UploadFile, File, Form, HTTPException, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import pandas as pd
from .enterprise_graph import start_workflow, resume_workflow, workflow_snapshot
from .experiment_store import list_experiments, get_experiment
from .visualization import forecast_chart, explainability_chart, forecast_csv
from .future_covariates import validate_future_covariates
from .auth import require_roles
from .experiment_store import request_cancel, mark_task

BASE=Path(__file__).resolve().parent.parent
UPLOAD=BASE/"data"/"uploads"; UPLOAD.mkdir(parents=True,exist_ok=True)
templates=Jinja2Templates(directory=str(BASE/"app"/"templates"))
app=FastAPI(title="Multivariate Forecasting Workbench",version="2.1.0")
from prometheus_fastapi_instrumentator import Instrumentator
Instrumentator().instrument(app).expose(app,endpoint="/metrics",dependencies=[Depends(require_roles("admin"))])
app.mount("/static",StaticFiles(directory=str(BASE/"app"/"static")),name="static")

MODEL_OPTIONS=[
 {"id":"histgb","label":"Histogram Gradient Boosting","kind":"ML baseline"},
 {"id":"catboost","label":"CatBoost","kind":"Gradient boosting"},
 {"id":"xgboost","label":"XGBoost","kind":"Gradient boosting"},
 {"id":"lightgbm","label":"LightGBM","kind":"Gradient boosting"},
 {"id":"chronos2","label":"Amazon Chronos-2","kind":"Foundation model · multivariate covariates"},
 {"id":"timesfm3","label":"Google TimesFM 3","kind":"Foundation model · native multivariate"},
 {"id":"moirai2","label":"Salesforce Moirai 2.0","kind":"Foundation model · univariate"},
]

@app.get("/",response_class=HTMLResponse,dependencies=[Depends(require_roles("forecaster","reviewer","admin"))])
def home(request:Request):
    return templates.TemplateResponse("index.html",{"request":request,"models":MODEL_OPTIONS})

@app.get("/health")
def health():
    return {"status":"ok","checkpoint_backend":"postgresql","workflow":"langgraph"}

@app.post("/upload",response_class=HTMLResponse,dependencies=[Depends(require_roles("forecaster","admin"))])
async def upload(request:Request,file:UploadFile=File(...)):
    if not file.filename.lower().endswith(".csv"): raise HTTPException(400,"Please upload a CSV file.")
    content=await file.read()
    if len(content)>100*1024*1024: raise HTTPException(413,"CSV exceeds the 100 MB upload limit.")
    path=UPLOAD/f"{uuid.uuid4().hex}_{Path(file.filename).name}"
    path.write_bytes(content)
    try: cols=list(pd.read_csv(path,nrows=5).columns)
    except Exception as exc:
        path.unlink(missing_ok=True); raise HTTPException(400,f"Invalid CSV: {exc}")
    return templates.TemplateResponse("config.html",{"request":request,"path":str(path),"columns":cols,"models":MODEL_OPTIONS})

@app.post("/jobs",dependencies=[Depends(require_roles("forecaster","admin"))])
async def create_job(path:str=Form(...),timestamp_col:str=Form(...),target:str=Form(...),
               regressors:list[str]=Form([]),models:list[str]=Form(["histgb"]),
               frequency:str=Form("D"),horizon:int=Form(7),
               future_covariates:UploadFile|None=File(None)):
    p=Path(path).resolve()
    if UPLOAD.resolve() not in p.parents or not p.exists(): raise HTTPException(400,"Invalid uploaded dataset path.")
    if target in regressors or timestamp_col in regressors: raise HTTPException(400,"Target/timestamp cannot be selected as regressors.")
    if not models: raise HTTPException(400,"Select at least one model.")
    horizon=max(1,min(int(horizon),365))
    future_path=None
    if future_covariates and future_covariates.filename:
        if not future_covariates.filename.lower().endswith(".csv"):
            raise HTTPException(400,"Future-known covariates must be uploaded as CSV.")
        raw=await future_covariates.read()
        if len(raw)>25*1024*1024: raise HTTPException(413,"Future covariate CSV exceeds 25 MB.")
        future_path=UPLOAD/f"{uuid.uuid4().hex}_future_{Path(future_covariates.filename).name}"
        future_path.write_bytes(raw)
        try:
            original=pd.read_csv(p)
            if timestamp_col not in original: raise ValueError(f"Historical CSV has no timestamp column '{timestamp_col}'.")
            last=pd.to_datetime(original[timestamp_col],errors="coerce").dropna().max()
            future_path=Path(validate_future_covariates(str(future_path),timestamp_col,regressors,last,horizon,frequency))
        except Exception as exc:
            raise HTTPException(400,f"Invalid future covariate CSV: {exc}")
    job=uuid.uuid4().hex
    from .artifacts import put_artifact
    source_uri=put_artifact(str(p),f"uploads/{job}/source.csv")
    future_uri=put_artifact(str(future_path),f"uploads/{job}/future-covariates.csv") if future_path else None
    state={"job_id":job,"file_path":source_uri,"timestamp_col":timestamp_col,"target":target,
           "regressors":regressors,"models":models,"frequency":frequency,"horizon":horizon,
           "future_covariates_path":future_uri,
           "status":"queued","approval_notes":[]}
    from .experiment_store import upsert_experiment
    upsert_experiment(job,str(p),"queued",{"workflow_state":state,"target":target,"models":models})
    start_workflow(state)
    return RedirectResponse(f"/jobs/{job}",status_code=303)

@app.get("/jobs/{job}",response_class=HTMLResponse,dependencies=[Depends(require_roles("forecaster","reviewer","admin"))])
def job_page(request:Request,job:str):
    try:
        snap=workflow_snapshot(job)
        state=snap["values"]; pending=snap["interrupt"]
        if not state:
            exp=get_experiment(job)
            if not exp: raise HTTPException(404,"Experiment not found.")
            state={"status":exp["status"],**exp["payload"]}
            pending=None
    except Exception as exc:
        # A just-created job may be queued before its first PostgreSQL checkpoint.
        exp=get_experiment(job)
        if not exp: raise HTTPException(404,f"Job/checkpoint not found: {exc}")
        state={"status":exp["status"],**exp["payload"]}
        pending=None
        snap={"next":[]}
    chart_html=None; shap_html=None
    if state.get("model_results") and (state.get("prepared_path") or state.get("prepared_artifact")):
        from .artifacts import materialize_artifact
        prepared_path=materialize_artifact(state.get("prepared_artifact") or state["prepared_path"])
        chart_html=forecast_chart(prepared_path,state["target"],state["model_results"],state.get("approved_model") or state.get("champion"))
        shap_html=explainability_chart(state["model_results"],state.get("approved_model") or state.get("champion"))
    exp=get_experiment(job)
    default_progress=100 if state.get("status") in ("completed","rejected") else 90 if state.get("model_results") else 45 if state.get("prepared_path") else 20 if state.get("profile") else 5
    progress=(exp or {}).get("payload",{}).get("progress",default_progress)
    message=(exp or {}).get("payload",{}).get("message")
    return templates.TemplateResponse("job.html",{"request":request,"job":job,"state":state,"pending":pending,
        "chart_html":chart_html,"shap_html":shap_html,"next":snap["next"],"progress":progress,"message":message})

@app.post("/jobs/{job}/approve",dependencies=[Depends(require_roles("reviewer","admin"))])
def approve(job:str,decision:str=Form(...),notes:str=Form(""),approved_model:str=Form("")):
    if decision not in ("approve","reject"): raise HTTPException(400,"Invalid decision.")
    try:
        snap=workflow_snapshot(job)
        pending=snap["interrupt"]
        if not pending: raise HTTPException(409,"This workflow is not waiting for approval.")
        if pending["stage"]=="champion_review" and decision=="approve" and approved_model:
            valid={r.get("model") for r in snap["values"].get("model_results",[]) if r.get("forecast")}
            if approved_model not in valid: raise HTTPException(400,"Selected model has no forecast output.")
        resume_workflow(job,decision=="approve",notes,approved_model or None)
    except HTTPException: raise
    except Exception as exc: raise HTTPException(500,str(exc))
    return RedirectResponse(f"/jobs/{job}",status_code=303)

@app.get("/history",response_class=HTMLResponse,dependencies=[Depends(require_roles("reviewer","admin"))])
def history(request:Request):
    return templates.TemplateResponse("history.html",{"request":request,"experiments":list_experiments(100)})

@app.get("/jobs/{job}/forecast.csv",dependencies=[Depends(require_roles("forecaster","reviewer","admin"))])
def download_forecast(job:str):
    exp=get_experiment(job)
    if not exp: raise HTTPException(404,"Experiment not found.")
    if exp["status"]!="completed": raise HTTPException(409,"Forecast has not been approved.")
    state=workflow_snapshot(job)["values"]
    from .artifacts import materialize_artifact
    prepared_path=materialize_artifact(state.get("prepared_artifact") or state["prepared_path"])
    df=forecast_csv(prepared_path,state["target"],state["model_results"],state["approved_model"])
    return StreamingResponse(iter([df.to_csv(index=False)]),media_type="text/csv",
                             headers={"Content-Disposition":f'attachment; filename="{job}_forecast.csv"'})

@app.post("/jobs/{job}/cancel",dependencies=[Depends(require_roles("admin"))])
def cancel_job(job:str):
    if not request_cancel(job): raise HTTPException(404,"Job not found")
    return {"job_id":job,"status":"cancelling","message":"Cancellation is cooperative at safe workflow boundaries."}

@app.post("/jobs/{job}/retry",dependencies=[Depends(require_roles("admin"))])
def retry_job(job:str):
    exp=get_experiment(job)
    if not exp: raise HTTPException(404,"Job not found")
    state=exp.get("payload",{}).get("workflow_state")
    if not state: raise HTTPException(409,"Retry requires persisted workflow input.")
    from .queue import celery_app
    task=celery_app.send_task("app.tasks.run_initial",args=[state],task_id=f"{job}-retry-{uuid.uuid4().hex[:8]}")
    mark_task(job,"queued",{"celery_task_id":task.id,"retry_requested":True})
    return {"job_id":job,"status":"queued","task_id":task.id}

