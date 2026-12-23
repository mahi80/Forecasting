from pathlib import Path
import os, uuid, importlib.util
import numpy as np
from urllib.parse import quote
from fastapi import FastAPI, Request, UploadFile, File, Form, HTTPException, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import pandas as pd
from .enterprise_graph import start_workflow, resume_workflow, workflow_snapshot
from .experiment_store import list_experiments, get_experiment
from .visualization import forecast_chart, explainability_chart, forecast_csv
from .future_covariates import validate_future_covariates
from .security import (SESSION_COOKIE,create_session_token,require_roles,session_user,
                       simple_auth_enabled,verify_simple_credentials)
from .monitoring import metrics_response
from .enterprise_graph import cancel_workflow
from functools import lru_cache
import tempfile
from demos.healthcare.generate_synthetic_data import generate as generate_healthcare_data
from demos.healthcare.run_demo import run as run_healthcare_demo
from demos.healthcare.connectors import get_connector_catalog
from .healthcare_simulator import router as healthcare_simulator_router
from .healthcare_flow_simulation import router as healthcare_flow_simulation_router
from .healthcare_decision_intelligence import build_decision_intelligence

BASE=Path(__file__).resolve().parent.parent
UPLOAD=BASE/"data"/"uploads"; UPLOAD.mkdir(parents=True,exist_ok=True)
templates=Jinja2Templates(directory=str(BASE/"app"/"templates"))
app=FastAPI(title="Multivariate Forecasting Workbench",version="2.0.0")
app.mount("/static",StaticFiles(directory=str(BASE/"app"/"static")),name="static")
app.include_router(healthcare_simulator_router)
app.include_router(healthcare_flow_simulation_router)
MEDIA=BASE/"docs"/"assets"
if MEDIA.is_dir():
    app.mount("/media",StaticFiles(directory=str(MEDIA)),name="media")

MODEL_DEPS={"histgb":"sklearn","catboost":"catboost","xgboost":"xgboost","lightgbm":"lightgbm",
            "sarimax":"statsmodels","prophet":"prophet","moment":"momentfm","tft":"pytorch_forecasting",
            "chronos2":"chronos","timesfm3":"timesfm3","moirai2":"uni2ts"}

def _model_available(m):
    if m["id"] in {"mamba","transformer"}:
        return False
    if m["id"]=="tft":
        return all(importlib.util.find_spec(dep) is not None for dep in ("pytorch_forecasting","lightning","torch"))
    dep=MODEL_DEPS.get(m["id"])
    return bool(dep and importlib.util.find_spec(dep) is not None)

MODEL_OPTIONS=[
 {"id":"histgb","label":"Histogram Gradient Boosting","kind":"ML baseline"},
 {"id":"catboost","label":"CatBoost","kind":"Gradient boosting"},
 {"id":"xgboost","label":"XGBoost","kind":"Gradient boosting"},
 {"id":"lightgbm","label":"LightGBM","kind":"Gradient boosting"},
 {"id":"sarimax","label":"SARIMAX","kind":"Statistical multivariate model"},
 {"id":"prophet","label":"Prophet","kind":"Additive forecasting model"},
 {"id":"tft","label":"Temporal Fusion Transformer","kind":"Deep learning · native quantiles"},
 {"id":"moment","label":"MOMENT","kind":"Foundation model · univariate"},
 {"id":"mamba","label":"Mamba (custom checkpoint)","kind":"Foundation model plugin"},
 {"id":"transformer","label":"Transformer (custom checkpoint)","kind":"Foundation model plugin"},
 {"id":"chronos2","label":"Amazon Chronos-2","kind":"Foundation model · multivariate covariates"},
 {"id":"timesfm3","label":"Google TimesFM 3","kind":"Foundation model · native multivariate"},
 {"id":"moirai2","label":"Salesforce Moirai 2.0","kind":"Foundation model · univariate"},
]
for _option in MODEL_OPTIONS:
    _option["available"]=_model_available(_option)
AVAILABLE_MODELS=[m for m in MODEL_OPTIONS if m["available"]]

DEFAULT_LANDING_VIDEO="https://d2ol7oe51mr4n9.cloudfront.net/user_3LE3jxWnEFeOP4lXHceMtXtCgn7/03cf3d32-1309-4780-9e82-116f9bbc5eea.mp4"

PUBLIC_PATHS={"/login","/logout","/health","/favicon.ico"}

def _safe_next(target):
    if not target or not target.startswith("/") or target.startswith("//"):
        return "/"
    if target.startswith(("/login","/logout")):
        return "/"
    return target

@app.middleware("http")
async def simple_auth_gate(request:Request,call_next):
    if not simple_auth_enabled():
        return await call_next(request)
    path=request.url.path
    if path in PUBLIC_PATHS or path.startswith(("/static/","/media/")):
        return await call_next(request)
    if session_user(request) is None:
        target=path+("?"+request.url.query if request.url.query else "")
        return RedirectResponse(f"/login?next={quote(target,safe='/')}",status_code=303)
    return await call_next(request)

@app.get("/login",response_class=HTMLResponse)
def login_page(request:Request,next:str="/"):
    if session_user(request) is not None:
        return RedirectResponse(_safe_next(next),status_code=303)
    return templates.TemplateResponse(request,"login.html",{"next":_safe_next(next),"error":None,"username":""})

@app.post("/login",response_class=HTMLResponse)
def login_submit(request:Request,username:str=Form(""),password:str=Form(""),next:str=Form("/")):
    if verify_simple_credentials(username,password):
        response=RedirectResponse(_safe_next(next),status_code=303)
        response.set_cookie(SESSION_COOKIE,create_session_token(username),max_age=7*86400,
                            httponly=True,samesite="lax",secure=request.url.scheme=="https")
        return response
    return templates.TemplateResponse(request,"login.html",
        {"next":_safe_next(next),"error":"Invalid username or password.","username":username},status_code=401)

@app.get("/logout")
def logout():
    response=RedirectResponse("/login",status_code=303)
    response.delete_cookie(SESSION_COOKIE)
    return response

def _landing_video_url():
    configured=os.getenv("LANDING_VIDEO")
    if configured: return configured
    if MEDIA.is_dir():
        videos=[p for pattern in ("*.mp4","*.webm","*.mov") for p in MEDIA.glob(pattern) if p.is_file()]
        if videos:
            landing=[p for p in videos if "landing" in p.name.lower()]
            chosen=max(landing or videos,key=lambda p:p.stat().st_mtime)
            return f"/media/{chosen.name}"
    return DEFAULT_LANDING_VIDEO

@app.get("/",response_class=HTMLResponse)
def landing(request:Request):
    return templates.TemplateResponse(request,"landing.html",{"video_url":_landing_video_url(),"simple_auth":simple_auth_enabled()})

@app.get("/workbench",response_class=HTMLResponse)
def home(request:Request,user=Depends(require_roles("viewer","operator","reviewer"))):
    return templates.TemplateResponse(request,"index.html",{"models":MODEL_OPTIONS})

@app.get("/healthcare-demo",response_class=HTMLResponse)
def healthcare_demo_page(request:Request,user=Depends(require_roles("viewer","operator","reviewer"))):
    return templates.TemplateResponse(request,"healthcare_dashboard.html")

@app.get("/healthcare-simulator",response_class=HTMLResponse)
def healthcare_simulator_page(request:Request,user=Depends(require_roles("viewer","operator","reviewer"))):
    return templates.TemplateResponse(request,"healthcare_simulator.html")


@app.get("/api/healthcare-decision-intelligence")
def healthcare_decision_intelligence(
    chairs: int | None = None,
    nurses: int = 8,
    pharmacists: int = 2,
    demand_multiplier: float = 1.0,
    duration_multiplier: float = 1.0,
    extra_operating_hours: float = 0.0,
    replications: int = 10,
    seed: int = 42,
    budget_per_day: float = 1800.0,
    one_time_setup_cost: float = 5000.0,
    chair_hour_cost: float = 42.0,
    nurse_hour_cost: float = 48.0,
    pharmacy_station_hour_cost: float = 36.0,
    overtime_hour_cost: float = 72.0,
    contribution_per_visit: float = 185.0,
    user=Depends(require_roles("viewer","operator","reviewer")),
):
    return build_decision_intelligence(
        chairs=chairs,
        nurses=nurses,
        pharmacists=pharmacists,
        demand_multiplier=demand_multiplier,
        duration_multiplier=duration_multiplier,
        extra_operating_hours=extra_operating_hours,
        replications=replications,
        seed=seed,
        budget_per_day=budget_per_day,
        one_time_setup_cost=one_time_setup_cost,
        cost_overrides={
            "chair_hour": chair_hour_cost,
            "nurse_hour": nurse_hour_cost,
            "pharmacy_station_hour": pharmacy_station_hour_cost,
            "overtime_hour": overtime_hour_cost,
            "contribution_per_completed_visit": contribution_per_visit,
        },
    )


@lru_cache(maxsize=1)
def _healthcare_demo_bundle():
    """Build deterministic synthetic dashboard, raw history and holdout detail once per process."""
    frame=generate_healthcare_data(days=900,seed=42)
    # Keep the demo timeline current-looking without introducing real operational data.
    frame["date"]=pd.date_range(end=pd.Timestamp.now(tz="UTC").normalize()-pd.Timedelta(days=1),
                                periods=len(frame),freq="D").strftime("%Y-%m-%d")
    with tempfile.TemporaryDirectory(prefix="healthcare-demo-") as tmp:
        root=Path(tmp)
        source=root/"synthetic_infusion_operations.csv"
        output=root/"artifacts"
        frame.to_csv(source,index=False)
        metrics=run_healthcare_demo(source,output,horizon=14)
        forecast=pd.read_csv(output/"forecast.csv")
        holdout=pd.read_csv(output/"holdout_predictions.csv")
    raw=frame.copy()
    raw["utilization_percent"]=(raw["chair_hours_used"]/raw["available_chair_hours"].replace(0,float("nan"))*100).fillna(0).round(1)
    raw["cancellation_rate_percent"]=(raw["cancellations"]/raw["scheduled_appointments"].replace(0,float("nan"))*100).fillna(0).round(1)
    raw["risk_level"]=np.select(
        [raw["utilization_percent"]>=100,raw["utilization_percent"]>=90],
        ["capacity_watch","high_utilization"],
        default="within_reference",
    )
    raw_columns=["date","scheduled_appointments","attended_visits","cancellations","cancellation_rate_percent",
                 "avg_duration_hours","oncology_share","staffed_chairs","available_chair_hours",
                 "chair_hours_used","utilization_percent","risk_level"]
    history=raw.tail(42)
    forecast_columns=["date","scheduled_appointments","attended_visits","cancellations","chair_hours_used",
                      "capacity_reference_hours","capacity_gap_hours","utilization_percent","risk_level",
                      "forecast_step","scheduled_appointments_lower_80","scheduled_appointments_upper_80",
                      "attended_visits_lower_80","attended_visits_upper_80","cancellations_lower_80",
                      "cancellations_upper_80","chair_hours_used_lower_80","chair_hours_used_upper_80","forecast_method"]
    payload={
        "data_label":"Synthetic demonstration data",
        "privacy_note":"Generated aggregate operational data only. No patient-level or real clinical records are used.",
        "as_of":str(frame["date"].iloc[-1]),
        "history":history[raw_columns].to_dict(orient="records"),
        "forecast":forecast[forecast_columns].to_dict(orient="records"),
        "metrics":metrics["metrics"],
        "model_comparison":metrics["models"],
        "interval_evaluation":metrics["interval_evaluation"],
        "evaluation":metrics["evaluation"],
        "backtest_protocol":metrics["backtest_protocol"],
        "leakage_controls":metrics["leakage_controls"],
        "forecast_method":metrics["forecast_method_label"],
        "forecast_method_id":metrics["forecast_method"],
        "horizon_days":int(len(forecast)),
        "rows_total":metrics["rows_total"],
        "rows_train":metrics["rows_train"],
        "rows_test":metrics["rows_test"],
        "data_warning":metrics["warning"],
    }
    return {
        "payload":payload,
        "raw_history":raw[raw_columns].to_dict(orient="records"),
        "holdout_predictions":holdout.to_dict(orient="records"),
    }


def _healthcare_demo_payload():
    return _healthcare_demo_bundle()["payload"]


@app.get("/api/healthcare-demo")
def healthcare_demo_data(user=Depends(require_roles("viewer","operator","reviewer"))):
    return _healthcare_demo_payload()


@app.get("/api/healthcare-demo/raw")
def healthcare_demo_raw(user=Depends(require_roles("viewer","operator","reviewer"))):
    bundle=_healthcare_demo_bundle()
    payload=bundle["payload"]
    return {
        "data_label":payload["data_label"],
        "privacy_note":payload["privacy_note"],
        "as_of":payload["as_of"],
        "forecast_method":payload["forecast_method"],
        "data_warning":payload["data_warning"],
        "raw_history":bundle["raw_history"],
        "forecast":payload["forecast"],
        "holdout_predictions":bundle["holdout_predictions"],
        "total_raw_rows":len(bundle["raw_history"]),
        "total_holdout_rows":len(bundle["holdout_predictions"]),
    }


@app.get("/api/healthcare-demo/connectors")
def healthcare_demo_connectors(user=Depends(require_roles("viewer","operator","reviewer"))):
    return get_connector_catalog()


@app.get("/health")
def health():
    return {"status":"ok","checkpoint_backend":"postgresql","workflow":"langgraph"}

@app.post("/upload",response_class=HTMLResponse)
async def upload(request:Request,file:UploadFile=File(...),user=Depends(require_roles("operator"))):
    if not file.filename.lower().endswith(".csv"): raise HTTPException(400,"Please upload a CSV file.")
    content=await file.read()
    if len(content)>100*1024*1024: raise HTTPException(413,"CSV exceeds the 100 MB upload limit.")
    path=UPLOAD/f"{uuid.uuid4().hex}_{Path(file.filename).name}"
    path.write_bytes(content)
    try: cols=list(pd.read_csv(path,nrows=5).columns)
    except Exception as exc:
        path.unlink(missing_ok=True); raise HTTPException(400,f"Invalid CSV: {exc}")
    return templates.TemplateResponse(request,"config.html",{"path":str(path),"columns":cols,"models":AVAILABLE_MODELS})

def _write_sample_dataset(path:Path)->None:
    rng=np.random.default_rng(42)
    end=pd.Timestamp.now(tz="UTC").normalize().tz_localize(None)-pd.Timedelta(days=1)
    dates=pd.date_range(end=end,periods=240,freq="D")
    idx=np.arange(len(dates))
    dow=dates.dayofweek.to_numpy()
    temperature=18+9*np.sin(2*np.pi*idx/365.25)+rng.normal(0,1.4,len(dates))
    promotion=((idx%14==5)|(idx%14==6)).astype(int)
    weekday=np.where(dow<5,1.0,0.82)
    demand=120+0.42*idx+18*weekday+11*promotion+0.35*(temperature-18)+rng.normal(0,3.5,len(dates))
    pd.DataFrame({"date":dates.strftime("%Y-%m-%d"),"demand":np.round(np.maximum(0,demand),2),
                  "temperature":np.round(temperature,2),"promotion":promotion}).to_csv(path,index=False)

def _start_job(p,*,timestamp_col,target,regressors,models,frequency,horizon,future_path=None):
    job=uuid.uuid4().hex
    state={"job_id":job,"file_path":str(p),"timestamp_col":timestamp_col,"target":target,
           "regressors":regressors,"models":models,"frequency":frequency,"horizon":horizon,
           "future_covariates_path":str(future_path) if future_path else None,
           "status":"queued","approval_notes":[]}
    start_workflow(state)
    return job

@app.post("/demo-job")
def demo_job(user=Depends(require_roles("operator"))):
    if not AVAILABLE_MODELS: raise HTTPException(503,"No forecasting models are installed in this deployment.")
    path=UPLOAD/f"{uuid.uuid4().hex}_sample_demand.csv"
    _write_sample_dataset(path)
    model="histgb" if any(m["id"]=="histgb" for m in AVAILABLE_MODELS) else AVAILABLE_MODELS[0]["id"]
    job=_start_job(path,timestamp_col="date",target="demand",regressors=["temperature","promotion"],
                   models=[model],frequency="D",horizon=14)
    return RedirectResponse(f"/jobs/{job}",status_code=303)

@app.post("/jobs")
async def create_job(path:str=Form(...),timestamp_col:str=Form(...),target:str=Form(...),
               regressors:list[str]=Form([]),models:list[str]=Form(["histgb"]),
               frequency:str=Form("D"),horizon:int=Form(7),
               future_covariates:UploadFile|None=File(None),user=Depends(require_roles("operator"))):
    p=Path(path).resolve()
    if UPLOAD.resolve() not in p.parents or not p.exists(): raise HTTPException(400,"Invalid uploaded dataset path.")
    if target in regressors or timestamp_col in regressors: raise HTTPException(400,"Target/timestamp cannot be selected as regressors.")
    allowed={m["id"] for m in AVAILABLE_MODELS}
    if not models: raise HTTPException(400,"Select at least one model.")
    if not set(models).issubset(allowed): raise HTTPException(400,"One or more selected models are not installed in this deployment.")
    historical=pd.read_csv(p,nrows=2)
    missing=[c for c in [timestamp_col,target]+regressors if c not in historical.columns]
    if missing: raise HTTPException(400,f"Selected columns are missing from the uploaded file: {missing}")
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
    job=_start_job(p,timestamp_col=timestamp_col,target=target,regressors=regressors,models=models,
                   frequency=frequency,horizon=horizon,future_path=future_path)
    return RedirectResponse(f"/jobs/{job}",status_code=303)

@app.get("/jobs/{job}",response_class=HTMLResponse)
def job_page(request:Request,job:str,user=Depends(require_roles("viewer","operator","reviewer"))):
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
    if state.get("model_results") and state.get("prepared_path"):
        chart_html=forecast_chart(state["prepared_path"],state["target"],state["model_results"],state.get("approved_model") or state.get("champion"))
        shap_html=explainability_chart(state["model_results"],state.get("approved_model") or state.get("champion"))
    exp=get_experiment(job)
    default_progress=100 if state.get("status") in ("completed","rejected") else 90 if state.get("model_results") else 45 if state.get("prepared_path") else 20 if state.get("profile") else 5
    if exp and exp.get("status") in ("cancelled","cancel_requested","failed"):
        state["status"]=exp["status"]
        if exp.get("status")=="cancelled": pending=None
    if exp and exp.get("payload",{}).get("artifact"):
        state["artifact"]=exp["payload"]["artifact"]
    progress=(exp or {}).get("payload",{}).get("progress",default_progress)
    message=(exp or {}).get("payload",{}).get("message")
    return templates.TemplateResponse(request,"job.html",{"job":job,"state":state,"pending":pending,
        "chart_html":chart_html,"shap_html":shap_html,"next":snap["next"],"progress":progress,"message":message})

@app.post("/jobs/{job}/approve")
def approve(job:str,decision:str=Form(...),notes:str=Form(""),approved_model:str=Form(""),user=Depends(require_roles("reviewer"))):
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

@app.get("/history",response_class=HTMLResponse)
def history(request:Request,user=Depends(require_roles("viewer","operator","reviewer"))):
    return templates.TemplateResponse(request,"history.html",{"experiments":list_experiments(100)})

@app.get("/jobs/{job}/forecast.csv")
def download_forecast(job:str,user=Depends(require_roles("viewer","operator","reviewer"))):
    exp=get_experiment(job)
    if not exp: raise HTTPException(404,"Experiment not found.")
    if exp["status"]!="completed": raise HTTPException(409,"Forecast has not been approved.")
    state=workflow_snapshot(job)["values"]
    df=forecast_csv(state["prepared_path"],state["target"],state["model_results"],state["approved_model"])
    return StreamingResponse(iter([df.to_csv(index=False)]),media_type="text/csv",
                             headers={"Content-Disposition":f'attachment; filename="{job}_forecast.csv"'})


@app.post("/jobs/{job}/cancel")
def cancel_job(job:str,user=Depends(require_roles("operator"))):
    try: cancel_workflow(job)
    except KeyError: raise HTTPException(404,"Job not found.")
    except ValueError as exc: raise HTTPException(409,str(exc))
    return RedirectResponse(f"/jobs/{job}",status_code=303)

@app.get("/metrics")
def metrics(user=Depends(require_roles("monitor","admin"))):
    return metrics_response()
