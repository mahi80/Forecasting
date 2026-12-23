"""Synthetic-only forecast quantiles and capacity scenario inputs for InfusionIQ."""
from __future__ import annotations

import numpy as np
import pandas as pd
from fastapi import APIRouter

from demos.healthcare.generate_synthetic_data import generate

router = APIRouter()


def build_simulator_payload(horizon: int = 14) -> dict:
    """Build reproducible aggregate forecasts and residual-calibrated quantiles.

    This is a demonstration reference, not a trained facility-specific model.
    Quantile offsets are empirical one-week-ahead residual quantiles from the
    deterministic synthetic history.
    """
    frame = generate(days=900, seed=42)
    today = pd.Timestamp.now(tz="UTC").normalize()
    frame["date"] = pd.date_range(end=today - pd.Timedelta(days=1), periods=len(frame), freq="D")
    frame = frame.sort_values("date").reset_index(drop=True)

    # One-week seasonal reference residuals provide a transparent empirical
    # calibration distribution for the synthetic demonstration.
    residuals = (frame["attended_visits"] - frame["attended_visits"].shift(7)).dropna().tail(180)
    offsets = np.quantile(residuals.to_numpy(dtype=float), [0.50, 0.80, 0.95])
    recent = frame.tail(28)
    default_chairs = int(round(float(recent["staffed_chairs"].median())))
    duration = float(recent["avg_duration_hours"].median())
    forecasts = []
    history = frame.tail(28)
    for step in range(1, horizon + 1):
        target_date = frame["date"].max() + pd.Timedelta(days=step)
        same_weekday = history.loc[history["date"].dt.dayofweek == target_date.dayofweek, "attended_visits"]
        baseline = float(same_weekday.tail(4).mean() if not same_weekday.empty else history["attended_visits"].mean())
        values = np.maximum(0, baseline + offsets)
        p50, p80, p95 = sorted(float(v) for v in values)
        weekday = target_date.dayofweek
        operating_hours = 6.0 if weekday >= 5 else 9.0
        forecasts.append({
            "date": target_date.strftime("%Y-%m-%d"),
            "weekday": target_date.strftime("%a"),
            "baseline": round(baseline, 1),
            "p50": round(p50, 1),
            "p80": round(p80, 1),
            "p95": round(p95, 1),
            "duration_hours": round(duration, 2),
            "operating_hours": operating_hours,
        })
    return {
        "data_label": "Synthetic demonstration data",
        "forecast_method": "Weekday seasonal-naive reference with empirical synthetic residual quantiles",
        "as_of": frame["date"].iloc[-1].strftime("%Y-%m-%d"),
        "default_chairs": default_chairs,
        "default_duration_hours": round(duration, 2),
        "residual_sample_size": int(len(residuals)),
        "forecast": forecasts,
        "disclaimer": "Illustrative aggregate planning estimates only. Not a live facility forecast, clinical prediction, or validated operational recommendation.",
    }


@router.get("/api/healthcare-simulator")
def healthcare_simulator_data():
    return build_simulator_payload()
