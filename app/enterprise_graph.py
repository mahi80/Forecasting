"""Durable LangGraph workflow with PostgreSQL checkpoints and resumable human approvals."""
from __future__ import annotations
import json, os, uuid
os.environ.setdefault('LANGGRAPH_STRICT_MSGPACK', 'true')
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypedDict
import time
from .job_queue import celery_app, inline_jobs
from .object_store import store_artifact
from .model_registry import model_manifest
from .monitoring import JOB_FAILED,JOB_CANCELLED,JOB_DURATION,logger
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langgraph.checkpoint.postgres import PostgresSaver
from .enterprise_forecasting import profile_and_diagnose, preprocess_dataset, run_benchmarks, apply_rolling_origin_scores
from .experiment_store import upsert_experiment, get_experiment

class ForecastState(TypedDict, total=False):
    job_id: str
    file_path: str
    timestamp_col: str
    target: str
    regressors: list[str]
    future_covariates_path: str | None
    frequency: str
    horizon: int
    models: list[str]
    profile: dict[str, Any]
    diagnostics: dict[str, Any]
    prepared_path: str
    model_results: list[dict[str, Any]]
    champion: str | None
    approved_model: str | None
    status: str
    error: str | None
    approval_notes: list[dict[str, Any]]

def _review_data(state: ForecastState):
    _check_cancelled(state['job_id'])
    answer = interrupt({"stage":"data_review","title":"Approve data diagnostics",
                        "profile":state.get("profile"),"diagnostics":state.get("diagnostics"),
                        "message":"Review timestamp quality, missing values and stationarity tests."})
    notes = list(state.get("approval_notes", []))
    notes.append({"stage":"data_review","approved":bool(answer.get("approved")),"notes":answer.get("notes","")})
    return {"status":"running" if answer.get("approved") else "rejected","approval_notes":notes}

def _review_training(state: ForecastState):
    _check_cancelled(state['job_id'])
    answer = interrupt({"stage":"training_review","title":"Approve preprocessing and model run",
                        "prepared_path":state.get("prepared_path"),"models":state.get("models"),
                        "horizon":state.get("horizon"),
                        "message":"Approve the selected model adapters and compute-intensive training run."})
    notes = list(state.get("approval_notes", []))
    notes.append({"stage":"training_review","approved":bool(answer.get("approved")),"notes":answer.get("notes","")})
    return {"status":"running" if answer.get("approved") else "rejected","approval_notes":notes}

def _review_champion(state: ForecastState):
    _check_cancelled(state['job_id'])
    answer = interrupt({"stage":"champion_review","title":"Approve forecast publication",
                        "leaderboard":state.get("model_results"),"recommended":state.get("champion"),
                        "message":"Review metrics, intervals and explanations before publishing the selected forecast."})
    notes = list(state.get("approval_notes", []))
    notes.append({"stage":"champion_review","approved":bool(answer.get("approved")),"notes":answer.get("notes","")})
    if not answer.get("approved"):
        return {"status":"rejected","approval_notes":notes}
    selected = answer.get("approved_model") or state.get("champion")
    return {"status":"completed","approved_model":selected,"approval_notes":notes}

class JobCancelled(Exception): pass

def _check_cancelled(job_id):
    row=get_experiment(job_id)
    if row and row.get("status") in ("cancel_requested","cancelled"):
        raise JobCancelled(f"Job {job_id} was cancelled.")

def _profile(state: ForecastState):
    _check_cancelled(state["job_id"])
    profile, diagnostics = profile_and_diagnose(state["file_path"], state["timestamp_col"],
                                                [state["target"]] + state.get("regressors", []))
    return {"profile":profile,"diagnostics":diagnostics,"status":"awaiting_approval"}

def _preprocess(state: ForecastState):
    _check_cancelled(state["job_id"])
    path = preprocess_dataset(state["file_path"], state["timestamp_col"], state["target"],
                              state.get("regressors", []), state.get("frequency","D"))
    return {"prepared_path":path,"status":"awaiting_approval"}

def _train(state: ForecastState):
    _check_cancelled(state["job_id"])
    started=time.monotonic()
    def report(done, total, model_name):
        progress = 52 + int(35 * done / max(total, 1))
        upsert_experiment(state["job_id"], state.get("file_path",""), "running",
                          {"target":state.get("target"),"stage":"training","progress":progress,
                           "message":f"Completed {done}/{total} models; last: {model_name}",
                           "models_completed":done,"models_total":total})
    results = run_benchmarks(state["prepared_path"], state["target"], state.get("regressors", []),
                             state.get("models", []), int(state["horizon"]), state.get("frequency","D"),
                             progress_callback=report,
                             future_covariates_path=state.get("future_covariates_path"))
    for result in apply_rolling_origin_scores(results):
        result["provenance"]=model_manifest(result.get("model","unknown"),{"horizon":state["horizon"],"frequency":state.get("frequency")})
    forecastable = [r for r in results if r.get("forecast")]
    if not forecastable:
        errors = "; ".join([str(r.get("model")) + ": " + str(r.get("error", "no forecast")) for r in results])
        raise RuntimeError("No selected model produced a forecast. Check model extras and worker logs. " + errors)
    valid = [r for r in forecastable if r.get("rmse") is not None]
    champion = min(valid, key=lambda r:r["rmse"])["model"] if valid else forecastable[0]["model"]
    JOB_DURATION.observe(time.monotonic()-started)
    return {"model_results":results,"champion":champion,"status":"awaiting_approval"}

def _persist(state: ForecastState):
    _check_cancelled(state["job_id"])
    artifact_dir=Path("data/experiments")/state["job_id"]
    artifact_dir.mkdir(parents=True,exist_ok=True)
    result_file=artifact_dir/"forecast_results.json"
    result_file.write_text(json.dumps({"results":state.get("model_results",[]),"approved_model":state.get("approved_model"),"champion":state.get("champion")},default=str,indent=2))
    artifact_manifest=store_artifact(result_file,state["job_id"],"forecast-results",{"approved_model":state.get("approved_model"),"champion":state.get("champion")})
    prepared_manifest=store_artifact(state["prepared_path"],state["job_id"],"prepared-dataset")
    source_manifest=store_artifact(state["file_path"],state["job_id"],"source-dataset")
    payload = {k:state.get(k) for k in ["profile","diagnostics","model_results","champion","approved_model","approval_notes","horizon","target","future_covariates_path"]}
    payload["artifact"]=artifact_manifest
    payload["prepared_artifact"]=prepared_manifest
    payload["source_artifact"]=source_manifest
    upsert_experiment(state["job_id"], state.get("file_path",""), "completed", payload)
    return {"status":"completed"}

def _rejected(state: ForecastState):
    upsert_experiment(state["job_id"], state.get("file_path",""), "rejected",
                      {"approval_notes":state.get("approval_notes",[]),"profile":state.get("profile")})
    return {"status":"rejected"}

def _route(state: ForecastState):
    return "continue" if state.get("status") != "rejected" else "stop"

def build_forecast_graph(checkpointer):
    g=StateGraph(ForecastState)
    g.add_node("profile",_profile)
    g.add_node("review_data",_review_data)
    g.add_node("preprocess",_preprocess)
    g.add_node("review_training",_review_training)
    g.add_node("train",_train)
    g.add_node("review_champion",_review_champion)
    g.add_node("persist",_persist)
    g.add_node("rejected",_rejected)
    g.add_edge(START,"profile")
    g.add_edge("profile","review_data")
    g.add_conditional_edges("review_data",_route,{"continue":"preprocess","stop":"rejected"})
    g.add_edge("preprocess","review_training")
    g.add_conditional_edges("review_training",_route,{"continue":"train","stop":"rejected"})
    g.add_edge("train","review_champion")
    g.add_conditional_edges("review_champion",_route,{"continue":"persist","stop":"rejected"})
    g.add_edge("persist",END); g.add_edge("rejected",END)
    return g.compile(checkpointer=checkpointer)

def _db_url():
    url=os.getenv("CHECKPOINT_DATABASE_URL")
    if not url: raise RuntimeError("CHECKPOINT_DATABASE_URL is required. Configure PostgreSQL; no in-memory fallback is used.")
    return url

def _sqlite_checkpoint_path():
    explicit=os.getenv("CHECKPOINT_SQLITE_PATH","").strip()
    if explicit: return explicit
    url=os.getenv("CHECKPOINT_DATABASE_URL","").strip()
    if url.startswith("sqlite:///"):
        return url.replace("sqlite:///","",1)
    return None

@contextmanager
def _checkpointer(setup=False):
    sqlite_path=_sqlite_checkpoint_path()
    if sqlite_path:
        # Single-process showcase mode only (e.g. a free web tier without PostgreSQL or a worker).
        if sqlite_path!=":memory:":
            Path(sqlite_path).parent.mkdir(parents=True,exist_ok=True)
        from langgraph.checkpoint.sqlite import SqliteSaver
        with SqliteSaver.from_conn_string(sqlite_path) as saver:
            saver.setup()
            yield saver
        return
    with PostgresSaver.from_conn_string(_db_url()) as saver:
        if setup: saver.setup()
        yield saver

def _run_initial(state: ForecastState):
    job=state["job_id"]; config={"configurable":{"thread_id":job}}
    try:
        with _checkpointer(setup=True) as saver:
            graph=build_forecast_graph(saver)
            graph.invoke(state,config=config)
        _sync_status(job)
    except JobCancelled:
        JOB_CANCELLED.inc()
        upsert_experiment(job,state.get("file_path",""),"cancelled",{"message":"Cancelled by operator."})
    except Exception as exc:
        JOB_FAILED.inc()
        upsert_experiment(job,state.get("file_path",""),"failed",{"error":f"{type(exc).__name__}: {exc}"})
        logger.exception("Forecast job failed: %s",job)
        raise

def _run_resume(job_id: str, answer: dict):
    config={"configurable":{"thread_id":job_id}}
    try:
        with _checkpointer() as saver:
            graph=build_forecast_graph(saver)
            graph.invoke(Command(resume=answer),config=config)
        _sync_status(job_id)
    except JobCancelled:
        JOB_CANCELLED.inc()
        upsert_experiment(job_id,"","cancelled",{"message":"Cancelled by operator."})
    except Exception as exc:
        JOB_FAILED.inc()
        upsert_experiment(job_id,"","failed",{"error":f"{type(exc).__name__}: {exc}"})
        logger.exception("Forecast resume failed: %s",job_id)
        raise

def _sync_status(job_id):
    config={"configurable":{"thread_id":job_id}}
    with _checkpointer() as saver:
        snapshot=build_forecast_graph(saver).get_state(config)
        values=snapshot.values or {}
        pending=None
        if snapshot.tasks:
            for task in snapshot.tasks:
                if task.interrupts:
                    pending=task.interrupts[0].value
                    break
        status=values.get("status","running")
        payload={"status":status,"stage":pending.get("stage") if pending else status,
                 "progress":20 if pending and pending.get("stage")=="data_review" else 45 if pending and pending.get("stage")=="training_review" else 90 if pending else 100 if status in ("completed","rejected") else 10,
                 "message":pending.get("message") if pending else status.title(),
                 "interrupt":pending,"state":values,"target":values.get("target"),"champion":values.get("champion"),"approved_model":values.get("approved_model"),"model_results":values.get("model_results",[])}
        upsert_experiment(job_id, values.get("file_path",""), status, payload)

def start_workflow(state: ForecastState):
    job=state["job_id"]
    upsert_experiment(job,state["file_path"],"queued",{"target":state["target"],"models":state["models"]})
    if inline_jobs():
        try: _run_initial(state)
        except Exception: logger.exception("Inline forecast job failed: %s",job)
        return job
    from .job_tasks import run_initial
    run_initial.apply_async(args=[state],task_id=f"forecast-{job}")
    return job

def resume_workflow(job_id: str, approved: bool, notes: str="", approved_model: str|None=None):
    answer={"approved":approved,"notes":notes,"approved_model":approved_model}
    if inline_jobs():
        try: _run_resume(job_id,answer)
        except Exception: logger.exception("Inline forecast resume failed: %s",job_id)
        return
    from .job_tasks import resume
    resume.apply_async(args=[job_id,answer],task_id=f"resume-{job_id}-{uuid.uuid4().hex[:8]}")

def cancel_workflow(job_id: str):
    row=get_experiment(job_id)
    if not row: raise KeyError(job_id)
    if row.get("status") in ("completed","rejected","cancelled"):
        raise ValueError("A terminal job cannot be cancelled.")
    status="cancelled" if row.get("status") in ("queued","awaiting_approval","rejected","failed") else "cancel_requested"
    upsert_experiment(job_id,row.get("file_path",""),status,{**row.get("payload",{}),"message":"Cancellation requested"})
    if not inline_jobs():
        celery_app.control.revoke(f"forecast-{job_id}",terminate=False)
    return True

def workflow_snapshot(job_id: str):
    config={"configurable":{"thread_id":job_id}}
    with _checkpointer() as saver:
        graph=build_forecast_graph(saver)
        snap=graph.get_state(config)
        values=snap.values or {}
        pending=None
        for task in (snap.tasks or []):
            if task.interrupts:
                pending=task.interrupts[0].value
                break
        return {"values":values,"interrupt":pending,"next":list(snap.next)}
