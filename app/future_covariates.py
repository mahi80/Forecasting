"""Validation and alignment for user-supplied known-future covariates."""
from pathlib import Path
import pandas as pd

def validate_future_covariates(path, timestamp_col, columns, last_timestamp, horizon, frequency):
    if not columns:
        raise ValueError("Select at least one historical regressor before uploading future covariates.")
    future=pd.read_csv(path)
    if timestamp_col not in future.columns:
        raise ValueError(f"Future covariate CSV must contain timestamp column '{timestamp_col}'.")
    missing=[c for c in columns if c not in future.columns]
    if missing: raise ValueError(f"Future covariate CSV is missing columns: {missing}")
    future[timestamp_col]=pd.to_datetime(future[timestamp_col],errors="coerce")
    future=future.dropna(subset=[timestamp_col]).sort_values(timestamp_col).set_index(timestamp_col)
    if future.index.has_duplicates: raise ValueError("Future covariate timestamps must be unique.")
    future=future[columns].apply(pd.to_numeric,errors="coerce")
    if future[columns].isna().any().any(): raise ValueError("Future covariates must be numeric and contain no missing values.")
    last=pd.Timestamp(last_timestamp)
    if frequency and frequency!="infer":
        expected=pd.date_range(start=last,periods=horizon+1,freq=frequency)[1:]
        if len(expected)!=horizon or not future.index.equals(expected):
            raise ValueError(f"Future covariate CSV must contain exactly {horizon} rows at {frequency} frequency, from {expected[0]} through {expected[-1]}.")
    else:
        if len(future)!=horizon or not (future.index>last).all():
            raise ValueError(f"Future covariate CSV must contain exactly {horizon} unique timestamps after {last}.")
    out=Path(path).with_name(Path(path).stem+"_validated.csv")
    future.to_csv(out,index_label=timestamp_col)
    return str(out)
