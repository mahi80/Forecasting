import pandas as pd
import pytest
from app.future_covariates import validate_future_covariates

def test_validates_exact_future_horizon(tmp_path):
    p=tmp_path/"future.csv"
    pd.DataFrame({"date":pd.date_range("2025-01-11",periods=3,freq="D"),"promo":[0,1,1]}).to_csv(p,index=False)
    out=validate_future_covariates(str(p),"date",["promo"],"2025-01-10",3,"D")
    frame=pd.read_csv(out)
    assert len(frame)==3 and frame.promo.tolist()==[0,1,1]

def test_rejects_missing_horizon_rows(tmp_path):
    p=tmp_path/"future.csv"
    pd.DataFrame({"date":pd.date_range("2025-01-11",periods=2,freq="D"),"promo":[0,1]}).to_csv(p,index=False)
    with pytest.raises(ValueError,match="exactly 3 rows"):
        validate_future_covariates(str(p),"date",["promo"],"2025-01-10",3,"D")
