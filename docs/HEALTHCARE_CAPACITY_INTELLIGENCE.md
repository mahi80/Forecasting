# Healthcare Predictive Capacity Intelligence — Technical Showcase

## Purpose

Demonstrate how the Multivariate Forecasting Workbench could complement an infusion-centre platform by forecasting aggregate operational demand and capacity. The proposed layer focuses on facility-level planning, not individual patient diagnosis or clinical decisions.

## Problem framing

Appointment-level no-show risk and facility-level capacity planning answer different questions. A no-show model estimates which scheduled appointments may not be attended. A capacity-forecasting layer estimates aggregate future demand, attended visits and resource requirements across a facility or service line. These outputs can be combined by an authorised operations workflow, but should remain separately evaluated.

## Proposed capabilities

1. Daily/weekly scheduled infusion demand forecast.
2. Attended-visit and cancellation-volume forecast.
3. Chair-hour demand and staffed-capacity comparison.
4. Capacity pressure alerts with forecast uncertainty.
5. Model and facility-level performance monitoring.

## Connector-based integration architecture

InfusionIQ should integrate through read-only connector adapters rather than hardcoding a named EHR vendor. The installed hospital system is identified during pilot discovery, and the matching adapter emits the same canonical daily schema.

Supported integration protocols:

- **FHIR R4** — appointments, encounters, locations and schedules (reference mapper included in the demo sandbox).
- **HL7 v2** — ADT events, orders and scheduling feeds such as `SIU^S12` (reference parser included in the demo sandbox).
- **SMART on FHIR / OAuth 2.0** — least-privilege authorised access where supported; secrets held in the facility secret manager.
- **Vendor APIs** — direct read-only adapters for EHR, scheduling, chair and workforce platforms.
- **SFTP / CSV** — practical fallback for historical extracts and facilities without suitable APIs.
- **Read-only database views** — access only where approved by hospital IT and security, with least-privilege roles and column allow-lists.

Priority connectors for the first pilot:

| Priority | Integration | Role | Why |
|---|---|---|---|
| 1 | EHR / Scheduling | FHIR R4 Appointment / HL7 v2 SIU | Historical and future infusion demand |
| 2 | ADT | HL7 v2 ADT / FHIR Encounter | Actual arrival and completion patterns |
| 3 | Chair / resource management | Vendor API / read-only view | Actual capacity and utilisation |
| 4 | Staffing | Vendor API / SFTP CSV | Available workforce capacity |
| 5 | Pharmacy | FHIR MedicationRequest / HL7 v2 orders | Medication readiness and operational delays |

Access principle: request read-only access and approved, de-identified aggregate data first. Patient-level data is only accessed where necessary, under the facility's authorisation and security controls. The demonstration connector fabric runs local reference mappers against synthetic samples only; no live endpoint, credential or patient record is used.

## Reference architecture

```mermaid
flowchart TD
    A[De-identified aggregate operational data] --> B[Data validation and feature pipeline]
    B --> C[Forecasting model adapters]
    C --> D[Rolling-origin evaluation]
    D --> E[Forecasts and uncertainty calibration]
    E --> F[LangGraph approval workflow]
    F --> G[Capacity dashboard and API]
    G --> H[Operations review]
    H --> I[Approved planning action]
```

## Data contract for a pilot

Minimum aggregate daily fields:
- facility_id (pseudonymous)
- date
- scheduled_appointments
- attended_visits
- cancellations
- staffed_chairs
- operating_hours
- chair_hours_used or treatment-duration aggregates
- optional service-line mix and known future calendar covariates

No direct patient identifiers are required for this aggregate use case. Any data sharing must be approved by the data controller and governed by an agreed purpose, minimisation, retention, access, security and audit policy.

## Evaluation plan

- Baselines: seasonal naive, moving average, statistical model.
- Models: gradient boosting and approved foundation-model adapters.
- Validation: expanding-window rolling-origin splits; no random shuffling.
- Metrics: MAE, RMSE, WAPE, bias and interval coverage.
- Slices: facility, weekday, service line and forecast horizon.
- Operational evaluation: capacity-gap detection lead time, forecast usefulness and planning workflow adoption.

## Safety and claims

This is an engineering demonstration using synthetic data. It is not clinically validated, does not produce patient-specific recommendations, and must not be represented as improving patient outcomes without a prospective, appropriately governed evaluation. Forecasts should be advisory, show uncertainty and require operational review.

## Four-week technical evaluation proposal

1. **Week 1 — Data and baseline:** agree aggregate schema, quality checks, target definitions and seasonal-naive baseline.
2. **Week 2 — Model comparison:** train candidate models and run rolling-origin evaluation.
3. **Week 3 — Decision support:** dashboard for demand, chair-hour forecasts, uncertainty and capacity gaps.
4. **Week 4 — Review:** assess accuracy, bias, stability, operational usefulness and integration requirements.

Success criteria and thresholds should be jointly agreed before the pilot using the customer's own baseline and operating constraints.
