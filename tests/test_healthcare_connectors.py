import json

from fastapi.testclient import TestClient

from demos.healthcare.connectors import (
    CONNECTOR_PRINCIPLES,
    CONNECTORS,
    SAMPLE_FHIR_APPOINTMENT,
    SAMPLE_HL7V2_MESSAGE,
    SOURCE_MATRIX,
    get_connector_catalog,
    map_fhir_appointment,
    parse_hl7v2_message,
)


def test_fhir_reference_mapper_produces_canonical_increment_without_patient_reference():
    mapped = map_fhir_appointment(SAMPLE_FHIR_APPOINTMENT)
    assert mapped["date"] == "2026-12-24"
    assert mapped["scheduled_appointments"] == 1
    assert mapped["attended_visits"] == 1
    assert mapped["cancellations"] == 0
    assert mapped["avg_duration_hours"] == 2.75
    assert mapped["oncology_share"] == 1
    assert mapped["pseudonymous_reference_seen"] is True
    assert "Patient/pseudonym-001" not in json.dumps(mapped)


def test_fhir_reference_mapper_handles_cancelled_and_invalid_resources():
    cancelled = map_fhir_appointment({**SAMPLE_FHIR_APPOINTMENT, "status": "cancelled"})
    assert cancelled["scheduled_appointments"] == 1
    assert cancelled["attended_visits"] == 0
    assert cancelled["cancellations"] == 1

    errored = map_fhir_appointment({**SAMPLE_FHIR_APPOINTMENT, "status": "entered-in-error"})
    assert errored["scheduled_appointments"] == 0
    assert errored["attended_visits"] == 0
    assert errored["cancellations"] == 0

    try:
        map_fhir_appointment({"resourceType": "Patient"})
    except ValueError as exc:
        assert "Appointment" in str(exc)
    else:
        raise AssertionError("Expected a non-Appointment resource to be rejected")


def test_hl7v2_reference_parser_maps_siu_scheduling_message_ignoring_pid():
    mapped = parse_hl7v2_message(SAMPLE_HL7V2_MESSAGE)
    assert mapped["date"] == "2026-12-24"
    assert mapped["message_type"] == "SIU"
    assert mapped["scheduled_appointments"] == 1
    assert mapped["attended_visits"] == 1
    assert mapped["cancellations"] == 0
    assert mapped["avg_duration_hours"] == 2.75
    assert mapped["oncology_share"] == 1
    assert mapped["source_status"] == "complete"
    assert "PSEUDO-001" not in json.dumps(mapped)


def test_connector_catalog_covers_protocols_priorities_and_read_only_principles():
    catalog = get_connector_catalog()
    ids = {connector["id"] for connector in CONNECTORS}
    assert ids == {"fhir_r4", "hl7_v2", "smart_oauth", "vendor_api", "sftp_csv", "read_only_db"}
    assert len(catalog["connectors"]) == 6
    assert [row["priority"] for row in SOURCE_MATRIX] == [1, 2, 3, 4, 5]
    assert [row["system"] for row in SOURCE_MATRIX] == [
        "EHR / Scheduling",
        "ADT",
        "Chair / resource management",
        "Staffing / workforce",
        "Pharmacy",
    ]
    assert len(CONNECTOR_PRINCIPLES) == 5
    assert all("read-only" in item.lower() for item in CONNECTOR_PRINCIPLES[:1])
    assert "no live" in catalog["disclosure"].lower()
    assert "no patient-level" in catalog["disclosure"].lower()
    for connector in catalog["connectors"]:
        assert connector["direction"].lower().startswith("read-only")
        assert connector["sample_input"]
        assert connector["sample_output"]
        if connector["output_mode"] == "contract":
            assert connector["sample_output"].get("demo_connected") is False


def test_raw_and_connector_endpoints_expose_drilldown_rows(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("AUTH_DISABLED", "true")
    from app.main import app

    client = TestClient(app)
    raw = client.get("/api/healthcare-demo/raw")
    assert raw.status_code == 200
    payload = raw.json()
    assert payload["total_raw_rows"] >= 800
    assert payload["total_holdout_rows"] > 0
    assert len(payload["forecast"]) == 14
    assert payload["total_raw_rows"] == len(payload["raw_history"])
    assert payload["total_holdout_rows"] == len(payload["holdout_predictions"])
    row = payload["raw_history"][-1]
    for key in ("date", "attended_visits", "scheduled_appointments", "cancellations", "utilization_percent", "risk_level"):
        assert key in row
    forecast_row = payload["forecast"][0]
    assert "attended_visits_lower_80" in forecast_row
    assert "capacity_gap_hours" in forecast_row
    holdout_row = payload["holdout_predictions"][0]
    assert "attended_visits_prediction" in holdout_row
    assert "chair_hours_used_prediction" in holdout_row

    connectors = client.get("/api/healthcare-demo/connectors")
    assert connectors.status_code == 200
    catalog = connectors.json()
    assert len(catalog["connectors"]) == 6
    assert len(catalog["source_matrix"]) == 5
    fhir = next(c for c in catalog["connectors"] if c["id"] == "fhir_r4")
    assert fhir["output_mode"] == "sandbox"
    assert fhir["sample_output"]["date"] == "2026-12-24"
