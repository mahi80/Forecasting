from fastapi.testclient import TestClient

from app.healthcare_decision_intelligence import build_decision_intelligence


def _client(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("AUTH_DISABLED", "true")
    from app.main import app
    return TestClient(app)


def test_decision_intelligence_returns_explainable_reproducible_scenario():
    result = build_decision_intelligence(
        chairs=12, nurses=8, pharmacists=2, demand_multiplier=1.2,
        replications=5, seed=101, budget_per_day=300,
    )
    assert result["data_label"] == "Synthetic operational scenario"
    assert result["synthetic_profile"]["treatment_mix"]["standard"] == 0.43
    assert result["risk_assessment"]["primary_bottleneck"]
    assert result["optimisation"]["feasible_policy_count"] >= 1
    assert result["optimisation"]["recommended_policy"]["incremental_cost_per_day"] <= 300
    assert "simulation" not in result["optimisation"]["recommended_policy"]
    assert result["optimisation"]["ranked_alternatives"]
    assert all(
        "simulation" not in row for row in result["optimisation"]["ranked_alternatives"]
    )
    assert result["optimisation"]["objective"]
    assert result["optimisation"]["solver"]
    assert result["model_trust"]["reproducible"] is True
    assert result["model_trust"]["data_status"] == "SYNTHETIC — NOT FACILITY CALIBRATED"
    assert result["financial"]["currency"] == "USD"
    assert result["baseline"]["mean_wait_minutes"] >= 0
    assert "mean_wait_minutes_delta" in result["impact"]
    assert "throughput_delta_per_day" in result["impact"]
    assert result["bottlenecks"]
    assert result["financial"]["assumptions"]


def test_decision_intelligence_is_reproducible_and_deterministic():
    kwargs = dict(
        chairs=12, nurses=8, pharmacists=2, demand_multiplier=1.1,
        replications=5, seed=102, budget_per_day=600,
    )
    first = build_decision_intelligence(**kwargs)
    second = build_decision_intelligence(**kwargs)
    assert first == second


def test_decision_intelligence_zero_budget_keeps_do_nothing_policy():
    result = build_decision_intelligence(
        chairs=12, nurses=8, pharmacists=2, replications=5, seed=103, budget_per_day=0,
    )
    policy = result["optimisation"]["recommended_policy"]
    assert result["optimisation"]["feasible_policy_count"] == 1
    assert policy["extra_chairs"] == 0
    assert policy["extra_nurses"] == 0
    assert policy["extra_pharmacy_stations"] == 0
    assert policy["incremental_cost_per_day"] == 0
    assert result["financial"]["incremental_operating_cost_per_day"] >= 0


def test_decision_intelligence_exposes_finance_assumptions():
    result = build_decision_intelligence(
        chairs=12, nurses=8, pharmacists=2, replications=5, seed=102,
        budget_per_day=300,
        cost_overrides={"chair_hour": 100, "contribution_per_completed_visit": 250},
    )
    assert result["financial"]["assumptions"]["chair_hour"] == 100
    assert result["financial"]["assumptions"]["contribution_per_completed_visit"] == 250


def test_decision_intelligence_api_route_maps_parameters(monkeypatch):
    client = _client(monkeypatch)
    response = client.get(
        "/api/healthcare-decision-intelligence"
        "?chairs=12&nurses=8&pharmacists=2&demand_multiplier=1.2"
        "&replications=5&seed=101&budget_per_day=300&one_time_setup_cost=5000"
        "&chair_hour_cost=99&nurse_hour_cost=47&pharmacy_station_hour_cost=31"
        "&overtime_hour_cost=71&contribution_per_visit=250"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["data_label"] == "Synthetic operational scenario"
    for key in (
        "synthetic_profile", "baseline", "risk_assessment", "bottlenecks",
        "optimisation", "impact", "financial", "model_trust",
    ):
        assert key in body
    assumptions = body["financial"]["assumptions"]
    assert assumptions["chair_hour"] == 99
    assert assumptions["nurse_hour"] == 47
    assert assumptions["pharmacy_station_hour"] == 31
    assert assumptions["overtime_hour"] == 71
    assert assumptions["contribution_per_completed_visit"] == 250
    assert body["financial"]["one_time_setup_cost"] == 5000
    assert body["optimisation"]["feasible_policy_count"] >= 1
    assert body["optimisation"]["recommended_policy"]["incremental_cost_per_day"] <= 300
    assert "simulation" not in body["optimisation"]["recommended_policy"]
