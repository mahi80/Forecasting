import numpy as np
import pandas as pd
from app.enterprise_forecasting import _features,walk_forward_tree_backtest

def sample_frame(n=180):
    idx=pd.date_range("2024-01-01",periods=n,freq="D")
    x=np.sin(np.arange(n)/10)
    y=2*x+np.arange(n)*0.03
    return pd.DataFrame({"y":y,"x":x},index=idx)

def test_target_features_are_strictly_lagged():
    frame=sample_frame()
    base=_features(frame,"y",["x"])
    changed=frame.copy()
    changed.loc[changed.index[100],"y"]+=100000
    altered=_features(changed,"y",["x"])
    # The feature row at t=99 cannot depend on target y at t=100.
    pd.testing.assert_series_equal(base.loc[frame.index[99]].drop("target"),
                                   altered.loc[frame.index[99]].drop("target"))
    assert "y" not in [c for c in base.columns if c!="target"]
    assert base.loc[frame.index[99],"y_lag1"]==frame.loc[frame.index[98],"y"]

def test_rolling_features_do_not_use_current_target():
    frame=sample_frame()
    x=_features(frame,"y",["x"])
    row=frame.index[50]
    assert x.loc[row,"rolling_mean_7"]==frame["y"].shift(1).rolling(7).mean().loc[row]
    assert x.loc[row,"rolling_std_7"]==frame["y"].shift(1).rolling(7).std().loc[row]

def test_walk_forward_reports_multiple_origins_and_metrics():
    result=walk_forward_tree_backtest(sample_frame(),"y",["x"],"histgb",horizon=7,folds=3)
    assert result["folds"]==3
    assert result["observations"]==21
    assert result["rmse"]>=0
    assert 0<=result["interval_coverage"]<=1
