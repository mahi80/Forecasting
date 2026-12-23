from app.healthcare_decision_intelligence import build_decision_intelligence


def test_decision_intelligence_returns_explainable_reproducible_scenario():
    result = build_decision_intelligence(
        chairs=12, nurses=8, pharmacists=2, demand_multiplier=1.2,
        replications=5, seed=101, budget_per_day=300,
    )
    assert result["data_label"] == "Synthetic operational scenario"
    assert result["risk_assessment"]["primary_bottleneck"]
    assert result["optimisation"]["feasible_policy_count"] >= 1
    assert result["optimisation"]["recommended_policy"]["incremental_cost_per_day"] <= 300
    assert result["model_trust"]["reproducible"] is True
    assert result["financial"]["currency"] == "USD"


def test_decision_intelligence_exposes_finance_assumptions():
    result = build_decision_intelligence(
        chairs=12, nurses=8, pharmacists=2, replications=5, seed=102,
        budget_per_day=300,
        cost_overrides={"chair_hour": 100, "contribution_per_completed_visit": 250},
    )
    assert result["financial"]["assumptions"]["chair_hour"] == 100
    assert result["financial"]["assumptions"]["contribution_per_completed_visit"] == 250
