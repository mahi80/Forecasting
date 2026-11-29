import numpy as np, pandas as pd
from app.enterprise_forecasting import rolling_origin_backtest

def test_rolling_origin_uses_only_prior_history_for_each_fold():
    idx=pd.date_range("2024-01-01",periods=80,freq="D")
    frame=pd.DataFrame({"y":np.arange(80,dtype=float),"x":np.arange(80,dtype=float)},index=idx)
    seen=[]
    def fake_adapter(history,target,xcols,horizon,future_covariates=None):
        seen.append((len(history),future_covariates.copy() if future_covariates is not None else None))
        values=np.repeat(history[target].iloc[-1],horizon)
        return {"forecast":values.tolist(),"lower":(values-1).tolist(),"upper":(values+1).tolist()}
    result=rolling_origin_backtest(frame,"y",["x"],"dummy",5,folds=3,adapter=fake_adapter)
    assert len(seen)==3
    assert all(length<80 for length,_ in seen)
    assert result["observations"]==15
    assert result["mae"]>0
    assert result["residual_q10"]<=result["residual_q90"]
