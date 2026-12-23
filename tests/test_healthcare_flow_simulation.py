from fastapi.testclient import TestClient

from app.healthcare_flow_simulation import MODEL_NAME, build_flow_simulation


def _client(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("AUTH_DISABLED", "true")
    from app.main import app
    return TestClient(app)


def test_flow_simulation_is_reproducible_and_returns_patient_flow_metrics():
    first = build_flow_simulation(replications=5, seed=7)
    second = build_flow_simulation(replications=5, seed=7)

    assert first == second
    assert first["model"] == MODEL_NAME
    assert "synthetic arrival waves" in first["model"]
    assert "treatment-complexity mix" in first["model"]
    profile = first["synthetic_profile"]
    assert profile["arrival_pattern"] == "Morning and afternoon peaks plus background arrivals"
    assert profile["treatment_mix"] == {"short": 0.34, "standard": 0.43, "extended": 0.23}
    assert profile["cancellation_rate"] == 0.03
    assert profile["no_show_rate_of_remaining"] == 0.06
    assert profile["provenance"].startswith("Designed illustrative assumptions")
    assert "not estimated" in profile["provenance"]
    assert len(first["daily"]) == 14
    assert first["assumptions"]["replications"] == 5
    summary = first["summary"]
    assert summary["mean_wait_minutes"] >= 0
    assert summary["p90_wait_minutes"] >= 0
    assert summary["mean_daily_throughput"] > 0
    assert summary["mean_daily_cancellations"] >= 0
    assert summary["mean_daily_no_shows"] >= 0
    assert summary["mean_time_in_centre_minutes"] >= 0
    assert summary["assessment_queue_minutes"] >= 0
    assert summary["pharmacy_queue_minutes"] >= 0
    assert summary["chair_queue_minutes"] >= 0
    assert summary["mean_wait_ci_low"] <= summary["mean_wait_ci_high"]
    assert summary["throughput_ci_low"] <= summary["throughput_ci_high"]
    assert summary["mean_chair_utilisation_percent"] >= 0
    assert summary["days_with_overtime"] >= 0
    day = first["daily"][0]
    assert day["scheduled"] >= day["arrivals"]
    assert day["cancellations"] + day["no_shows"] <= day["scheduled"]
    assert day["wait_ci_low"] <= day["wait_ci_high"]
    assert day["chair_utilisation_percent"] >= 0
    assert day["treatment_hours"] >= 0
    assert day["mean_time_in_centre_minutes"] >= 0
    assert day["assessment_queue_minutes"] >= 0
    assert day["pharmacy_queue_minutes"] >= 0
    assert day["chair_queue_minutes"] >= 0
    snapshot = first["resource_snapshot"]
    assert snapshot["chairs"]
    assert snapshot["nurses"]
    assert snapshot["pharmacy_stations"]
    assert snapshot["chairs"][0]["id"] == "CHAIR-01"
    assert snapshot["chairs"][0]["status"] in {"occupied", "available"}
    assert snapshot["nurses"][0]["status"] in {"assigned", "available"}
    assert snapshot["pharmacy_stations"][0]["status"] in {"preparing", "available"}
    timeline = first["sample_timeline"]
    assert timeline
    assert timeline[0]["patient"] == "SYN-001"
    assert timeline[0]["chair"] >= 1
    assert timeline[0]["complexity"] in {"short", "standard", "extended"}
    assert "wait_minutes" in timeline[0]
    assert first["validation_status"].startswith("Synthetic assumptions only")
    assert "not calibrated or validated" in first["validation_status"]


def test_more_staff_does_not_increase_wait_under_same_seed():
    constrained = build_flow_simulation(chairs=8, nurses=2, pharmacists=1, replications=5, seed=19)
    staffed = build_flow_simulation(chairs=8, nurses=12, pharmacists=4, replications=5, seed=19)

    assert staffed["summary"]["mean_wait_minutes"] <= constrained["summary"]["mean_wait_minutes"]


def test_generous_capacity_has_low_overtime_within_booking_window():
    generous = build_flow_simulation(
        chairs=24, nurses=20, pharmacists=8,
        demand_multiplier=0.8, duration_multiplier=1.0,
        extra_operating_hours=4, replications=5, seed=42,
    )

    assert generous["summary"]["mean_wait_minutes"] < 60
    assert generous["summary"]["mean_overtime_hours_per_day"] < 1.0


def test_flow_simulation_clamps_inputs_and_exposes_synthetic_timeline():
    result = build_flow_simulation(chairs=100, nurses=0, pharmacists=99, replications=2, seed=3)

    assert result["assumptions"]["chairs"] == 40
    assert result["assumptions"]["nurses"] == 1
    assert result["assumptions"]["pharmacists"] == 12
    assert result["assumptions"]["replications"] == 5
    assert result["assumptions"]["seed"] == 3
    assert result["sample_timeline"]
    assert result["sample_timeline"][0]["patient"].startswith("SYN-")
    assert result["sample_timeline"][0]["chair"] >= 1
    assert len(result["resource_snapshot"]["chairs"]) == 40


def test_flow_simulation_page_and_api_are_wired(monkeypatch):
    client = _client(monkeypatch)
    page = client.get("/healthcare-simulator")
    assert page.status_code == 200
    assert "PATIENT-FLOW SIMULATION ENGINE" in page.text
    assert "07 / OPERATIONAL RESOURCE TWIN" in page.text
    assert "08 / SIMULATION LABORATORY" in page.text
    assert "09 / TWIN SYNCHRONISATION READINESS" in page.text
    assert "10 / DECISION INTELLIGENCE" in page.text
    assert "11 / RULE-BASED LEVERS" in page.text
    assert "flow-chart" in page.text
    assert "flow-daily-body" in page.text
    assert "flow-timeline-body" in page.text
    assert "flow-run-btn" in page.text
    assert "flow-cancellations" in page.text
    assert "flow-centre-time" in page.text
    assert "replay-journeys" in page.text
    assert "compare-policies" in page.text
    assert "run-copilot" in page.text
    assert 'src="/static/healthcare_flow_simulation.js"' in page.text
    assert 'src="/static/healthcare_operations_twin.js"' in page.text
    assert 'src="/static/healthcare_decision_copilot.js"' in page.text
    assert "Synthetic prototype discrete-event simulation only." in page.text

    response = client.get("/api/healthcare-flow-simulation?chairs=8&nurses=4&pharmacists=2&replications=5&seed=11")
    assert response.status_code == 200
    body = response.json()
    assert body["data_label"] == "Synthetic discrete-event simulation"
    assert body["model"] == MODEL_NAME
    assert body["synthetic_profile"]["cancellation_rate"] == 0.03
    assert body["assumptions"]["chairs"] == 8
    assert body["assumptions"]["nurses"] == 4
    assert body["assumptions"]["replications"] == 5
    assert len(body["daily"]) == 14
    assert body["sample_timeline"][0]["patient"] == "SYN-001"
    assert body["resource_snapshot"]["chairs"]
    assert "mean_daily_cancellations" in body["summary"]
    assert "chair_utilisation_percent" in body["daily"][0]
    assert "not calibrated or validated" in body["validation_status"]
    assert "No patient records" in body["disclaimer"]


def test_flow_simulation_api_exposes_enriched_payload(monkeypatch):
    client = _client(monkeypatch)
    response = client.get(
        "/api/healthcare-flow-simulation?chairs=8&nurses=4&pharmacists=2&replications=5&seed=11"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["model"] == MODEL_NAME
    assert body["synthetic_profile"]["treatment_mix"] == {
        "short": 0.34, "standard": 0.43, "extended": 0.23,
    }
    summary = body["summary"]
    for key in (
        "mean_daily_cancellations", "mean_daily_no_shows", "mean_time_in_centre_minutes",
        "assessment_queue_minutes", "pharmacy_queue_minutes", "chair_queue_minutes",
        "mean_wait_ci_low", "mean_wait_ci_high", "throughput_ci_low", "throughput_ci_high",
        "mean_chair_utilisation_percent", "days_with_overtime",
    ):
        assert key in summary
    day = body["daily"][0]
    for key in (
        "scheduled", "cancellations", "no_shows", "wait_ci_low", "wait_ci_high",
        "mean_time_in_centre_minutes", "assessment_queue_minutes",
        "pharmacy_queue_minutes", "chair_queue_minutes",
        "chair_utilisation_percent", "treatment_hours",
    ):
        assert key in day
    assert body["resource_snapshot"]["chairs"]
    assert body["resource_snapshot"]["nurses"]
    assert body["resource_snapshot"]["pharmacy_stations"]
    assert body["sample_timeline"][0]["complexity"] in {"short", "standard", "extended"}
