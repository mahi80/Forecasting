"""Train and evaluate a synthetic healthcare capacity forecasting demonstration."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error


TARGETS = ["scheduled_appointments", "attended_visits", "cancellations", "chair_hours_used"]
COVARIATES = [
    "oncology_share",
    "avg_duration_hours",
    "staffed_chairs",
    "available_chair_hours",
    "day_of_week",
    "is_holiday",
]
CALENDAR_COVARIATES = {"day_of_week", "is_holiday"}
FORECAST_METHOD = "recursive_hist_gradient_boosting"
INTERVAL_LEVEL = 80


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
        if covariate not in CALENDAR_COVARIATES:
            for lag in (1, 7, 14):
                data[f"{covariate}_lag_{lag}"] = data[covariate].shift(lag)
    return data.dropna().reset_index(drop=True)


def metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    denominator = float(np.abs(y_true).sum())
    wape = float(np.abs(y_true - y_pred).sum() / denominator * 100) if denominator else 0.0
    return {"MAE": round(mae, 3), "RMSE": round(rmse, 3), "WAPE_percent": round(wape, 2)}


def _new_model() -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(
        max_iter=180,
        learning_rate=0.06,
        max_leaf_nodes=15,
        l2_regularization=1.0,
        random_state=42,
    )


def _feature_columns(featured: pd.DataFrame) -> list[str]:
    non_calendar_covariates = set(COVARIATES) - CALENDAR_COVARIATES
    return [c for c in featured.columns if c not in {"date", *TARGETS, *non_calendar_covariates}]


def _next_day_assumptions(history: pd.DataFrame, next_date: pd.Timestamp) -> dict:
    recent = history.tail(28)
    same_weekday = recent[recent["date"].dt.dayofweek == next_date.dayofweek]
    source = same_weekday if not same_weekday.empty else recent
    staffed_chairs = float(np.rint(source["staffed_chairs"].median()))
    staffed_chairs = max(1.0, staffed_chairs)
    operating_hours = 9.0 if next_date.dayofweek < 5 else 6.0
    is_holiday = int((next_date.month == 1 and next_date.day == 1) or (next_date.month == 12 and next_date.day == 25))
    return {
        "day_of_week": next_date.dayofweek,
        "is_holiday": is_holiday,
        "staffed_chairs": staffed_chairs,
        "available_chair_hours": round(staffed_chairs * operating_hours, 2),
        "oncology_share": round(float(recent["oncology_share"].mean()), 4),
        "avg_duration_hours": round(float(source["avg_duration_hours"].median()), 3),
    }


def run(input_path: Path, output_dir: Path, horizon: int = 14) -> dict:
    frame = pd.read_csv(input_path, parse_dates=["date"]).sort_values("date")
    required = ["date", *TARGETS, *COVARIATES]
    missing = set(required) - set(frame.columns)
    if missing:
        raise ValueError(f"Input is missing required columns: {sorted(missing)}")
    frame = frame[required].reset_index(drop=True)
    featured = add_features(frame)
    split = int(len(featured) * 0.8)
    if split < 50 or len(featured) - split < 20:
        raise ValueError("Not enough rows after feature engineering for a meaningful holdout.")
    train, test = featured.iloc[:split], featured.iloc[split:]
    feature_cols = _feature_columns(featured)

    results: dict[str, dict] = {}
    baseline_results: dict[str, dict] = {}
    predictions: dict[str, np.ndarray] = {}
    quantiles: dict[str, tuple[float, float]] = {}
    coverage: dict[str, float] = {}

    for target in TARGETS:
        model = _new_model()
        model.fit(train[feature_cols], train[target])
        pred = np.maximum(0, model.predict(test[feature_cols]))
        y_true = test[target].to_numpy()
        results[target] = metrics(y_true, pred)
        predictions[target] = pred

        naive_pred = np.maximum(0, test[f"{target}_lag_7"].to_numpy())
        baseline_results[target] = metrics(y_true, naive_pred)

        residuals = y_true - pred
        half = max(1, len(residuals) // 2)
        calibration, evaluation = residuals[:half], residuals[half:]
        low_adjustment = min(0.0, float(np.quantile(calibration, 0.10)))
        high_adjustment = max(0.0, float(np.quantile(calibration, 0.90)))
        quantiles[target] = (low_adjustment, high_adjustment)
        if len(evaluation):
            lower = pred[half:] + low_adjustment
            upper = pred[half:] + high_adjustment
            coverage[target] = round(float(np.mean((y_true[half:] >= lower) & (y_true[half:] <= upper)) * 100), 1)

    # Refit on all available history for the operational forecast horizon.
    models: dict[str, HistGradientBoostingRegressor] = {}
    for target in TARGETS:
        model = _new_model()
        model.fit(featured[feature_cols], featured[target])
        models[target] = model

    history = frame.copy()
    future_rows = []
    for step in range(1, horizon + 1):
        next_date = history["date"].max() + pd.Timedelta(days=1)
        assumptions = _next_day_assumptions(history, next_date)
        row = {
            "date": next_date,
            "scheduled_appointments": 0.0,
            "attended_visits": 0.0,
            "cancellations": 0.0,
            "chair_hours_used": 0.0,
            **assumptions,
        }
        candidate = pd.concat([history, pd.DataFrame([row])], ignore_index=True)
        latest_features = add_features(candidate).iloc[[-1]]
        raw = {target: max(0.0, float(models[target].predict(latest_features[feature_cols])[0])) for target in TARGETS}

        scheduled = raw["scheduled_appointments"]
        cancellations = min(raw["cancellations"], scheduled)
        attended = min(raw["attended_visits"], max(0.0, scheduled - cancellations))
        chair_hours = max(0.0, raw["chair_hours_used"])
        row.update({
            "scheduled_appointments": round(scheduled, 2),
            "attended_visits": round(attended, 2),
            "cancellations": round(cancellations, 2),
            "chair_hours_used": round(chair_hours, 2),
        })

        capacity = float(assumptions["available_chair_hours"])
        utilization = chair_hours / capacity * 100 if capacity > 0 else 0.0
        if utilization >= 100:
            risk_level = "capacity_watch"
        elif utilization >= 90:
            risk_level = "high_utilization"
        else:
            risk_level = "within_reference"

        scale = float(np.sqrt(step))
        row["capacity_reference_hours"] = round(capacity, 2)
        row["capacity_gap_hours"] = round(chair_hours - capacity, 2)
        row["utilization_percent"] = round(utilization, 1)
        row["risk_level"] = risk_level
        row["forecast_step"] = step
        for target, predicted in (
            ("scheduled_appointments", scheduled),
            ("attended_visits", attended),
            ("cancellations", cancellations),
            ("chair_hours_used", chair_hours),
        ):
            low_adjustment, high_adjustment = quantiles[target]
            lower = max(0.0, predicted + low_adjustment * scale)
            upper = max(lower, predicted + high_adjustment * scale)
            if target == "scheduled_appointments":
                lower, upper = max(0.0, lower), max(lower, upper)
            row[f"{target}_lower_{INTERVAL_LEVEL}"] = round(lower, 2)
            row[f"{target}_upper_{INTERVAL_LEVEL}"] = round(upper, 2)
        row["forecast_method"] = FORECAST_METHOD
        future_rows.append(row)
        append = {col: history.iloc[-1][col] for col in history.columns}
        append.update({key: row[key] for key in history.columns if key in row})
        history = pd.concat([history, pd.DataFrame([append])], ignore_index=True)

    output_dir.mkdir(parents=True, exist_ok=True)
    metric_payload = {
        "evaluation": "chronological_holdout_last_20_percent",
        "backtest_protocol": "Single chronological 80/20 holdout; models trained only on earlier rows. Future forecast refits on all history and recurses over the horizon.",
        "data": "synthetic demonstration data",
        "rows_total": int(len(frame)),
        "rows_train": int(len(train)),
        "rows_test": int(len(test)),
        "metrics": results,
        "models": {
            "hist_gradient_boosting": {
                "label": "HistGradientBoosting (multivariate, recursive)",
                "metrics": results,
            },
            "weekday_seasonal_naive": {
                "label": "Weekday seasonal naive (lag-7 baseline)",
                "metrics": baseline_results,
            },
        },
        "interval_evaluation": {
            "level_percent": INTERVAL_LEVEL,
            "method": "Holdout residual 10th/90th quantiles calibrated on the first half of the holdout, evaluated on the second half; future bands widen by sqrt(step).",
            "coverage_percent": coverage,
        },
        "forecast_method": FORECAST_METHOD,
        "forecast_method_label": "Recursive HistGradientBoosting with lagged operational covariates",
        "leakage_controls": [
            "Target lags use only prior days (shift >= 1).",
            "Same-day operational covariates are excluded; only lagged values are model inputs.",
            "Evaluation predictions are made strictly out-of-time on the final 20% of days.",
        ],
        "warning": "Illustrative synthetic-data benchmark only; not evidence of healthcare performance.",
    }
    (output_dir / "metrics.json").write_text(json.dumps(metric_payload, indent=2), encoding="utf-8")
    eval_frame = test[["date", *TARGETS]].copy()
    for target in TARGETS:
        eval_frame[f"{target}_prediction"] = predictions[target]
    eval_frame.to_csv(output_dir / "holdout_predictions.csv", index=False)
    pd.DataFrame(future_rows).to_csv(output_dir / "forecast.csv", index=False)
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
