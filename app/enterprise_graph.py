"""Durable LangGraph workflow with PostgreSQL checkpoints and resumable human approvals."""
from __future__ import annotations
import json, os, uuid
os.environ.setdefault('LANGGRAPH_STRICT_MSGPACK', 'true')
from pathlib import Path
from typing import Any, TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langgraph.checkpoint.postgres import PostgresSaver
from .enterprise_forecasting import profile_and_diagnose, preprocess_dataset, run_benchmarks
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
    prepared_artifact: str
    model_results: list[dict[str, Any]]
    champion: str | None
    approved_model: str | None
    status: str
    error: str | None
    approval_notes: list[dict[str, Any]]

def _review_data(state: ForecastState):
    answer = interrupt({"stage":"data_review","title":"Approve data diagnostics",
                        "profile":state.get("profile"),"diagnostics":state.get("diagnostics"),
                        "message":"Review timestamp quality, missing values and stationarity tests."})
    notes = list(state.get("approval_notes", []))
    notes.append({"stage":"data_review","approved":bool(answer.get("approved")),"notes":answer.get("notes","")})
    return {"status":"running" if answer.get("approved") else "rejected","approval_notes":notes}

def _review_training(state: ForecastState):
    answer = interrupt({"stage":"training_review","title":"Approve preprocessing and model run",
                        "prepared_path":state.get("prepared_path"),"models":state.get("models"),
                        "horizon":state.get("horizon"),
                        "message":"Approve the selected model adapters and compute-intensive training run."})
    notes = list(state.get("approval_notes", []))
    notes.append({"stage":"training_review","approved":bool(answer.get("approved")),"notes":answer.get("notes","")})
    return {"status":"running" if answer.get("approved") else "rejected","approval_notes":notes}

def _review_champion(state: ForecastState):
    answer = interrupt({"stage":"champion_review","title":"Approve forecast publication",
                        "leaderboard":state.get("model_results"),"recommended":state.get("champion"),
                        "message":"Review metrics, intervals and explanations before publishing the selected forecast."})
    notes = list(state.get("approval_notes", []))
    notes.append({"stage":"champion_review","approved":bool(answer.get("approved")),"notes":answer.get("notes","")})
    if not answer.get("approved"):
        return {"status":"rejected","approval_notes":notes}
    selected = answer.get("approved_model") or state.get("champion")
    return {"status":"completed","approved_model":selected,"approval_notes":notes}

def _profile(state: ForecastState):
    from .experiment_store import is_cancel_requested
    from .artifacts import materialize_artifact
    if is_cancel_requested(state["job_id"]): return {"status":"cancelled"}
    source_path=materialize_artifact(state["file_path"])
    profile, diagnostics = profile_and_diagnose(source_path, state["timestamp_col"],
                                                [state["target"]] + state.get("regressors", []))
    return {"profile":profile,"diagnostics":diagnostics,"status":"awaiting_approval"}

def _preprocess(state: ForecastState):
    from .experiment_store import is_cancel_requested
    from .artifacts import materialize_artifact, put_artifact
    if is_cancel_requested(state["job_id"]): return {"status":"cancelled"}
    source_path=materialize_artifact(state["file_path"])
    path = preprocess_dataset(source_path, state["timestamp_col"], state["target"],
                              state.get("regressors", []), state.get("frequency","D"))
    prepared_uri=put_artifact(path,f"experiments/{state['job_id']}/prepared.csv")
    return {"prepared_path":path,"prepared_artifact":prepared_uri,"status":"awaiting_approval"}

def _train(state: ForecastState):
    from .experiment_store import is_cancel_requested
    if is_cancel_requested(state["job_id"]): return {"status":"cancelled"}
    def report(done, total, model_name):
        if is_cancel_requested(state["job_id"]): raise RuntimeError("Forecast job cancellation requested")
        progress = 52 + int(35 * done / max(total, 1))
        upsert_experiment(state["job_id"], state.get("file_path",""), "running",
                          {"target":state.get("target"),"stage":"training","progress":progress,
                           "message":f"Completed {done}/{total} models; last: {model_name}",
                           "models_completed":done,"models_total":total})
    from .artifacts import materialize_artifact
    future_path=materialize_artifact(state["future_covariates_path"]) if state.get("future_covariates_path") else None
    results = run_benchmarks(state["prepared_path"], state["target"], state.get("regressors", []),
                             state.get("models", []), int(state["horizon"]), state.get("frequency","D"),
                             progress_callback=report,
                             future_covariates_path=future_path)
    forecastable = [r for r in results if r.get("forecast")]
    if not forecastable:
        errors = "; ".join([str(r.get("model")) + ": " + str(r.get("error", "no forecast")) for r in results])
        raise RuntimeError("No selected model produced a forecast. Check model extras and worker logs. " + errors)
    valid = [r for r in forecastable if r.get("rmse") is not None]
    champion = min(valid, key=lambda r:r["rmse"])["model"] if valid else forecastable[0]["model"]
    return {"model_results":results,"champion":champion,"status":"awaiting_approval"}

def _persist(state: ForecastState):
    import os, json, hashlib, importlib.metadata, importlib.util
    from .artifacts import put_artifact
    from .model_registry import model_version
    prepared_bytes=Path(state["prepared_path"]).read_bytes()
    data_fingerprint=hashlib.sha256(prepared_bytes).hexdigest()
    results=state.get("model_results",[])
    for result in results:
        result["registry"]=model_version(result.get("model","unknown"),
            {"horizon":state.get("horizon"),"frequency":state.get("frequency"),
             "target":state.get("target"),"regressors":state.get("regressors",[]),
             "checkpoint":os.getenv({"chronos2":"CHRONOS2_CHECKPOINT","timesfm3":"TIMESFM3_CHECKPOINT","moirai2":"MOIRAI_CHECKPOINT"}.get(result.get("model"),""),""),
             "data_fingerprint":data_fingerprint,
             "package_versions":{pkg:(importlib.metadata.version(pkg) if importlib.util.find_spec(mod) else None)
                                 for pkg,mod in [("chronos-forecasting","chronos"),("timesfm","timesfm"),("uni2ts","uni2ts")]}},
            os.getenv("GIT_COMMIT_SHA"))
    artifact_path=Path("data/experiments")/f"{state['job_id']}_results.json"
    artifact_path.parent.mkdir(parents=True,exist_ok=True)
    artifact_path.write_text(json.dumps(results,default=str))
    artifact_uri=put_artifact(str(artifact_path),f"experiments/{state['job_id']}/model-results.json")
    source_uri=state["file_path"] if state["file_path"].startswith("s3://") else put_artifact(state["file_path"],f"experiments/{state['job_id']}/source.csv")
    prepared_uri=state.get("prepared_artifact") or put_artifact(state["prepared_path"],f"experiments/{state['job_id']}/prepared.csv")
    future_uri=(state["future_covariates_path"] if state.get("future_covariates_path") and state["future_covariates_path"].startswith("s3://") else (put_artifact(state["future_covariates_path"],f"experiments/{state['job_id']}/future-covariates.csv") if state.get("future_covariates_path") else None))
    payload = {k:state.get(k) for k in ["profile","diagnostics","model_results","champion","approved_model","approval_notes","horizon","target","future_covariates_path"]}
    payload["model_results_artifact"]=artifact_uri
    payload["source_artifact"]=source_uri
    payload["prepared_artifact"]=prepared_uri
    payload["future_covariates_artifact"]=future_uri
    payload["model_registry"]=[r.get("registry") for r in results]
    payload["data_fingerprint"]=data_fingerprint
    upsert_experiment(state["job_id"], state.get("file_path",""), "completed", payload)
    return {"status":"completed","model_results_artifact":artifact_uri}

def _rejected(state: ForecastState):
    upsert_experiment(state["job_id"], state.get("file_path",""), "rejected",
                      {"approval_notes":state.get("approval_notes",[]),"profile":state.get("profile")})
    return {"status":"rejected"}

def _route(state: ForecastState):
    from .experiment_store import is_cancel_requested
    if state.get("status")=="cancelled" or is_cancel_requested(state.get("job_id","")): return "cancel"
    return "continue" if state.get("status") != "rejected" else "stop"

def _mark_cancelled(state: ForecastState):
    upsert_experiment(state["job_id"],state.get("file_path",""),"cancelled",
                      {"message":"Job cancelled at a safe workflow boundary","approval_notes":state.get("approval_notes",[])})
    return {"status":"cancelled"}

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
    g.add_node("cancelled",_mark_cancelled)
    g.add_edge(START,"profile")
    g.add_conditional_edges("profile",_route,{"continue":"review_data","stop":"rejected","cancel":"cancelled"})
    g.add_conditional_edges("review_data",_route,{"continue":"preprocess","stop":"rejected","cancel":"cancelled"})
    g.add_conditional_edges("preprocess",_route,{"continue":"review_training","stop":"rejected","cancel":"cancelled"})
    g.add_conditional_edges("review_training",_route,{"continue":"train","stop":"rejected","cancel":"cancelled"})
    g.add_conditional_edges("train",_route,{"continue":"review_champion","stop":"rejected","cancel":"cancelled"})
    g.add_conditional_edges("review_champion",_route,{"continue":"persist","stop":"rejected","cancel":"cancelled"})
    g.add_edge("persist",END); g.add_edge("rejected",END); g.add_edge("cancelled",END)
    return g.compile(checkpointer=checkpointer)

def _db_url():
    url=os.getenv("CHECKPOINT_DATABASE_URL")
    if not url: raise RuntimeError("CHECKPOINT_DATABASE_URL is required. Configure PostgreSQL; no in-memory fallback is used.")
    return url

def _run_initial(state: ForecastState):
    job=state["job_id"]; config={"configurable":{"thread_id":job}}
    try:
        with PostgresSaver.from_conn_string(_db_url()) as saver:
            saver.setup()
            graph=build_forecast_graph(saver)
            graph.invoke(state,config=config)
        _sync_status(job)
    except Exception as exc:
        upsert_experiment(job,state.get("file_path",""),"failed",{"error":f"{type(exc).__name__}: {exc}"})
        raise

def _run_resume(job_id: str, answer: dict):
    config={"configurable":{"thread_id":job_id}}
    try:
        with PostgresSaver.from_conn_string(_db_url()) as saver:
            graph=build_forecast_graph(saver)
            graph.invoke(Command(resume=answer),config=config)
        _sync_status(job_id)
    except Exception as exc:
        upsert_experiment(job_id,"","failed",{"error":f"{type(exc).__name__}: {exc}"})
        raise

def _sync_status(job_id):
    config={"configurable":{"thread_id":job_id}}
    with PostgresSaver.from_conn_string(_db_url()) as saver:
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
    from .queue import celery_app
    result=celery_app.send_task('app.tasks.run_initial',args=[state],task_id=job)
    upsert_experiment(job,state['file_path'],'queued',{'target':state['target'],'models':state['models'],'celery_task_id':result.id})
    return job

def resume_workflow(job_id: str, approved: bool, notes: str="", approved_model: str|None=None):
    answer={"approved":approved,"notes":notes,"approved_model":approved_model}
    from .queue import celery_app
    celery_app.send_task('app.tasks.run_resume',args=[job_id,answer],task_id=f'{job_id}-resume-{uuid.uuid4().hex[:8]}')

def workflow_snapshot(job_id: str):
    config={"configurable":{"thread_id":job_id}}
    with PostgresSaver.from_conn_string(_db_url()) as saver:
        graph=build_forecast_graph(saver)
        snap=graph.get_state(config)
        values=snap.values or {}
        pending=None
        for task in (snap.tasks or []):
            if task.interrupts:
                pending=task.interrupts[0].value
                break
        return {"values":values,"interrupt":pending,"next":list(snap.next)}
