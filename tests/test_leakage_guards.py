import numpy as np, pandas as pd
from app.enterprise_forecasting import _features

def test_lagged_target_features_never_use_current_or_future_target():
    idx=pd.date_range("2024-01-01",periods=40,freq="D")
    frame=pd.DataFrame({"y":np.arange(40,dtype=float),"x":np.arange(40,dtype=float)},index=idx)
    features=_features(frame,"y",["x"])
    # At t, target-derived predictors must reference t-1 or earlier.
    row=features.loc[idx[20]]
    assert row["y_lag1"]==19
    assert row["y_lag2"]==18
    assert row["rolling_mean_7"]==np.mean(np.arange(13,20))
    # The current target is only the supervised label, never an input column.
    assert "target" in features.columns
    assert "y" not in [c for c in features.columns if c!="target"]

def test_future_covariates_are_not_backfilled_from_future_target():
    idx=pd.date_range("2024-01-01",periods=40,freq="D")
    frame=pd.DataFrame({"y":np.arange(40,dtype=float),"x":np.arange(40,dtype=float)},index=idx)
    features=_features(frame,"y",["x"])
    assert features.loc[idx[20],"x_now"]==20
    assert features.loc[idx[20],"x_lag1"]==19
