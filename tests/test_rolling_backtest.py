import numpy as np
import pandas as pd
from app.enterprise_forecasting import rolling_origin_backtest

def test_rolling_origin_backtest_uses_chronological_origins(monkeypatch):
    frame=pd.DataFrame({"y":np.arange(80,dtype=float),"x":np.arange(80,dtype=float)},index=pd.date_range("2025-01-01",periods=80,freq="D"))
    calls=[]
    def fake_adapter(hist,target,xcols,horizon,future_covariates=None):
        calls.append((len(hist),len(future_covariates) if future_covariates is not None else 0))
        pred=np.repeat(hist[target].iloc[-1],horizon)
        return {"forecast":pred.tolist(),"lower":(pred-2).tolist(),"upper":(pred+2).tolist()}
    metrics=rolling_origin_backtest(frame,"y",["x"],"chronos2",5,folds=3,adapter=fake_adapter)
    assert len(calls)==3
    assert [x[0] for x in calls]==sorted([x[0] for x in calls])
    assert metrics["folds"]==3 and metrics["calibrated_interval_coverage"] is not None
