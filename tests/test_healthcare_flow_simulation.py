from fastapi.testclient import TestClient

from app.healthcare_flow_simulation import build_flow_simulation


def _client(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("AUTH_DISABLED", "true")
    from app.main import app
    return TestClient(app)


def test_flow_simulation_is_reproducible_and_returns_patient_flow_metrics():
    first = build_flow_simulation(replications=5, seed=7)
    second = build_flow_simulation(replications=5, seed=7)

    assert first == second
    assert first["model"] == "Resource-constrained patient-flow DES"
    assert len(first["daily"]) == 14
    assert first["assumptions"]["replications"] == 5
    assert first["summary"]["mean_wait_minutes"] >= 0
    assert first["summary"]["p90_wait_minutes"] >= 0
    assert first["summary"]["mean_daily_throughput"] > 0
    assert first["validation_status"].startswith("Synthetic assumptions only")
    assert all("chair_utilisation_percent" in row for row in first["daily"])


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
    assert result["sample_timeline"][0]["chair"] >= 1


def test_flow_simulation_page_and_api_are_wired(monkeypatch):
    client = _client(monkeypatch)
    page = client.get("/healthcare-simulator")
    assert page.status_code == 200
    assert "PATIENT-FLOW SIMULATION ENGINE" in page.text
    assert "07 / RULE-BASED LEVERS" in page.text
    assert "flow-chart" in page.text
    assert "flow-daily-body" in page.text
    assert "flow-timeline-body" in page.text
    assert "flow-run-btn" in page.text
    assert 'src="/static/healthcare_flow_simulation.js"' in page.text
    assert "Synthetic prototype discrete-event simulation only." in page.text

    response = client.get("/api/healthcare-flow-simulation?chairs=8&nurses=4&pharmacists=2&replications=5&seed=11")
    assert response.status_code == 200
    body = response.json()
    assert body["data_label"] == "Synthetic discrete-event simulation"
    assert body["model"] == "Resource-constrained patient-flow DES"
    assert body["assumptions"]["chairs"] == 8
    assert body["assumptions"]["nurses"] == 4
    assert body["assumptions"]["replications"] == 5
    assert len(body["daily"]) == 14
    assert body["sample_timeline"][0]["patient"] == "SYN-001"
    assert "not calibrated or validated" in body["validation_status"]
    assert "No patient records" in body["disclaimer"]
