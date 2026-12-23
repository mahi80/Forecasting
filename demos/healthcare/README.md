# Healthcare Predictive Capacity Intelligence Demo

A reproducible, **synthetic-data-only** demonstration of forecasting operational demand and capacity in an infusion centre. It is designed as a technical showcase for healthcare operations teams, including organisations such as Wrapt Health.

This demo is a complementary operational-planning capability. It does **not** predict an individual patient's clinical outcome, replace a no-show risk model, or make clinical decisions.

## What it demonstrates

- Multivariate operational signals: scheduled appointments, attendance, cancellations, treatment mix, average infusion duration, staffed chairs and available chair-hours.
- Four forecast targets: scheduled appointments, attended visits, cancellations and chair-hours required.
- A chronological holdout evaluation with MAE, RMSE and WAPE, plus a seasonal-naive baseline comparison and empirical 80% interval coverage.
- A recursive HistGradientBoosting forecaster with lag, rolling-window and calendar features, lagged covariates and leakage controls.
- A future 14-day forecast with 80% prediction intervals, capacity gaps, utilisation and risk levels.
- Reproducible data generation; no real patient data or PHI is used.

## Quick start

From the repository root:

```bash
pip install -r requirements.txt
python demos/healthcare/generate_synthetic_data.py --output data/healthcare_demo.csv
python demos/healthcare/run_demo.py --input data/healthcare_demo.csv --output-dir artifacts/healthcare_demo
```

The generator creates 900 daily rows. The runner prints holdout metrics and writes:
- `artifacts/healthcare_demo/metrics.json`
- `artifacts/healthcare_demo/forecast.csv`

## Data contract

| Column | Meaning |
|---|---|
| date | Daily date |
| scheduled_appointments | Scheduled infusion appointments |
| attended_visits | Visits attended |
| cancellations | Same-day/late cancellations in the synthetic scenario |
| oncology_share | Share of scheduled visits in the oncology category |
| avg_duration_hours | Mean treatment duration in hours |
| staffed_chairs | Chairs staffed that day |
| available_chair_hours | Staffed chairs × operating hours |
| chair_hours_used | Attended visits × mean duration |
| day_of_week, is_holiday | Calendar signals |

All values are synthetic and generated from explicit assumptions. They are not representative of any named hospital or customer.

## Modeling design

The example trains separate HistGradientBoostingRegressor models for scheduled appointments, attended visits, cancellations and chair-hours used. Features include lags (1, 7, 14, 28), rolling means, day-of-week, month and lagged operational covariates; same-day operational measurements are excluded to avoid leakage. Evaluation uses the final 20% of the timeline as a chronological holdout, compares against a weekday seasonal-naive lag-7 baseline, and reports 80% interval coverage calibrated on the first half of the holdout and evaluated on the second half. The operational forecast refits on all history and recurses over the horizon, widening interval bands by sqrt(step).

For a production evaluation, add expanding-window / rolling-origin backtesting across multiple horizons, segment performance by facility and service line, and test for leakage and regime changes.

## Integration opportunity

A customer pilot could evaluate whether facility-level forecasts improve:
1. Chair and staffing planning.
2. Advance identification of capacity-constrained days.
3. Waitlist and rescheduling decisions when paired with an approved outreach workflow.

Required customer inputs should initially be aggregate, de-identified operational data. Define governance, retention, access controls and permitted use with the customer before any data transfer.

## Architecture fit with this repository

This demo is intentionally a small, independently runnable showcase. The wider workbench contains model adapters, future-known covariate handling, LangGraph approval checkpoints, experiment history and production-hardening components. Those capabilities must be integration-tested in the target deployment; this demo does not claim that this script is wired into the full web application.

## Limitations

- Synthetic data only; no clinical or operational efficacy claim.
- Single-series demonstration; multi-facility hierarchical forecasting is a next step.
- Prediction intervals are empirical 80% holdout-residual bands from synthetic data, not clinically validated uncertainty estimates.
- No patient-level features, identifiers or clinical recommendations.
- Not validated for clinical use, production deployment or regulatory compliance.


## Interactive command-centre experience

Run the full FastAPI application and open `/healthcare-demo` to explore the interactive capacity dashboard. The workbench home page links to it. The dashboard uses a light-grey, eye-friendly theme with RAG status colours throughout: **green = all good / within reference**, **amber = attention / high utilization or setup needed**, **red = action watch / exceeds planned capacity or requires approval**.

The dashboard API builds a deterministic synthetic dataset once per application process and returns:
- Recent observed appointments, cancellations, staffing and chair-hour utilisation.
- A 7/14-day model-driven outlook with 80% prediction intervals for attended visits and chair-hours.
- Planned-capacity comparisons, utilisation percentages, capacity gaps and RAG risk levels.
- An operational risk panel with flagged dates in RAG order and suggested planning actions.
- Chronological holdout MAE, RMSE and WAPE metrics, a seasonal-naive comparison table, interval coverage and the full methodology/leakage-control disclosure.

The forecast is produced by recursive HistGradientBoosting models trained within the demo process. All dates and operational values are synthetic, and metrics are illustrative only. The first dashboard load trains the models and may take a few seconds.

### Interactive drill-down to raw data

Every chart, KPI card, panel inspect button and operational-risk row is clickable and opens an interactive light-themed drill-down window backed live by `GET /api/healthcare-demo/raw`:
- **Observed daily data** — all 900 generated synthetic daily rows with attendance, cancellations, staffing, chair-hours, utilisation and RAG status.
- **Forecast detail** — the 14 forecast rows with point forecasts, 80% intervals, capacity gap, utilisation and risk level.
- **Model holdout** — the chronological out-of-time holdout rows with actuals, predictions and errors.

Clicking a chart date focuses the matching raw row. The modal supports live text filtering (date, risk level or value), pagination, row selection with a full focus summary for the selected record, and CSV download of the filtered rows. The current view also refreshes the raw rows from the API each time it opens.

### Connector-based integration fabric

The Integration Fabric section is served by `GET /api/healthcare-demo/connectors` and documents a read-only, connector-based architecture starting with FHIR R4 and HL7 v2 rather than hardcoding Epic or Cerner:
- **FHIR R4** — reference mapper for Appointment resources → canonical daily demand increments; patient references are not copied into canonical output.
- **HL7 v2** — reference parser for an `SIU^S12` scheduling message subset; PID fields are ignored.
- **SMART on FHIR / OAuth 2.0** — least-privilege auth contract using read-only scopes, with secrets kept in a facility secret manager.
- **Vendor APIs** — adapter contract for EHR/scheduling, chair and workforce systems; vendor TBD by facility discovery.
- **SFTP / CSV** — practical fallback for historical extracts and sites without suitable APIs.
- **Read-only database views** — requires hospital IT/security approval, bounded queries and column allow-lists.

Each connector card opens a detail pop-up showing its status, authentication, refresh cadence, mapping notes and sandbox input/canonical output. The section also presents the five priority pilot connectors (1 EHR/Scheduling, 2 ADT, 3 Chair/resource management, 4 Staffing, 5 Pharmacy) and a source-system integration matrix covering interface, protocol, fields, authentication, refresh frequency, effort and status. All connectors are read-only; the demo connects to no live hospital, EHR or vendor endpoint, stores no credentials and uses no patient-level data.
