from app.healthcare_flow_simulation import build_flow_simulation


def test_flow_simulation_is_reproducible_and_returns_patient_flow_metrics():
    first = build_flow_simulation(replications=5, seed=7)
    second = build_flow_simulation(replications=5, seed=7)

    assert first == second
    assert "synthetic arrival waves" in first["model"]\n    assert first["synthetic_profile"]["treatment_mix"]["extended"] > 0\n    assert first["synthetic_profile"]["provenance"].startswith("Designed illustrative assumptions")
    assert len(first["daily"]) == 14
    assert first["assumptions"]["replications"] == 5
    assert first["summary"]["mean_wait_minutes"] >= 0
    assert first["summary"]["p90_wait_minutes"] >= 0
    assert first["summary"]["mean_daily_throughput"] > 0
    assert first["summary"]["mean_daily_cancellations"] >= 0
    assert first["summary"]["mean_daily_no_shows"] >= 0
    assert first["summary"]["mean_time_in_centre_minutes"] >= 0
    assert first["summary"]["mean_wait_ci_low"] <= first["summary"]["mean_wait_ci_high"]
    assert first["daily"][0]["scheduled"] >= first["daily"][0]["arrivals"]
    assert first["daily"][0]["cancellations"] + first["daily"][0]["no_shows"] <= first["daily"][0]["scheduled"]
    assert first["resource_snapshot"]["chairs"]
    assert first["validation_status"].startswith("Synthetic assumptions only")


def test_more_staff_does_not_increase_wait_under_same_seed():
    constrained = build_flow_simulation(chairs=8, nurses=2, pharmacists=1, replications=5, seed=19)
    staffed = build_flow_simulation(chairs=8, nurses=12, pharmacists=4, replications=5, seed=19)

    assert staffed["summary"]["mean_wait_minutes"] <= constrained["summary"]["mean_wait_minutes"]


def test_flow_simulation_clamps_inputs_and_exposes_synthetic_timeline():
    result = build_flow_simulation(chairs=100, nurses=0, pharmacists=99, replications=2, seed=3)

    assert result["assumptions"]["chairs"] == 40
    assert result["assumptions"]["nurses"] == 1
    assert result["assumptions"]["pharmacists"] == 12
    assert result["assumptions"]["replications"] == 5
    assert result["sample_timeline"]
    assert result["sample_timeline"][0]["patient"].startswith("SYN-")
