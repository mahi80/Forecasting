"""Reference connector fabric for the InfusionIQ demonstration.

The FHIR R4 and HL7 v2 mappers are local, read-only reference mappers used by
the demo API. No hospital system is contacted and no patient identifiers are
written to canonical output.
"""
from __future__ import annotations

import json
from typing import Any


CANONICAL_FIELDS = [
    "date",
    "scheduled_appointments",
    "attended_visits",
    "cancellations",
    "avg_duration_hours",
    "oncology_share",
    "staffed_chairs",
    "available_chair_hours",
    "chair_hours_used",
]

SAMPLE_FHIR_APPOINTMENT: dict[str, Any] = {
    "resourceType": "Appointment",
    "id": "appt-1001",
    "status": "fulfilled",
    "start": "2026-12-24T09:00:00Z",
    "minutesDuration": 165,
    "serviceCategory": [{"text": "Oncology infusion"}],
    "participant": [
        {
            "actor": {"reference": "Location/chair-3", "display": "Infusion chair 3"},
            "status": "accepted",
        }
    ],
    "subject": {"reference": "Patient/pseudonym-001"},
}

SAMPLE_HL7V2_MESSAGE = "\r".join(
    [
        r"MSH|^~\&|SCHED|INFUSION|INFUSIONIQ|DEMO|202612230800||SIU^S12^SIU_S12|MSG00042|P|2.5.1|||AL|NE",
        "SCH|"
        + "|".join(
            [
                "A100",
                "F200",
                "1",
                "G300",
                "SCHED-INFUSION",
                "",
                "Oncology infusion",
                "Infusion",
                "165",
                "min",
                "^^^20261224090000^20261224114500",
            ]
            + [""] * 13
            + ["Complete"]
        ),
        "PID|1||PSEUDO-001||REDACTED",
        "RGS|1|A",
        "AIS|1|A|INFUSION-ONC|20261224090000|||165|min",
    ]
)


def map_fhir_appointment(resource: dict[str, Any]) -> dict[str, Any]:
    """Map a FHIR R4 Appointment resource to one canonical daily increment."""
    if resource.get("resourceType") != "Appointment":
        raise ValueError("Expected a FHIR R4 Appointment resource.")
    start = str(resource.get("start", ""))
    date = start[:10] if len(start) >= 10 else ""
    status = str(resource.get("status", "")).lower()
    if status == "entered-in-error":
        scheduled = attended = cancelled = 0
    else:
        scheduled = 1
        attended = 1 if status in {"fulfilled", "arrived", "checked-in"} else 0
        cancelled = 1 if status in {"cancelled", "noshow"} else 0
    minutes = int(resource.get("minutesDuration") or 0)
    duration = round(minutes / 60.0, 3) if minutes else 0.0

    service_texts: list[str] = []
    for field in ("serviceCategory", "serviceType", "specialty"):
        for entry in resource.get(field, []) or []:
            if not isinstance(entry, dict):
                continue
            if entry.get("text"):
                service_texts.append(str(entry["text"]))
            for coding in entry.get("coding", []) or []:
                if isinstance(coding, dict) and coding.get("display"):
                    service_texts.append(str(coding["display"]))
    oncology = 1 if any("oncolog" in text.lower() for text in service_texts) else 0

    return {
        "date": date,
        "scheduled_appointments": scheduled,
        "attended_visits": attended,
        "cancellations": cancelled,
        "avg_duration_hours": duration,
        "oncology_share": oncology,
        "source_system": "FHIR R4 Appointment",
        "source_status": resource.get("status", ""),
        "pseudonymous_reference_seen": bool(resource.get("subject", {}).get("reference")),
        "note": "One appointment increment. Aggregate by date before joining daily staffing and chair records; patient references are not copied into canonical output.",
    }


def parse_hl7v2_message(message: str) -> dict[str, Any]:
    """Parse a subset of an HL7 v2 SIU^S12 scheduling message into canonical fields."""
    normalized = message.replace("\r\n", "\r").replace("\n", "\r")
    segments: dict[str, list[str]] = {}
    for line in normalized.split("\r"):
        line = line.strip()
        if not line:
            continue
        parts = line.split("|")
        segments.setdefault(parts[0], parts)
    if "MSH" not in segments or "SCH" not in segments:
        raise ValueError("Expected an HL7 v2 message containing MSH and SCH segments.")
    msh, sch = segments["MSH"], segments["SCH"]

    message_type = (msh[8] if len(msh) > 8 else "").split("^")[0]
    message_datetime = msh[6] if len(msh) > 6 else ""
    duration_text = sch[9] if len(sch) > 9 else ""
    duration_minutes = float(duration_text) if duration_text else 0.0
    timing = sch[11] if len(sch) > 11 else ""
    timing_parts = timing.split("^")
    start_raw = timing_parts[3] if len(timing_parts) > 3 and timing_parts[3] else message_datetime
    date = f"{start_raw[0:4]}-{start_raw[4:6]}-{start_raw[6:8]}" if len(start_raw) >= 8 else ""
    status = (sch[25] if len(sch) > 25 else "").split("^")[0].strip().lower()
    reason = sch[7] if len(sch) > 7 else ""

    scheduled = 1
    attended = 1 if status in {"complete", "completed"} else 0
    cancelled = 1 if status in {"cancelled", "canceled", "noshow", "no show"} else 0
    return {
        "date": date,
        "scheduled_appointments": scheduled,
        "attended_visits": attended,
        "cancellations": cancelled,
        "avg_duration_hours": round(duration_minutes / 60.0, 3) if duration_minutes else 0.0,
        "oncology_share": 1 if "oncolog" in reason.lower() else 0,
        "source_system": "HL7 v2 SIU^S12",
        "message_type": message_type,
        "source_status": status,
        "note": "Reference parser covers MSH-7, SCH-1, SCH-7, SCH-9, SCH-11.4 and SCH-25 for the sandbox sample. PID fields are ignored and never mapped.",
    }


_SAMPLE_CSV = "\n".join(
    [
        "facility_code,service_date,scheduled_count,attended_count,cancelled_count,mean_duration_hours,oncology_share,staffed_chairs,operating_hours",
        "INF-01,2026-12-24,36,33,3,2.75,0.64,11,9",
    ]
)

_CONTRACT_ROW = {
    "date": "YYYY-MM-DD",
    "scheduled_appointments": 36,
    "attended_visits": 33,
    "cancellations": 3,
    "avg_duration_hours": 2.75,
    "oncology_share": 0.64,
    "staffed_chairs": 11,
    "available_chair_hours": 99.0,
    "chair_hours_used": 90.75,
}


CONNECTORS: list[dict[str, Any]] = [
    {
        "id": "fhir_r4",
        "name": "FHIR R4",
        "category": "Healthcare interoperability",
        "role": "Appointments, encounters, locations and schedules",
        "auth": "SMART on FHIR / OAuth 2.0",
        "refresh": "15-min incremental sync or event notification",
        "direction": "Read-only",
        "fields": ["Appointment", "Encounter", "Location", "Schedule"],
        "status": "Reference mapper ready",
        "tone": "good",
        "output_mode": "sandbox",
        "output_label": "Sandbox mapped canonical increment",
        "description": "Maps FHIR R4 Appointment resources into canonical daily demand increments while excluding patient references from mapped output.",
        "mapping_notes": [
            "Appointment.start -> date",
            "Appointment.status -> attended/cancelled flags",
            "Appointment.minutesDuration -> avg_duration_hours",
            "serviceCategory / serviceType -> oncology_share",
        ],
        "sample_input": json.dumps(SAMPLE_FHIR_APPOINTMENT, indent=2),
        "sample_output": map_fhir_appointment(SAMPLE_FHIR_APPOINTMENT),
        "input_language": "json",
    },
    {
        "id": "hl7_v2",
        "name": "HL7 v2",
        "category": "Hospital event feeds",
        "role": "ADT events, orders and scheduling feeds",
        "auth": "MLLP over TLS or interface engine",
        "refresh": "Near real-time SIU / ADT feed",
        "direction": "Read-only",
        "fields": ["SIU^S12 scheduling", "ADT^A01 / A03", "ORM / ORU orders"],
        "status": "Reference mapper ready",
        "tone": "good",
        "output_mode": "sandbox",
        "output_label": "Sandbox mapped canonical increment",
        "description": "Reference parser for a documented subset of HL7 v2 SIU^S12 scheduling messages; PID identifiers are ignored.",
        "mapping_notes": [
            "SCH-11.4 start date/time -> date",
            "SCH-9 duration + SCH-10 units -> avg_duration_hours",
            "SCH-25 filler status -> attended/cancelled flags",
            "SCH-7 reason text -> oncology_share",
        ],
        "sample_input": SAMPLE_HL7V2_MESSAGE,
        "sample_output": parse_hl7v2_message(SAMPLE_HL7V2_MESSAGE),
        "input_language": "text",
    },
    {
        "id": "smart_oauth",
        "name": "SMART on FHIR / OAuth 2.0",
        "category": "Authorisation layer",
        "role": "Secure authorised access where supported by the EHR",
        "auth": "OAuth 2.0 authorization code + PKCE, client credentials",
        "refresh": "Token refresh per session",
        "direction": "Read-only scopes",
        "fields": ["Scopes", "Launch context", "Token endpoint"],
        "status": "Auth contract ready",
        "tone": "attention",
        "output_mode": "contract",
        "output_label": "Auth profile contract (not connected)",
        "description": "Authentication profile used by the FHIR R4 adapter. Secrets belong in a facility secret manager; none are stored in this demo.",
        "mapping_notes": [
            "Request least-privilege read scopes only",
            "Store client secrets outside the application repository",
            "Delegate data mapping to the FHIR R4 connector",
        ],
        "sample_input": "{\n  \"auth_profile\": \"SMART on FHIR\",\n  \"requested_scopes\": [\n    \"system/Appointment.read\",\n    \"system/Encounter.read\",\n    \"system/Location.read\"\n  ]\n}",
        "sample_output": {
            "connector": "FHIR R4",
            "auth": "SMART on FHIR / OAuth 2.0",
            "token_endpoint": "https://<facility-ehr>/oauth2/token",
            "scopes": ["system/Appointment.read", "system/Encounter.read", "system/Location.read"],
            "demo_connected": False,
        },
        "input_language": "json",
    },
    {
        "id": "vendor_api",
        "name": "Vendor APIs",
        "category": "EHR & workforce platforms",
        "role": "Direct adapters for scheduling, chair and staffing systems",
        "auth": "Vendor-specific OAuth 2.0 / API key in secret manager",
        "refresh": "Configurable 15–60 minutes",
        "direction": "Read-only",
        "fields": ["Schedules", "Appointments", "Resources", "Workforce"],
        "status": "Adapter contract ready · vendor TBD",
        "tone": "attention",
        "output_mode": "contract",
        "output_label": "Canonical mapping contract (not connected)",
        "description": "A vendor adapter template that normalises a vendor payload into the same canonical schema. No hardcoded Epic or Cerner build; the installed system decides the adapter configuration.",
        "mapping_notes": [
            "Vendor appointment date/status -> date, attended, cancellations",
            "Vendor chair roster -> staffed_chairs, available_chair_hours",
            "Vendor shift roster -> staffed_chairs by day",
            "All vendor adapters emit the same canonical daily row",
        ],
        "sample_input": "Read-only vendor API contract:\nGET /scheduling/appointments?from=<date>&to=<date>\nGET /resources/chairs?date=<date>\nGET /workforce/shifts?date=<date>",
        "sample_output": {
            "canonical_target": _CONTRACT_ROW,
            "adapter_pattern": "vendor_api -> canonical daily row",
            "demo_connected": False,
        },
        "input_language": "text",
    },
    {
        "id": "sftp_csv",
        "name": "SFTP / CSV",
        "category": "Practical fallback",
        "role": "Historical extracts and facilities without suitable APIs",
        "auth": "SFTP key-based access or manual CSV upload",
        "refresh": "Nightly batch or on-demand upload",
        "direction": "Read-only",
        "fields": ["Daily appointment extract", "Chair roster", "Staffing roster"],
        "status": "CSV mapper ready · SFTP needs credentials",
        "tone": "attention",
        "output_mode": "contract",
        "output_label": "CSV example mapped to canonical schema (sandbox)",
        "description": "CSV ingestion is already supported in the Forecasting Workbench; this contract defines the facility extract layout for scheduled SFTP delivery.",
        "mapping_notes": [
            "service_date -> date",
            "scheduled_count / attended_count / cancelled_count -> daily counts",
            "mean_duration_hours -> avg_duration_hours",
            "staffed_chairs x operating_hours -> available_chair_hours",
        ],
        "sample_input": _SAMPLE_CSV,
        "sample_output": {
            "date": "2026-12-24",
            "scheduled_appointments": 36,
            "attended_visits": 33,
            "cancellations": 3,
            "avg_duration_hours": 2.75,
            "oncology_share": 0.64,
            "staffed_chairs": 11,
            "available_chair_hours": 99.0,
            "chair_hours_used": 90.75,
            "source_system": "SFTP / CSV daily extract",
            "demo_connected": False,
        },
        "input_language": "text",
    },
    {
        "id": "read_only_db",
        "name": "Read-only database views",
        "category": "Approved hospital IT access",
        "role": "Warehouse or vendor-database views where approved",
        "auth": "Dedicated read-only DB role + network allow-list",
        "refresh": "Scheduled read-replica queries (5–15 min)",
        "direction": "Read-only",
        "fields": ["Appointments view", "Chair utilisation view", "Staffing roster view"],
        "status": "Requires hospital IT approval",
        "tone": "attention",
        "output_mode": "contract",
        "output_label": "Read-only view contract (not connected)",
        "description": "Connector contract for approved read-only views. Requires hospital IT and security sign-off, least-privilege roles and no access to unnecessary patient-level columns.",
        "mapping_notes": [
            "vw_infusion_appointment_daily -> canonical demand fields",
            "vw_chair_utilisation_daily -> staffed_chairs, chair_hours_used",
            "vw_staffing_roster_daily -> available_chair_hours",
            "Column allow-list enforced before ingestion",
        ],
        "sample_input": "Read-only views (example contract):\nSELECT service_date, scheduled_count, attended_count, cancelled_count\nFROM vw_infusion_appointment_daily\nWHERE service_date >= :from_date AND service_date <= :to_date;",
        "sample_output": {
            "canonical_target": _CONTRACT_ROW,
            "query_mode": "read-only, bounded date window",
            "demo_connected": False,
        },
        "input_language": "text",
    },
]

SOURCE_MATRIX: list[dict[str, Any]] = [
    {
        "priority": 1,
        "system": "EHR / Scheduling",
        "interface": "Historical + future appointment schedule",
        "protocol": "FHIR R4 Appointment / HL7 v2 SIU",
        "fields": ["scheduled_appointments", "avg_duration_hours", "oncology_share"],
        "auth": "SMART on FHIR / OAuth 2.0",
        "refresh": "15 min",
        "effort": "Medium",
        "status": "Sandbox mapper ready",
        "tone": "good",
        "why": "Historical and future infusion demand",
    },
    {
        "priority": 2,
        "system": "ADT",
        "interface": "Arrival, discharge and transfer events",
        "protocol": "HL7 v2 ADT / FHIR Encounter",
        "fields": ["attended_visits", "cancellations"],
        "auth": "MLLP/TLS or FHIR OAuth 2.0",
        "refresh": "Near real-time",
        "effort": "Medium",
        "status": "Next",
        "tone": "attention",
        "why": "Actual arrival and completion patterns",
    },
    {
        "priority": 3,
        "system": "Chair / resource management",
        "interface": "Chair roster and occupancy",
        "protocol": "Vendor API / read-only view",
        "fields": ["staffed_chairs", "available_chair_hours", "chair_hours_used"],
        "auth": "Vendor API key / read-only DB role",
        "refresh": "15–30 min",
        "effort": "Medium–High",
        "status": "Planned",
        "tone": "attention",
        "why": "Actual capacity and utilisation",
    },
    {
        "priority": 4,
        "system": "Staffing / workforce",
        "interface": "Shift roster and coverage",
        "protocol": "Vendor API / SFTP CSV",
        "fields": ["staffed_chairs", "operating_hours"],
        "auth": "OAuth 2.0 / SFTP key",
        "refresh": "Daily / shift change",
        "effort": "Medium",
        "status": "Spec ready",
        "tone": "attention",
        "why": "Available workforce capacity",
    },
    {
        "priority": 5,
        "system": "Pharmacy",
        "interface": "Medication readiness and delays",
        "protocol": "FHIR MedicationRequest / HL7 v2 orders",
        "fields": ["delay_flags", "duration_adjustment"],
        "auth": "SMART on FHIR / interface engine",
        "refresh": "Hourly",
        "effort": "High",
        "status": "Backlog",
        "tone": "neutral",
        "why": "Medication readiness and operational delays",
    },
]

CONNECTOR_PRINCIPLES: list[str] = [
    "Read-only access by default; no write-back to EHR or scheduling systems.",
    "Request approved, de-identified aggregate fields first; patient-level data only under facility authorisation and security controls.",
    "No hardcoded Epic or Cerner integration: vendor-specific adapters sit behind the same canonical interface.",
    "Credentials live in a facility secret manager, never in source code or demo state.",
    "Every connector records source system, extraction time and schema version for auditability.",
]


def get_connector_catalog() -> dict[str, Any]:
    return {
        "connectors": CONNECTORS,
        "source_matrix": SOURCE_MATRIX,
        "principles": CONNECTOR_PRINCIPLES,
        "canonical_fields": CANONICAL_FIELDS,
        "disclosure": (
            "Demonstration connector fabric: FHIR R4 and HL7 v2 reference mappers run locally against synthetic samples. "
            "No live hospital, EHR or vendor endpoint is connected, no credentials are stored, and no patient-level data is used."
        ),
        "rag_legend": {"good": "All good — ready", "attention": "Attention — setup or approval needed", "watch": "Action needed"},
    }
