"""Real PostgreSQL checkpoint test; opt in with RUN_POSTGRES_INTEGRATION=1."""
import os, uuid, pytest
pytestmark=pytest.mark.skipif(os.getenv("RUN_POSTGRES_INTEGRATION")!="1",reason="requires live PostgreSQL integration environment")

def test_postgres_saver_persists_and_restores_graph_state(monkeypatch,tmp_path):
    from langgraph.checkpoint.postgres import PostgresSaver
    from langgraph.types import Command
    import app.enterprise_graph as eg
    monkeypatch.setattr(eg,"profile_and_diagnose",lambda *a:({"rows":60,"columns":["y"]},{"y":{"note":"ok"}}))
    url=os.environ["CHECKPOINT_DATABASE_URL"]
    thread="pg-integration-"+uuid.uuid4().hex
    monkeypatch.setattr(eg,"preprocess_dataset",lambda *a:str(tmp_path/"prepared.csv"))
    monkeypatch.setattr(eg,"run_benchmarks",lambda *a,**kw:[{"model":"histgb","forecast":[1.0],"lower":[0.5],"upper":[1.5],"rmse":1.0}])
    with PostgresSaver.from_conn_string(url) as saver:
        saver.setup()
        graph=eg.build_forecast_graph(saver)
        config={"configurable":{"thread_id":thread}}
        graph.invoke({"job_id":thread,"file_path":"/tmp/does-not-exist.csv","timestamp_col":"date","target":"y",
                      "regressors":[],"frequency":"D","horizon":1,"models":["histgb"],"approval_notes":[]},config=config)
        snapshot=graph.get_state(config)
        assert snapshot.values["job_id"]==thread
        assert snapshot.tasks and snapshot.tasks[0].interrupts
    # Re-open a fresh saver/graph to prove the interrupt survives connection/process lifecycle.
    with PostgresSaver.from_conn_string(url) as saver:
        graph=eg.build_forecast_graph(saver)
        config={"configurable":{"thread_id":thread}}
        restored=graph.get_state(config)
        assert restored.tasks and restored.tasks[0].interrupts
        graph.invoke(Command(resume={"approved":True,"notes":"postgres resume test"}),config=config)
        resumed=graph.get_state(config)
        assert resumed.tasks and resumed.tasks[0].interrupts
        assert resumed.tasks[0].interrupts[0].value["stage"]=="training_review"
