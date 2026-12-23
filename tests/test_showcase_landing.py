import io, re
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient


def _client(monkeypatch, tmp_path=None):
    monkeypatch.setenv("ENVIRONMENT","test")
    monkeypatch.setenv("AUTH_DISABLED","true")
    if tmp_path is not None:
        monkeypatch.setenv("INLINE_JOBS","true")
        monkeypatch.setenv("CHECKPOINT_SQLITE_PATH",str(tmp_path/"checkpoints.sqlite"))
        monkeypatch.setenv("EXPERIMENT_DATABASE_URL","sqlite:///"+str(tmp_path/"experiments.db").replace("\\","/"))
        monkeypatch.setenv("ARTIFACT_LOCAL_DIR",str(tmp_path/"artifacts"))
        monkeypatch.setenv("MODEL_VERSION","test")
    from app.main import app
    return TestClient(app)


def test_landing_page_exposes_two_tabs_and_walkthrough_video(monkeypatch):
    client=_client(monkeypatch)
    response=client.get("/")
    assert response.status_code==200
    assert 'id="tab-forecast"' in response.text
    assert 'id="tab-healthcare"' in response.text
    assert 'data-src="/workbench"' in response.text
    assert 'data-src="/healthcare-demo"' in response.text
    assert 'src="https://d2ol7oe51mr4n9.cloudfront.net/' in response.text


def test_landing_video_can_be_overridden_by_env(monkeypatch):
    monkeypatch.setenv("LANDING_VIDEO","https://example.com/custom.mp4")
    client=_client(monkeypatch)
    response=client.get("/")
    assert response.status_code==200
    assert 'src="https://example.com/custom.mp4"' in response.text


def test_demo_tabs_are_reachable(monkeypatch):
    client=_client(monkeypatch)
    assert client.get("/workbench").status_code==200
    assert client.get("/healthcare-demo").status_code==200
    assert client.get("/api/healthcare-demo").status_code==200


def test_inline_showcase_runs_workflow_without_worker_or_postgres(monkeypatch,tmp_path):
    client=_client(monkeypatch,tmp_path)
    dates=pd.date_range("2023-01-01",periods=120,freq="D")
    frame=pd.DataFrame({"date":dates.strftime("%Y-%m-%d"),
                        "y":np.linspace(10,40,120)+np.sin(np.arange(120)/7)*3,
                        "x":np.arange(120)%5})
    upload=client.post("/upload",files={"file":("demo.csv",io.BytesIO(frame.to_csv(index=False).encode()),"text/csv")})
    assert upload.status_code==200
    path=re.search(r'name="path" value="([^"]+)"',upload.text).group(1)
    created=client.post("/jobs",data={"path":path,"timestamp_col":"date","target":"y","regressors":["x"],
                                      "models":["histgb"],"frequency":"D","horizon":"5"},follow_redirects=False)
    assert created.status_code==303
    job_url=created.headers["location"]
    for _ in range(3):
        assert client.get(job_url).status_code==200
        resumed=client.post(job_url+"/approve",data={"decision":"approve","notes":"ok","approved_model":""},follow_redirects=False)
        assert resumed.status_code==303
    page=client.get(job_url)
    assert page.status_code==200 and "completed" in page.text.lower()
    csv=client.get(job_url+"/forecast.csv")
    assert csv.status_code==200 and csv.text.splitlines()[0].startswith("timestamp,target,model,forecast")
