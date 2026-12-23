from datetime import date, timedelta

from app.healthcare_simulator import build_simulator_payload


def test_simulator_forecast_is_reproducible_and_quantiles_are_ordered():
    first = build_simulator_payload()
    second = build_simulator_payload()

    assert first == second
    assert first["data_label"] == "Synthetic demonstration data"
    assert len(first["forecast"]) == 14
    for row in first["forecast"]:
        assert row["p50"] <= row["p80"] <= row["p95"]
        assert row["operating_hours"] in (6.0, 9.0)
        assert row["duration_hours"] > 0


def test_simulator_forecast_dates_are_consecutive():
    payload = build_simulator_payload()
    dates = [date.fromisoformat(row["date"]) for row in payload["forecast"]]
    assert all((right - left).days == 1 for left, right in zip(dates, dates[1:]))
    assert dates[0] > date.fromisoformat(payload["as_of"])
