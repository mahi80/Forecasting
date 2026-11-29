from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
import app.enterprise_graph as eg

def test_graph_pauses_and_resumes_at_human_approval(monkeypatch,tmp_path):
    monkeypatch.setattr(eg,"profile_and_diagnose",lambda *a:({"rows":100,"columns":["y"]},{"y":{"note":"ok"}}))
    monkeypatch.setattr(eg,"preprocess_dataset",lambda *a:str(tmp_path/"prepared.csv"))
    monkeypatch.setattr(eg,"run_benchmarks",lambda *a, **kw:[{"model":"catboost","rmse":1.0,"forecast":[1.1,1.2],"lower":[.9,1.0],"upper":[1.3,1.4]}])
    monkeypatch.setattr(eg,"store_artifact",lambda *a,**kw:{"uri":"test://artifact","sha256":"test","model_version":"test"})
    graph=eg.build_forecast_graph(InMemorySaver())
    config={"configurable":{"thread_id":"test-thread"}}
    state={"job_id":"test-thread","file_path":"fake.csv","timestamp_col":"date","target":"y","regressors":[],
           "frequency":"D","horizon":2,"models":["catboost"],"approval_notes":[]}
    graph.invoke(state,config=config)
    assert graph.get_state(config).tasks[0].interrupts
    graph.invoke(Command(resume={"approved":True,"notes":"data ok"}),config=config)
    assert graph.get_state(config).tasks[0].interrupts
    graph.invoke(Command(resume={"approved":True,"notes":"train ok"}),config=config)
    assert graph.get_state(config).tasks[0].interrupts
    graph.invoke(Command(resume={"approved":True,"approved_model":"catboost"}),config=config)
    assert graph.get_state(config).values["status"]=="completed"
