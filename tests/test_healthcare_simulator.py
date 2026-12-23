from datetime import date
import importlib.util

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.healthcare_simulator import (
    ScenarioRequest,
    analyse_capacity,
    build_bottleneck_intelligence,
    build_simulator_payload,
    evaluate_scenario,
    optimise_capacity_plan,
    optimizer_available,
)


def _client(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("AUTH_DISABLED", "true")
    from app.main import app
    return TestClient(app)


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


def test_scenario_calculations_match_chair_hour_model():
    payload = build_simulator_payload()
    config = {"chairs": 12, "extra_hours": 1.0, "demand_uplift_percent": 10.0, "avg_duration_hours": 2.5}
    scenario = evaluate_scenario(payload, config)

    assert scenario["days"] == 14
    assert len(scenario["rows"]) == 14
    for row in scenario["rows"]:
        expected_available = 12 * (row["operating_hours"] + 1.0)
        expected_p80 = row["p80"] * 1.1 * 2.5
        assert row["available_hours"] == pytest.approx(expected_available, abs=0.11)
        assert row["p80_hours"] == pytest.approx(expected_p80, abs=0.11)
        assert row["risk_level"] in {"capacity_watch", "high_utilization", "within_reference"}
        if row["gap_p80_hours"] > 0.05:
            assert row["risk_level"] == "capacity_watch"


def test_bottleneck_rag_flags_binding_constraint_and_headroom():
    payload = build_simulator_payload()
    tight = ScenarioRequest()
    tight_scenario = evaluate_scenario(payload, tight)
    tight_bottleneck = build_bottleneck_intelligence(payload, tight)

    assert tight_scenario["rag_status"] == "capacity_watch"
    assert tight_bottleneck["status"] == "capacity_watch"
    assert tight_bottleneck["primary_bottleneck"]["status"] in {"watch", "attention"}
    assert len(tight_bottleneck["constraints"]) == 5
    assert any(card["status"] == "watch" for card in tight_bottleneck["constraints"])
    assert tight_bottleneck["data_gaps"]
    assert any(lever["gap_reduction_hours"] > 0 or lever["pressure_day_reduction"] > 0 for lever in tight_bottleneck["sensitivity"])

    roomy = ScenarioRequest(chairs=24, extra_hours=4.0, demand_uplift_percent=-20.0, avg_duration_hours=1.5)
    roomy_scenario = evaluate_scenario(payload, roomy)
    roomy_bottleneck = build_bottleneck_intelligence(payload, roomy)

    assert roomy_scenario["rag_status"] == "within_reference"
    assert roomy_bottleneck["status"] == "within_reference"
    assert roomy_bottleneck["primary_bottleneck"]["id"] == "none"


@pytest.mark.skipif(not optimizer_available(), reason="ortools is not installed in this environment")
def test_or_tools_optimizer_covers_p80_and_balances_cost():
    payload = build_simulator_payload()
    config = ScenarioRequest()
    optimization = optimise_capacity_plan(payload, config)

    assert optimization["available"] is True
    assert optimization["solver"] == "Google OR-Tools CP-SAT"
    assert optimization["solver_status"] in {"OPTIMAL", "FEASIBLE"}
    assert optimization["target_quantile"] == "P80"

    plan = optimization["plan"]
    assert plan["recommended_chairs"] >= payload["default_chairs"]
    assert plan["recommended_chairs"] <= 24
    assert 0 <= plan["total_extra_hours"] <= 4.0 * 14
    assert len(plan["daily_plan"]) == 14
    assert len(plan["extra_hours_by_day"]) == plan["days_with_extra_hours"]
    assert all(0 <= row["extra_hours"] <= 4.0 for row in plan["daily_plan"])
    assert plan["p80_coverage_percent"] >= 99.0
    assert plan["residual_gap_p80_hours"] <= 0.1
    assert plan["objective_cost_units"] > 0
    assert optimization["candidates_evaluated"] == 24 - payload["default_chairs"] + 1

    analysis = analyse_capacity(payload, config)
    assert analysis["bottleneck"]["optimizer_plan"]["recommended_chairs"] == plan["recommended_chairs"]


@pytest.mark.skipif(not optimizer_available(), reason="ortools is not installed in this environment")
def test_or_tools_optimizer_does_not_add_capacity_when_demand_is_covered():
    payload = build_simulator_payload()
    optimization = optimise_capacity_plan(
        payload,
        ScenarioRequest(chairs=24, extra_hours=4.0, demand_uplift_percent=-20.0, avg_duration_hours=1.5),
    )

    assert optimization["available"] is True
    assert optimization["plan"]["recommended_chairs"] == payload["default_chairs"]
    assert optimization["plan"]["total_extra_hours"] == 0.0
    assert optimization["plan"]["residual_gap_p80_hours"] == 0.0
    assert optimization["plan"]["objective_cost_units"] == 0.0


def test_simulator_page_and_api_are_wired(monkeypatch):
    client = _client(monkeypatch)
    page = client.get("/healthcare-simulator")
    assert page.status_code == 200
    assert "Capacity simulator" in page.text
    assert "OR-TOOLS CAPACITY OPTIMISATION" in page.text
    assert "BOTTLENECK INTELLIGENCE" in page.text
    assert 'src="/static/healthcare_simulator.js"' in page.text
    assert "SYNTHETIC DATA" in page.text

    data = client.get("/api/healthcare-simulator")
    assert data.status_code == 200
    body = data.json()
    assert body["data_label"] == "Synthetic demonstration data"
    assert len(body["forecast"]) == 14
    assert body["default_chairs"] >= 4
    assert body["planning_assumptions"]["target_quantile"] == "P80"

    optimized = client.post("/api/healthcare-simulator/optimize", json={
        "chairs": 12,
        "extra_hours": 1.0,
        "demand_uplift_percent": 5.0,
        "avg_duration_hours": 2.7,
    })
    assert optimized.status_code == 200
    result = optimized.json()
    assert result["config"]["chairs"] == 12
    assert result["scenario"]["days"] == 14
    assert len(result["bottleneck"]["constraints"]) == 5
    assert "optimization" in result
    if optimizer_available():
        assert result["optimizer_available"] is True
        assert result["optimization"]["available"] is True
    else:
        assert result["optimization"]["available"] is False


def test_simulator_api_rejects_out_of_range_inputs(monkeypatch):
    client = _client(monkeypatch)
    response = client.post("/api/healthcare-simulator/optimize", json={"chairs": 99})
    assert response.status_code == 422


def test_tft_option_is_registered_and_missing_dependency_is_explicit():
    from app import main
    from app import enterprise_forecasting as ef

    option = next(item for item in main.MODEL_OPTIONS if item["id"] == "tft")
    assert "Temporal Fusion Transformer" in option["label"]
    assert main.MODEL_DEPS["tft"] == "pytorch_forecasting"
    if importlib.util.find_spec("pytorch_forecasting") is None:
        assert option["available"] is False
        frame = pd.DataFrame(
            {"y": [float(i) for i in range(60)]},
            index=pd.date_range("2024-01-01", periods=60, freq="D"),
        )
        with pytest.raises(RuntimeError, match="TFT requires the optional pytorch-forecasting"):
            ef._tft(frame, "y", [], 5)
