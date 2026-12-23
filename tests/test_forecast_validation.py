import numpy as np
import pandas as pd
import pytest

from app.enterprise_forecasting import (
    _tree_forecast,
    apply_rolling_origin_scores,
    rolling_origin_backtest,
    rolling_origin_tree_backtest,
    walk_forward_tree_backtest,
)


def sample_frame(n=200, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-01-01", periods=n, freq="D")
    x = np.sin(np.arange(n) / 10) + rng.normal(0, 0.05, n)
    y = 2 * x + np.arange(n) * 0.03 + rng.normal(0, 0.2, n)
    return pd.DataFrame({"y": y, "x": x}, index=idx)


def test_tree_models_report_shared_h_step_rolling_origin_metrics():
    result = _tree_forecast(sample_frame(220), "y", ["x"], "histgb", horizon=7)
    rolling = result["rolling_origin"]
    assert rolling["validation_method"].startswith("expanding-window rolling-origin h-step")
    assert rolling["folds"] == 3 and rolling["observations"] == 21
    # Ranking fields must come from the multi-step protocol, not one-step walk-forward.
    assert result["rmse"] == rolling["rmse"]
    assert result["mae"] == rolling["mae"]
    assert result["walk_forward"]["validation_method"].startswith("expanding-window one-step")


def test_rolling_origin_backtest_does_not_peek_at_future_covariates():
    frame = sample_frame(40)
    frame["x"] = np.arange(40, dtype=float)
    seen = []

    def fake_adapter(history, target, xcols, horizon, future_covariates=None):
        seen.append((len(history), future_covariates[xcols].to_numpy().copy()))
        return {"forecast": np.repeat(history[target].iloc[-1], horizon).tolist()}

    rolling_origin_backtest(frame, "y", ["x"], "dummy", 5, folds=2, adapter=fake_adapter)
    assert len(seen) == 2
    for history_length, future_x in seen:
        origin_value = frame["x"].iloc[history_length - 1]
        assert np.allclose(future_x, origin_value)
        assert not np.allclose(future_x, frame["x"].iloc[history_length:history_length + 5])


def test_single_origin_backtest_reports_coverage_as_unavailable():
    frame = sample_frame(40)

    def fake_adapter(history, target, xcols, horizon, future_covariates=None):
        return {"forecast": np.repeat(history[target].iloc[-1], horizon).tolist()}

    metrics = rolling_origin_backtest(frame, "y", ["x"], "dummy", 10, folds=3, adapter=fake_adapter)
    assert metrics["folds"] == 1
    assert metrics["calibrated_interval_coverage"] is None


def test_tree_backtests_carry_covariates_forward():
    frame = sample_frame(50)
    altered = frame.copy()
    altered.iloc[35:, altered.columns.get_loc("x")] += 5000

    base_ro = rolling_origin_tree_backtest(frame, "y", ["x"], "histgb", 15, folds=1)
    altered_ro = rolling_origin_tree_backtest(altered, "y", ["x"], "histgb", 15, folds=1)
    assert altered_ro["rmse"] == pytest.approx(base_ro["rmse"])

    base_wf = walk_forward_tree_backtest(frame, "y", ["x"], "histgb", 15, folds=1)
    altered_wf = walk_forward_tree_backtest(altered, "y", ["x"], "histgb", 15, folds=1)
    assert altered_wf["rmse"] == pytest.approx(base_wf["rmse"])


def test_calibrated_coverage_is_scored_out_of_sample():
    idx = pd.date_range("2024-01-01", periods=40, freq="D")
    frame = pd.DataFrame({"y": np.zeros(40)}, index=idx)

    def shift_one_origin(history, target, xcols, horizon, future_covariates=None):
        pred = np.zeros(horizon) if len(history) == 34 else np.full(horizon, -10.0)
        return {"forecast": pred.tolist()}

    metrics = rolling_origin_backtest(frame, "y", [], "dummy", 2, folds=3, adapter=shift_one_origin)
    # In-sample pooled residuals would cover 100% by construction; leave-one-origin-out is 4/6.
    assert metrics["calibrated_interval_coverage"] == pytest.approx(4 / 6)
    assert metrics["calibrated_interval_coverage"] < 1.0
    assert metrics["coverage_method"] == "leave-one-origin-out residual quantiles"


def test_champion_scoring_uses_rolling_origin_not_one_step_walk_forward():
    results = [
        {"model": "histgb", "forecast": [1.0],
         "walk_forward": {"mae": 0.1, "rmse": 0.2, "mape": 1.0},
         "rolling_origin": {"mae": 2.0, "rmse": 3.0, "mape": 20.0,
                            "validation_method": "expanding-window rolling-origin h-step recursive (covariates carried forward)"}},
        {"model": "sarimax", "forecast": [1.0], "mae": None, "rmse": None, "mape": None,
         "rolling_origin": {"mae": 1.0, "rmse": 1.5, "mape": 10.0,
                            "validation_method": "expanding-window rolling-origin h-step"}},
        {"model": "broken", "mae": None, "rmse": None, "mape": None},
    ]
    apply_rolling_origin_scores(results)
    assert results[0]["rmse"] == 3.0
    assert results[1]["rmse"] == 1.5
    assert results[2]["evaluation_protocol"] == "unavailable"
    assert results[2]["rmse"] is None

    valid = [r for r in results if r.get("forecast") and r.get("rmse") is not None]
    champion = min(valid, key=lambda r: r["rmse"])["model"]
    assert champion == "sarimax"
