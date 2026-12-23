from pathlib import Path

import pandas as pd

from demos.healthcare.generate_synthetic_data import generate
from demos.healthcare.run_demo import run


def test_synthetic_generator_is_reproducible_and_schema_complete():
    first = generate(days=240, seed=7)
    second = generate(days=240, seed=7)
    pd.testing.assert_frame_equal(first, second)
    assert len(first) == 240
    assert first["date"].is_monotonic_increasing
    assert (first["attended_visits"] <= first["scheduled_appointments"]).all()
    assert (first["chair_hours_used"] >= 0).all()


def test_demo_writes_metrics_holdout_and_forecast(tmp_path: Path):
    source = tmp_path / "healthcare.csv"
    generate(days=300, seed=11).to_csv(source, index=False)
    output = tmp_path / "out"

    result = run(source, output, horizon=10)

    assert set(result["metrics"]) == {
        "scheduled_appointments", "attended_visits", "chair_hours_used"
    }
    assert (output / "metrics.json").exists()
    assert (output / "holdout_predictions.csv").exists()
    forecast = pd.read_csv(output / "forecast.csv")
    assert len(forecast) == 10
    assert forecast["forecast_method"].eq("weekday_seasonal_naive_reference").all()
