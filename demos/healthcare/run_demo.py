"""Train and evaluate an illustrative healthcare operations forecasting baseline."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error


TARGETS = ["scheduled_appointments", "attended_visits", "chair_hours_used"]
COVARIATES = ["cancellations", "oncology_share", "avg_duration_hours", "staffed_chairs", "available_chair_hours", "day_of_week", "is_holiday"]


def add_features(frame: pd.DataFrame) -> pd.DataFrame:
    data = frame.copy()
    data["date"] = pd.to_datetime(data["date"])
    data["day_of_week"] = data["date"].dt.dayofweek
    data["month"] = data["date"].dt.month
    data["day_of_year"] = data["date"].dt.dayofyear
    for target in TARGETS:
        for lag in (1, 7, 14, 28):
            data[f"{target}_lag_{lag}"] = data[target].shift(lag)
        data[f"{target}_roll7"] = data[target].shift(1).rolling(7).mean()
        data[f"{target}_roll28"] = data[target].shift(1).rolling(28).mean()
    # Operational measurements are lagged: same-day cancellations, duration
    # and staffing may not be known at forecast issuance time.
    for covariate in COVARIATES:
        if covariate not in {"day_of_week", "is_holiday"}:
            for lag in (1, 7, 14):
                data[f"{covariate}_lag_{lag}"] = data[covariate].shift(lag)
    return data.dropna().reset_index(drop=True)


def metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    denominator = float(np.abs(y_true).sum())
    wape = float(np.abs(y_true - y_pred).sum() / denominator * 100) if denominator else 0.0
    return {"MAE": round(mae, 3), "RMSE": round(rmse, 3), "WAPE_percent": round(wape, 2)}


def run(input_path: Path, output_dir: Path, horizon: int = 14) -> dict:
    frame = pd.read_csv(input_path, parse_dates=["date"]).sort_values("date")
    missing = set(["date", *TARGETS, *COVARIATES]) - set(frame.columns)
    if missing:
        raise ValueError(f"Input is missing required columns: {sorted(missing)}")
    featured = add_features(frame)
    split = int(len(featured) * 0.8)
    if split < 50 or len(featured) - split < 20:
        raise ValueError("Not enough rows after feature engineering for a meaningful holdout.")
    train, test = featured.iloc[:split], featured.iloc[split:]
    results = {}
    predictions = {}
    for target in TARGETS:
        non_calendar_covariates = set(COVARIATES) - {"day_of_week", "is_holiday"}
        feature_cols = [c for c in featured.columns if c not in {"date", *TARGETS, *non_calendar_covariates}]
        model = HistGradientBoostingRegressor(max_iter=180, learning_rate=0.06, max_leaf_nodes=15, l2_regularization=1.0, random_state=42)
        model.fit(train[feature_cols], train[target])
        pred = np.maximum(0, model.predict(test[feature_cols]))
        results[target] = metrics(test[target].to_numpy(), pred)
        predictions[target] = pred.tolist()

    output_dir.mkdir(parents=True, exist_ok=True)
    metric_payload = {
        "evaluation": "chronological_holdout_last_20_percent",
        "data": "synthetic demonstration data",
        "rows_total": int(len(frame)),
        "rows_train": int(len(train)),
        "rows_test": int(len(test)),
        "metrics": results,
        "warning": "Illustrative synthetic-data benchmark only; not evidence of healthcare performance."
    }
    (output_dir / "metrics.json").write_text(json.dumps(metric_payload, indent=2), encoding="utf-8")
    eval_frame = test[["date", *TARGETS]].copy()
    for target in TARGETS:
        eval_frame[f"{target}_prediction"] = predictions[target]
    eval_frame.to_csv(output_dir / "holdout_predictions.csv", index=False)

    # A transparent baseline projection for the next horizon: same weekday's
    # recent observed level, adjusted by the latest 28-day mean.
    future_rows = []
    history = frame.copy()
    for step in range(1, horizon + 1):
        row = {"date": history["date"].max() + pd.Timedelta(days=1)}
        for target in TARGETS:
            recent = history.tail(28)
            same_weekday = recent[recent["date"].dt.dayofweek == row["date"].dayofweek][target]
            row[target] = float(same_weekday.tail(4).mean() if not same_weekday.empty else recent[target].mean())
        row["scheduled_appointments"] = max(0, row["scheduled_appointments"])
        row["attended_visits"] = max(0, min(row["attended_visits"], row["scheduled_appointments"]))
        row["chair_hours_used"] = max(0, row["chair_hours_used"])
        future_rows.append(row)
        # Keep future rows only for the simple recursive seasonal-naive projection.
        append = {col: history.iloc[-1][col] for col in history.columns}
        append.update(row)
        history = pd.concat([history, pd.DataFrame([append])], ignore_index=True)

    future = pd.DataFrame(future_rows)
    future["forecast_method"] = "weekday_seasonal_naive_reference"
    future.to_csv(output_dir / "forecast.csv", index=False)
    return metric_payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output-dir", default="artifacts/healthcare_demo")
    parser.add_argument("--horizon", type=int, default=14)
    args = parser.parse_args()
    if not 1 <= args.horizon <= 60:
        raise ValueError("--horizon must be between 1 and 60")
    payload = run(Path(args.input), Path(args.output_dir), args.horizon)
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
