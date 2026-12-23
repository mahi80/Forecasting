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
