import numpy as np, pandas as pd
from app.enterprise_forecasting import _features

def test_lagged_target_features_never_use_current_or_future_target():
    idx=pd.date_range("2024-01-01",periods=40,freq="D")
    frame=pd.DataFrame({"y":np.arange(40,dtype=float),"x":np.arange(40,dtype=float)},index=idx)
    features=_features(frame,"y",["x"])
    row=features.loc[idx[20]]
    assert row["y_lag1"]==19 and row["y_lag2"]==18
    assert row["rolling_mean_7"]==np.mean(np.arange(13,20))
    assert "target" in features.columns
    assert "y" not in [c for c in features.columns if c!="target"]

def test_future_target_changes_do_not_change_past_features():
    idx=pd.date_range("2024-01-01",periods=50,freq="D")
    original=pd.DataFrame({"y":np.arange(50,dtype=float),"x":np.arange(50,dtype=float)},index=idx)
    changed=original.copy(); changed.loc[idx[30]:,"y"] += 100000
    a=_features(original,"y",["x"]).loc[idx[20]]
    b=_features(changed,"y",["x"]).loc[idx[20]]
    pd.testing.assert_series_equal(a,b)

def test_current_target_is_only_label_not_a_predictor():
    idx=pd.date_range("2024-01-01",periods=40,freq="D")
    frame=pd.DataFrame({"y":np.arange(40,dtype=float),"x":np.arange(40,dtype=float)},index=idx)
    features=_features(frame,"y",["x"])
    predictor_cols=[c for c in features.columns if c!="target"]
    assert "y" not in predictor_cols
    assert all(not c.endswith("_lead1") for c in predictor_cols)
